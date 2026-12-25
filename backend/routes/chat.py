"""หน้าแชท ส่งคำถาม ให้คะแนนคำตอบ และคำถามยอดนิยม"""
import json
import time

from flask import Blueprint, current_app, jsonify, render_template, request, session as flask_session, url_for

from backend.config import GEMINI_API_KEY, GEMINI_API_KEY2, GEMINI_API_KEY3, LINE_CLIENT_ID
from backend.models import ChatLog, LineUser, db
from backend.services.auth_guard import login_required
from backend.services.documents import ALL_PDFS
from backend.services.rate_limit import _check_chat_rate_limit
from backend.services.settings import invalidate_stats_cache
from backend.utils import _get_thai_date_str

# ตั้งชื่อ chat_bp เพราะในไฟล์นี้มีฟังก์ชันชื่อ chat อยู่แล้ว
chat_bp = Blueprint("chat", __name__)

_TOP_QUESTIONS_CACHE = {"data": None, "ts": 0}


@chat_bp.route("/")
@login_required
def index():
    return render_template("chat.html")


@chat_bp.route("/chat", methods=["GET", "POST"])
@login_required
def chat():
    if request.method == "GET":
        return render_template("chat.html")
    data = request.get_json(silent=True)
    if not data or "message" not in data:
        return jsonify({"response": "ขออภัยครับ ข้อมูลไม่ถูกต้อง", "suggested_files": []}), 400
    if not any([GEMINI_API_KEY, GEMINI_API_KEY2, GEMINI_API_KEY3]):
        return jsonify({"response": "ขออภัยครับ ระบบยังไม่พร้อมใช้งาน กรุณาติดต่อผู้ดูแลระบบ", "suggested_files": []})

    is_guest = bool(flask_session.get("is_guest"))
    default_sid = "guest" if is_guest else "anonymous"
    session_id = data.get("session_id") or request.headers.get("X-Session-Id", default_sid)
    db_user_id = flask_session.get("db_user_id")
    if not db_user_id and flask_session.get("line_user_id"):
        u = LineUser.query.filter_by(line_user_id=flask_session["line_user_id"]).first()
        if u:
            db_user_id = u.id
            flask_session["db_user_id"] = u.id

    # จำกัด 10 ข้อความ/นาที ต่อบัญชีผู้ใช้/เซสชัน ในหน่วยความจำ (ไม่ใช้ IP เพื่อรองรับ Wi-Fi มหาลัย และลด SQL Query ข้าม Supabase)
    rate_key = f"user_{db_user_id}" if db_user_id else f"guest_{flask_session.get('line_user_id', session_id)}"
    if not _check_chat_rate_limit(rate_key):
        return jsonify({"response": "ขออภัยครับ คุณส่งข้อความถี่เกินไป กรุณารอสักครู่แล้วลองใหม่ครับ", "suggested_files": []})

    # ── ตรวจสอบโควตาสำหรับโหมดทดลองใช้งาน (Guest Mode: จำกัด 5 ข้อ/วัน) ──
    is_guest = bool(flask_session.get("is_guest"))
    GUEST_MAX_QUESTIONS = 5
    if is_guest:
        today_th = _get_thai_date_str()
        if flask_session.get("guest_quota_date") != today_th:
            flask_session["guest_question_count"] = 0
            flask_session["guest_quota_date"] = today_th
        guest_count = flask_session.get("guest_question_count", 0)
        if guest_count >= GUEST_MAX_QUESTIONS:
            return jsonify({
                "response": "คุณใช้สิทธิ์ทดลองใช้งานครบ 5 คำถามวันนี้แล้วครับ หากต้องการพูดคุยต่อ กรุณาเข้าสู่ระบบผ่าน LINE ได้เลยครับ",
                "suggested_files": [],
                "suggested_links": [],
                "is_guest": True,
                "guest_count": guest_count,
                "remaining_quota": 0,
                "quota_exceeded": True,
                "login_url": url_for("auth.line_login") if LINE_CLIENT_ID else url_for("auth.login_page")
            }), 403

    # ── ตรวจสอบความยาวข้อความ ──
    user_msg = data["message"].strip()
    if not user_msg:
        return jsonify({"response": "กรุณาพิมพ์คำถามครับ", "suggested_files": []})
    if len(user_msg) > 1000:
        return jsonify({"response": "ขออภัยครับ ข้อความยาวเกินไป กรุณาพิมพ์คำถามให้สั้นลงครับ", "suggested_files": []})

    history = data.get("history", [])
    if not isinstance(history, list):
        history = []
    try:
        bot_text, files, links, debug_data = current_app.extensions["ask_gemini"](user_msg, history=history, return_debug=True)
        print(f"[DEBUG] suggested_files={files} | ALL_PDFS_count={len(ALL_PDFS)}")

        # โควต้า Gemini เต็ม: ข้อความ "กรุณารอ" ไม่นับเป็นคำถามของ Guest และไม่บันทึกเป็นคำตอบในประวัติแชต
        if (debug_data or {}).get("route") == "rate_limited":
            return jsonify({
                "response": bot_text,
                "suggested_files": [],
                "suggested_links": [],
                "log_id": None,
                "is_guest": is_guest,
                "rate_limited": True,
            })

        if is_guest:
            guest_count = flask_session.get("guest_question_count", 0) + 1
            flask_session["guest_question_count"] = guest_count
            flask_session["guest_quota_date"] = _get_thai_date_str()
            remaining_quota = max(0, GUEST_MAX_QUESTIONS - guest_count)
            quota_max = (guest_count >= GUEST_MAX_QUESTIONS)
        else:
            guest_count = 0
            remaining_quota = None
            quota_max = False

        log = None
        try:
            log = ChatLog(
                user_message = user_msg,
                bot_answer   = bot_text,
                session_id   = session_id,
                user_id      = db_user_id,
                is_guest     = is_guest,
                debug_info   = json.dumps(debug_data, ensure_ascii=False) if debug_data else None,
            )
            db.session.add(log)
            db.session.commit()
            if log.id:
                owned_ids = list(flask_session.get("owned_log_ids") or [])
                if log.id not in owned_ids:
                    owned_ids.append(log.id)
                    flask_session["owned_log_ids"] = owned_ids[-50:]
            invalidate_stats_cache()
        except Exception as db_err:
            print(f"[ChatLog] Save error: {db_err}")
            db.session.rollback()

        return jsonify({
            "response": bot_text,
            "suggested_files": files,
            "suggested_links": links,
            "log_id": log.id if log else None,
            "is_guest": is_guest,
            "guest_count": guest_count,
            "remaining_quota": remaining_quota,
            "quota_exceeded": quota_max,
            "login_url": (url_for("auth.line_login") if LINE_CLIENT_ID else url_for("auth.login_page")) if quota_max else None
        })
    except Exception as e:
        print(f"[Chat Error] {e}")
        return jsonify({"response": "ขออภัยครับ ระบบขัดข้องชั่วคราว กรุณาลองใหม่อีกครั้งครับ", "suggested_files": []})


