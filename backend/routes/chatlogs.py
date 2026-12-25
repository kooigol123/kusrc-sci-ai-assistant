"""API ประวัติแชท สำหรับแอดมิน"""
import re

from flask import Blueprint, jsonify, request

from backend.models import ChatLog
from backend.services.auth_guard import admin_required
from backend.utils import to_thai_time

chatlogs_bp = Blueprint("chatlogs", __name__)
@chatlogs_bp.route("/api/admin/chatlogs")
@admin_required
def api_chatlogs():
    page     = request.args.get("page", 1, type=int)
    per_page = 20
    logs = ChatLog.query.order_by(ChatLog.timestamp.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    logs_data = []
    for l in logs.items:
        conf = None
        if l.debug_info:
            try:
                m = re.search(r'"confidence_score":\s*(\d+)', l.debug_info)
                if m:
                    conf = int(m.group(1))
            except Exception:
                pass
        logs_data.append({
            "id":           l.id,
            "user_message": l.user_message,
            "bot_answer":   l.bot_answer[:200] + "..." if len(l.bot_answer) > 200 else l.bot_answer,
            "raw_answer":   l.bot_answer,
            "timestamp":    to_thai_time(l.timestamp),
            "session_id":   l.session_id or "-",
            "is_guest":     bool(getattr(l, "is_guest", False)),
            "has_debug":    bool(getattr(l, "debug_info", None)),
            "feedback":     l.feedback,
            "confidence":   conf,
        })
    return jsonify({
        "logs": logs_data,
        "total": logs.total,
        "pages": logs.pages,
        "current_page": page,
    })

def _sanitize_csv_cell(val) -> str:
    """ป้องกัน CSV Formula Injection (Excel/Sheets) เมื่อข้อความขึ้นต้นด้วยอักขระสูตร"""
    s = "" if val is None else str(val)
    if s.lstrip().startswith(("=", "+", "-", "@")) or s.startswith(("\t", "\r")):
        return "'" + s
    return s

@chatlogs_bp.route("/api/admin/chatlogs/export")
@admin_required
def export_chatlogs():
    import csv, io
    logs = ChatLog.query.order_by(ChatLog.timestamp.desc()).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Timestamp", "Session ID", "User Type", "User Message", "Bot Answer"])
    for l in logs:
        user_type = "Guest" if getattr(l, "is_guest", False) else "LINE User"
        writer.writerow([
            l.id,
            _sanitize_csv_cell(to_thai_time(l.timestamp)),
            _sanitize_csv_cell(l.session_id or ""),
            _sanitize_csv_cell(user_type),
            _sanitize_csv_cell(l.user_message),
            _sanitize_csv_cell(l.bot_answer),
        ])
    output.seek(0)
    from flask import Response
    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=chat_logs.csv"}
    )