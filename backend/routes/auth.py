"""ล็อกอินด้วย LINE และโหมดทดลองใช้งาน (Guest)"""
import secrets
from urllib.parse import urlencode

import requests
from flask import Blueprint, redirect, render_template, request, session as flask_session, url_for

from backend.config import LINE_CLIENT_ID, LINE_CLIENT_SECRET, LINE_REDIRECT_URI
from backend.models import LineUser, db
from backend.services.oauth import _generate_oauth_state, _verify_oauth_state
from backend.services.settings import get_setting
from backend.utils import _get_thai_date_str, utc_now

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login")
def login_page():
    # ถ้าล็อกอินด้วย LINE ตัวจริงแล้ว ให้ redirect ไปหน้าแชท
    if flask_session.get("line_user_id") and not flask_session.get("is_guest"):
        return redirect(url_for("chat.index"))
    guest_mode = (get_setting("guest_mode", "true") == "true")

    # สร้าง Direct Universal Link สำหรับเปิดแอป LINE ในเครื่องอัตโนมัติบนมือถือ
    line_auth_url = None
    if LINE_CLIENT_ID:
        state = _generate_oauth_state()
        params = {
            "response_type": "code",
            "client_id":     LINE_CLIENT_ID,
            "redirect_uri":  LINE_REDIRECT_URI,
            "scope":         "profile openid",
            "state":         state,
            "bot_prompt":    "normal"
        }
        line_auth_url = "https://access.line.me/oauth2/v2.1/authorize?" + urlencode(params)

    return render_template("login.html", guest_mode_enabled=guest_mode, line_auth_url=line_auth_url)


@auth_bp.route("/auth/guest")
def guest_login():
    if get_setting("guest_mode", "true") != "true":
        return redirect(url_for("auth.login_page"))
    today_th = _get_thai_date_str()
    existing_id = str(flask_session.get("line_user_id", ""))
    if flask_session.get("is_guest") and existing_id.startswith("guest_"):
        if flask_session.get("guest_quota_date") != today_th:
            flask_session["guest_question_count"] = 0
            flask_session["guest_quota_date"] = today_th
        else:
            flask_session.setdefault("guest_question_count", 0)
        flask_session.permanent = True
        return redirect(url_for("chat.index"))
    guest_id = f"guest_{secrets.token_hex(6)}"
    flask_session.permanent = True
    flask_session["is_guest"] = True
    flask_session["guest_question_count"] = 0
    flask_session["guest_quota_date"] = today_th
    flask_session["line_user_id"] = guest_id
    flask_session["line_display_name"] = "ทดลองใช้งาน (Guest)"
    flask_session["line_picture"] = "/static/img/guest_avatar.png"
    flask_session["db_user_id"] = None
    return redirect(url_for("chat.index"))


@auth_bp.route("/auth/line")
def line_login():
    if not LINE_CLIENT_ID:
        return redirect(url_for("auth.login_page"))
    state = _generate_oauth_state()
    params = {
        "response_type": "code",
        "client_id":     LINE_CLIENT_ID,
        "redirect_uri":  LINE_REDIRECT_URI,
        "scope":         "profile openid",
        "state":         state,
        "bot_prompt":    "normal",
    }
    return redirect("https://access.line.me/oauth2/v2.1/authorize?" + urlencode(params))


@auth_bp.route("/auth/callback")
@auth_bp.route("/auth/line/callback")
def line_callback():
    code  = request.args.get("code")
    state = request.args.get("state")
    saved_state = flask_session.pop("oauth_state", None)
    # บังคับตรวจ OAuth state เสมอ ป้องกัน Login CSRF / Session Fixation
    if not code or not _verify_oauth_state(state, saved_state):
        return redirect(url_for("auth.login_page"))

    try:
        token_res = requests.post("https://api.line.me/oauth2/v2.1/token", data={
            "grant_type":    "authorization_code",
            "code":          code,
            "redirect_uri":  LINE_REDIRECT_URI,
            "client_id":     LINE_CLIENT_ID,
            "client_secret": LINE_CLIENT_SECRET,
        }, timeout=10)
        access_token = token_res.json().get("access_token") if token_res.ok else None
        if not access_token:
            return redirect(url_for("auth.login_page"))

        prof_res = requests.get(
            "https://api.line.me/v2/profile",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10,
        )
        profile = prof_res.json() if prof_res.ok else {}
    except Exception as e:
        print(f"[LINE Auth] Callback error: {e}")
        return redirect(url_for("auth.login_page"))

    line_uid = profile.get("userId")
    if not line_uid:
        return redirect(url_for("auth.login_page"))

    user = LineUser.query.filter_by(line_user_id=line_uid).first()
    if not user:
        user = LineUser(
            line_user_id = line_uid,
            display_name = profile.get("displayName"),
            picture_url  = profile.get("pictureUrl"),
            login_count  = 1,
        )
        db.session.add(user)
    else:
        user.last_login   = utc_now()
        user.display_name = profile.get("displayName")
        user.picture_url  = profile.get("pictureUrl")
        user.login_count  = (user.login_count or 1) + 1
    db.session.commit()

    flask_session.permanent            = True
    flask_session["is_guest"]          = False
    flask_session.pop("guest_question_count", None)
    flask_session["db_user_id"]        = user.id
    flask_session["line_user_id"]      = line_uid
    flask_session["line_display_name"] = profile.get("displayName")
    flask_session["line_picture"]      = profile.get("pictureUrl")
    return redirect(url_for("chat.index"))


@auth_bp.route("/auth/line/logout")
def line_logout():
    flask_session.clear()
    return redirect("/login")