@chat_bp.route("/api/feedback", methods=["POST"])
@login_required
def save_feedback():
    data   = request.get_json(silent=True) or {}
    log_id = data.get("log_id")
    score  = data.get("score")
    if not log_id or score not in (1, -1):
        return jsonify({"error": "invalid"}), 400
    log = db.session.get(ChatLog, log_id)
    if not log:
        return jsonify({"error": "not found"}), 404
    is_admin = bool(flask_session.get("admin_logged_in"))
    current_db_user_id = flask_session.get("db_user_id")
    owned_ids = flask_session.get("owned_log_ids") or []
    if not (
        is_admin
        or (current_db_user_id is not None and log.user_id == current_db_user_id)
        or (log.id in owned_ids)
    ):
        return jsonify({"error": "forbidden"}), 403
    log.feedback = score
    db.session.commit()
    invalidate_stats_cache()
    return jsonify({"ok": True})


@chat_bp.route("/api/top_questions")
def api_top_questions():
    """Top 5 คำถามยอดนิยม — public endpoint (แคชในหน่วยความจำ 5 นาที)"""
    global _TOP_QUESTIONS_CACHE
    now_ts = time.time()
    if _TOP_QUESTIONS_CACHE["data"] and (now_ts - _TOP_QUESTIONS_CACHE["ts"] < 300):
        return jsonify(_TOP_QUESTIONS_CACHE["data"])

    default_chips = [
        "มีสาขาอะไรบ้าง",
        "ค่าเทอมเท่าไหร่",
        "ขอเอกสารทำยังไง",
        "การลงทะเบียนเรียน",
        "มีทุนการศึกษาไหม",
    ]
    try:
        from collections import Counter
        import re as _re2
        def normalize_chip(text):
            text = _re2.sub(r'(ครับ|ค่ะ|คะ|นะ|หน่อย|ได้ไหม|ไหม|บ้าง|เลย|นะครับ|นะคะ)\s*$', '', text.strip().lower()).strip()
            if _re2.search(r'(สาขา|หลักสูตร|มีสาขา)', text): return 'มีสาขาอะไรบ้าง'
            if _re2.search(r'(รับสมัคร|สมัครเรียน|tcas)', text): return 'รับสมัครนิสิตใหม่เมื่อไหร่'
            if _re2.search(r'(ทุน|scholarship)', text): return 'มีทุนการศึกษาไหม'
            if _re2.search(r'(ค่าเทอม|ค่าเรียน|tuition)', text): return 'ค่าเทอมเท่าไหร่'
            if _re2.search(r'(ลา|ป่วย|ขาด|leave)', text): return 'ลาป่วยหรือขาดเรียนทำยังไง'
            if _re2.search(r'(เอกสาร|แบบฟอร์ม|คำร้อง)', text): return 'ขอเอกสารทำยังไง'
            if _re2.search(r'(อาจารย์|ดร\.|ผศ\.|คณบดี)', text): return 'ข้อมูลอาจารย์และผู้บริหาร'
            if _re2.search(r'(ลงทะเบียน|เพิ่มวิชา|ถอนวิชา)', text): return 'การลงทะเบียนเรียน'
            if _re2.search(r'(สอบ|ชดเชย)', text): return 'การสอบและขอสอบชดเชย'
            # คืนค่า None ถ้าไม่เข้าหมวดหมู่ กันข้อความดิบของผู้ใช้หลุดออก public API
            return None
        rows = (ChatLog.query.with_entities(ChatLog.user_message)
                .filter(ChatLog.is_guest == False)
                .order_by(ChatLog.id.desc()).limit(500).all())
        mapped = [c for r in rows if (c := normalize_chip(r.user_message))]
        top5 = [{"question": q, "count": cnt} for q, cnt in Counter(mapped).most_common(5)]
        seen = {item["question"] for item in top5}
        for q in default_chips:
            if len(top5) >= 5:
                break
            if q not in seen:
                top5.append({"question": q, "count": 0})
        result = {"questions": top5}
        _TOP_QUESTIONS_CACHE = {"data": result, "ts": now_ts}
        return jsonify(result)
    except Exception:
        return jsonify({"questions": [{"question": q, "count": 0} for q in default_chips]})
