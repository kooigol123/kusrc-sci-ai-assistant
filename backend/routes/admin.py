"""ล็อกอินแอดมินและหน้า Dashboard (API ของแอดมินยังอยู่ใน app.py)"""
import hmac
import secrets
import time

from flask import Blueprint, redirect, render_template, request, session as flask_session, url_for

from backend.config import ADMIN_PASSWORD, ADMIN_USERNAME
from backend.services.auth_guard import admin_required
from backend.services.rate_limit import _RATE_LIMIT_LOCK, _prune_sliding_window

admin_bp = Blueprint("admin", __name__)

# Rate-limit หน้า login (in-memory; Render ใช้ worker เดียว จึงเพียงพอ)
_login_attempts  = {}     # ip -> [timestamps ของครั้งที่ล้มเหลว]
_LOGIN_MAX_TRIES = 5
_LOGIN_WINDOW    = 300    # 5 นาที


def _client_ip():
    # ยึด request.remote_addr เพื่อกันการปลอม X-Forwarded-For (บน Render ใช้ ProxyFix อัปเดตให้แล้ว)
    return request.remote_addr or "unknown"


def _login_blocked(ip):
    with _RATE_LIMIT_LOCK:
        tries = _prune_sliding_window(_login_attempts, ip, _LOGIN_WINDOW)
        if tries:
            _login_attempts[ip] = tries
        else:
            _login_attempts.pop(ip, None)
        return len(tries) >= _LOGIN_MAX_TRIES


@admin_bp.route("/admin")
@admin_bp.route("/admin/login", methods=["GET"])
def admin_login():
    if flask_session.get("admin_logged_in"):
        return redirect(url_for("admin.dashboard"))
    return render_template("admin_login.html")


@admin_bp.route("/admin/login", methods=["POST"])
def admin_auth():
    ip = _client_ip()
    if _login_blocked(ip):
        return render_template("admin_login.html",
            error="พยายามเข้าสู่ระบบบ่อยเกินไป กรุณารอสักครู่แล้วลองใหม่"), 429
    if not ADMIN_USERNAME or not ADMIN_PASSWORD:
        return render_template("admin_login.html",
            error="ระบบยังไม่ได้ตั้งค่าผู้ดูแล (ตั้ง ADMIN_USERNAME/ADMIN_PASSWORD ใน environment)"), 500
    username = request.form.get("username", "")
    password = request.form.get("password", "")
    ok = (hmac.compare_digest(username.encode("utf-8"), ADMIN_USERNAME.encode("utf-8"))
          and hmac.compare_digest(password.encode("utf-8"), ADMIN_PASSWORD.encode("utf-8")))
    if ok:
        with _RATE_LIMIT_LOCK:
            _login_attempts.pop(ip, None)   # ล้างประวัติเมื่อล็อกอินสำเร็จ
        flask_session["admin_logged_in"] = True
        flask_session["_csrf_token"] = secrets.token_urlsafe(32)
        flask_session.permanent = False
        return redirect(url_for("admin.dashboard"))
    with _RATE_LIMIT_LOCK:
        _login_attempts.setdefault(ip, []).append(time.time())
    return render_template("admin_login.html", error="ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง")


@admin_bp.route("/admin/logout")
def admin_logout():
    flask_session.pop("admin_logged_in", None)
    return redirect(url_for("admin.admin_login"))


@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    return render_template("dashboard.html")
