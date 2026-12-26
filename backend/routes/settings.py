from flask import Blueprint,request,jsonify
from backend.services.auth_guard import admin_required
from backend.services.settings import set_setting
settings_bp = Blueprint("settings",__name__)

@settings_bp.route("/api/admin/settings/guest_mode", methods=["POST"])
@admin_required
def api_toggle_guest_mode():
    data = request.get_json(silent=True) or {}
    enabled = bool(data.get("enabled", False))
    set_setting("guest_mode", "true" if enabled else "false")
    return jsonify({
        "success": True,
        "enabled": enabled,
        "message": "เปิดโหมดทดลองใช้งานแล้ว" if enabled else "ปิดโหมดทดลองใช้งานแล้ว"
    })
    
@settings_bp.route("/api/admin/settings/faq_mode", methods=["POST"])
@admin_required
def api_toggle_faq_mode():
    data = request.get_json(silent=True) or {}
    enabled = bool(data.get("enabled", True))
    set_setting("faq_enabled", "true" if enabled else "false")
    return jsonify({
        "success": True,
        "enabled": enabled,
        "message": "เปิดใช้งานคลังข้อมูล FAQ ในระบบ AI แล้ว" if enabled else "ปิดการใช้งานคลังข้อมูล FAQ ชั่วคราวแล้ว"
    })