"""API สถิติรวมของหน้า Dashboard"""
import time
from datetime import datetime

from flask import Blueprint, jsonify

from backend.models import ChatLog, DiscoveredLink, ScrapedPage, ScrapeLog, db
from backend.services.auth_guard import admin_required
from backend.services.settings import _STATS_CACHE, _STATS_CACHE_TTL, get_setting
from backend.utils import to_thai_time, utc_now

stats_bp = Blueprint("stats", __name__)


@stats_bp.route("/api/admin/stats")
@admin_required
def api_admin_stats():
    now_ts = time.time()
    if _STATS_CACHE["data"] and (now_ts - _STATS_CACHE["ts"] < _STATS_CACHE_TTL):
        return jsonify(_STATS_CACHE["data"])

    try:
        from sqlalchemy import func, case
        from datetime import timedelta
        from collections import Counter
        thai_now = utc_now() + timedelta(hours=7)
        thai_today = thai_now.date()
        today_start_utc = datetime(thai_today.year, thai_today.month, thai_today.day) - timedelta(hours=7)
        seven_days_start_utc = today_start_utc - timedelta(days=6)

        # 1. ยุบรวมการนับจำนวนแชท สถิติวันนี้ feedback และ session ทั้งหมดใน 1 คิวรี
        stats_agg = db.session.query(
            func.count(ChatLog.id).label("total_chats"),
            func.count(case((ChatLog.is_guest == False, ChatLog.id))).label("student_chats"),
            func.count(case((ChatLog.is_guest == True, ChatLog.id))).label("guest_chats"),
            func.count(case((ChatLog.timestamp >= today_start_utc, ChatLog.id))).label("today_chats"),
            func.count(case(((ChatLog.timestamp >= today_start_utc) & (ChatLog.is_guest == False), ChatLog.id))).label("today_student_chats"),
            func.count(case(((ChatLog.timestamp >= today_start_utc) & (ChatLog.is_guest == True), ChatLog.id))).label("today_guest_chats"),
            func.count(case(((ChatLog.is_guest == False) & (ChatLog.feedback.isnot(None)), ChatLog.id))).label("total_fb"),
            func.count(case(((ChatLog.is_guest == False) & (ChatLog.feedback == 1), ChatLog.id))).label("positive_fb"),
            func.count(func.distinct(ChatLog.session_id)).label("total_sessions")
        ).first()

        total_chats         = stats_agg.total_chats if stats_agg else 0
        student_chats       = stats_agg.student_chats if stats_agg else 0
        guest_chats         = stats_agg.guest_chats if stats_agg else 0
        today_chats         = stats_agg.today_chats if stats_agg else 0
        today_student_chats = stats_agg.today_student_chats if stats_agg else 0
        today_guest_chats   = stats_agg.today_guest_chats if stats_agg else 0
        total_fb            = stats_agg.total_fb if stats_agg else 0
        positive            = stats_agg.positive_fb if stats_agg else 0
        total_sessions      = stats_agg.total_sessions if stats_agg else 0
        satisfaction        = round(positive / total_fb * 100, 1) if total_fb > 0 else None

        # 2. ยุบรวมกราฟย้อนหลัง 7 วัน ดึง timestamp ครั้งเดียวแล้วนับใน Python
        recent_ts = db.session.query(ChatLog.timestamp).filter(ChatLog.timestamp >= seven_days_start_utc).all()
        daily_counts = Counter((t[0] + timedelta(hours=7)).strftime("%d/%m") for t in recent_ts if t[0])
        daily = []
        for i in range(6, -1, -1):
            d = thai_today - timedelta(days=i)
            d_str = d.strftime("%d/%m")
            daily.append({"date": d_str, "count": daily_counts.get(d_str, 0)})

        # 3. คำถามยอดนิยม (จำกัด 500 แถวล่าสุด)
        import re as _re
        def normalize_q(text):
            text = text.strip().lower()
            text = _re.sub(r'(ครับ|ค่ะ|คะ|นะ|หน่อย|ได้ไหม|ไหม|บ้าง|เลย|จ้า|นะครับ|นะคะ)\s*$', '', text).strip()
            if _re.match(r'^(สวัสดี|หวัดดี|ดีครับ|hello|hi|hey)', text): return 'สวัสดี'
            if _re.search(r'(สาขา|หลักสูตร|มีสาขา)', text): return 'มีสาขาอะไรบ้าง'
            if _re.search(r'(รับสมัคร|สมัครเรียน|tcas)', text): return 'รับสมัครนิสิตใหม่เมื่อไหร่'
            if _re.search(r'(ทุน|scholarship)', text): return 'มีทุนการศึกษาไหม'
            if _re.search(r'(ค่าเทอม|ค่าเรียน|tuition)', text): return 'ค่าเทอมเท่าไหร่'
            if _re.search(r'(ลา|ป่วย|ขาด|leave)', text): return 'ลาป่วยหรือขาดเรียนทำยังไง'
            if _re.search(r'(เอกสาร|แบบฟอร์ม|คำร้อง)', text): return 'ขอเอกสารทำยังไง'
            if _re.search(r'(อาจารย์|ดร\.|ผศ\.)', text): return 'ข้อมูลอาจารย์'
            if _re.search(r'(ลงทะเบียน|เพิ่มวิชา|ถอนวิชา)', text): return 'การลงทะเบียนเรียน'
            if _re.search(r'(สอบ|ชดเชย|make-up)', text): return 'การสอบและขอสอบชดเชย'
            return text[:90]

        student_rows = ChatLog.query.with_entities(ChatLog.user_message)\
            .filter_by(is_guest=False)\
            .order_by(ChatLog.id.desc()).limit(500).all()
        if not student_rows:
            student_rows = ChatLog.query.with_entities(ChatLog.user_message)\
                .order_by(ChatLog.id.desc()).limit(500).all()
        top_questions = Counter([normalize_q(r.user_message) for r in student_rows]).most_common(15)

        # 4. ประวัติ Scrape (ดึง 5 รายการแล้วใช้ index 0 เป็นตัวล่าสุด)
        scrape_logs  = ScrapeLog.query.order_by(ScrapeLog.started_at.desc()).limit(5).all()
        last_scrape  = scrape_logs[0] if scrape_logs else None

        # 5. จำนวนหน้าที่ดึงแล้ว และจำนวนลิงก์ที่ยังไม่ได้เปิดใช้งาน
        scraped_pages_count = ScrapedPage.query.count()
        unmapped_links_count = DiscoveredLink.query.filter_by(is_system_mapped=False, is_ignored=False).count()

        result = {
            "total_chats":       total_chats,
            "student_chats":     student_chats,
            "guest_chats":       guest_chats,
            "today_chats":       today_chats,
            "today_student_chats": today_student_chats,
            "today_guest_chats":   today_guest_chats,
            "feedback_positive": positive,
            "scraped_pages":     scraped_pages_count,
            "unmapped_links_count": unmapped_links_count,
            "total_sessions":    total_sessions,
            "feedback_total":    total_fb,
            "satisfaction":      satisfaction,
            "daily_chart":       daily,
            "top_questions":     [{"question": q, "count": c} for q, c in top_questions],
            "last_scrape": {
                "status":      last_scrape.status if last_scrape else "ยังไม่เคย scrape",
                "finished_at": to_thai_time(last_scrape.finished_at) if last_scrape else "-",
                "pages":       last_scrape.pages if last_scrape else 0,
            },
            "scrape_logs": [{
                "id": l.id, "trigger": l.trigger, "status": l.status, "pages": l.pages,
                "started_at":  to_thai_time(l.started_at),
                "finished_at": to_thai_time(l.finished_at),
            } for l in scrape_logs],
            "guest_mode": (get_setting("guest_mode", "true") == "true"),
            "faq_enabled": (get_setting("faq_enabled", "true") == "true"),
        }
        _STATS_CACHE.update(data=result, ts=now_ts)
        return jsonify(result)
    except Exception as e:
        print(f"[Stats Error] {e}")
        return jsonify({"error": str(e)}), 500
