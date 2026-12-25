"""ตัวตรวจสิทธิ์ก่อนเข้า route"""
from functools import wraps

from flask import jsonify, redirect, request, session as flask_session, url_for

from backend.services.settings import get_setting


def login_required(f):
    """บังคับ login ด้วย LINE หรือเข้าด้วยโหมด Guest ก่อนเข้าใช้งาน"""
    @wraps(f)
    def decorated(*args, **kwargs):
        is_api = request.is_json or request.path.startswith("/api/") or request.path == "/chat"
        if flask_session.get("is_guest"):
            if get_setting("guest_mode", "true") == "true":
                if not flask_session.get("line_picture"):
                    flask_session["line_picture"] = "/static/img/guest_avatar.png"
                return f(*args, **kwargs)
            else:
                flask_session.clear()
                if is_api:
                    return jsonify({"error": "Unauthorized", "redirect": url_for("auth.login_page")}), 401
                return redirect(url_for("auth.login_page"))
        if not flask_session.get("line_user_id"):
            if is_api:
                return jsonify({"error": "Unauthorized", "redirect": url_for("auth.login_page")}), 401
            return redirect(url_for("auth.login_page"))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    """บังคับ login admin ก่อนเข้า admin panel"""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not flask_session.get("admin_logged_in"):
            if request.path.startswith("/api/"):
                return jsonify({"error": "Unauthorized"}), 401
            return redirect(url_for("admin.admin_login"))
        return f(*args, **kwargs)
    return decorated
