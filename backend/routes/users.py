from flask import Blueprint,request,jsonify
from backend.services.auth_guard import admin_required
from backend.models import LineUser
from backend.utils import to_thai_time

users_bp = Blueprint("users", __name__)

@users_bp.route("/api/admin/users")
@admin_required
def api_admin_users():
    """รายชื่อผู้ใช้ที่ login ด้วย LINE"""
    page     = request.args.get("page", 1, type=int)
    per_page = 20
    users = LineUser.query.order_by(LineUser.last_login.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    result = []
    for u in users.items:
        result.append({
            "id":           u.id,
            "line_user_id": u.line_user_id,
            "display_name": u.display_name,
            "picture_url":  u.picture_url,
            "first_login":  to_thai_time(u.first_login),
            "last_login":   to_thai_time(u.last_login),
            "login_count":  u.login_count or 1,
        })
    return jsonify({
        "users":   result,
        "total":   users.total,
        "pages":   users.pages,
        "current": page,
    })
