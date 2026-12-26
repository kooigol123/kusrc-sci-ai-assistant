"""API ตรวจสอบเบื้องหลังคำตอบของบอท สำหรับแอดมิน"""
import json

from flask import Blueprint, current_app, jsonify, request

from backend.models import ChatLog, db
from backend.services.auth_guard import admin_required
from backend.utils import to_thai_time

debug_bp = Blueprint("debug", __name__)


@debug_bp.route("/api/admin/chatlogs/<int:log_id>/debug")
@admin_required
def api_chatlog_debug(log_id):
    log = db.get_or_404(ChatLog, log_id)
    if log.debug_info:
        try:
            data = json.loads(log.debug_info)
            data["log_id"] = log.id
            data["user_message"] = log.user_message
            data["bot_answer"] = log.bot_answer
            data["timestamp"] = to_thai_time(log.timestamp)
            data["is_guest"] = bool(log.is_guest)
            data["session_id"] = log.session_id or "-"
            return jsonify(data)
        except Exception as e:
            print(f"[Debug Parse Error] {e}")

    # Log เก่าที่ยังไม่มี debug_info: วิเคราะห์ย้อนหลังสด
    reconstructed = current_app.extensions["generate_chat_debug_analysis"](log.user_message, log.bot_answer)
    reconstructed["log_id"] = log.id
    reconstructed["user_message"] = log.user_message
    reconstructed["bot_answer"] = log.bot_answer
    reconstructed["timestamp"] = to_thai_time(log.timestamp)
    reconstructed["is_guest"] = bool(log.is_guest)
    reconstructed["session_id"] = log.session_id or "-"
    reconstructed["is_reconstructed"] = True
    return jsonify(reconstructed)


@debug_bp.route("/api/admin/debug/inspect", methods=["POST"])
@admin_required
def api_debug_inspect():
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    if not question:
        return jsonify({"error": "กรุณาระบุคำถามที่ต้องการตรวจสอบ"}), 400

    run_llm = bool(data.get("run_llm", False))
    if run_llm:
        bot_text, files, links, debug_data = current_app.extensions["ask_gemini"](question, return_debug=True)
        debug_data["user_message"] = question
        debug_data["bot_answer"] = bot_text
        debug_data["is_live_test"] = True
        return jsonify(debug_data)
    else:
        debug_data = current_app.extensions["generate_chat_debug_analysis"](question, bot_answer=None)
        debug_data["user_message"] = question
        debug_data["bot_answer"] = "(โหมดพรีวิวการค้นหา: ไม่ได้เรียก Gemini API เพื่อประหยัดโควตา)"
        debug_data["is_live_test"] = True
        return jsonify(debug_data)
