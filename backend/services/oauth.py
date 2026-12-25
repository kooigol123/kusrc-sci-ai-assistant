"""OAuth state สำหรับ LINE Login"""
import hmac
import secrets
import time

from flask import current_app, session as flask_session
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

_OAUTH_STATE_MAX_AGE = 600  # อายุ OAuth state สูงสุด 10 นาที
_USED_OAUTH_STATES = {}     # ป้องกัน Replay Attack เมื่อสลับเบราว์เซอร์บนมือถือ


def _generate_oauth_state():
    """สร้าง OAuth state ที่ลงลายเซ็น HMAC เพื่อให้ตรวจสอบได้แม้ iOS/Android สลับเบราว์เซอร์ตอน Callback"""
    s = URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="line-oauth-state")
    state = s.dumps({"n": secrets.token_hex(8)})
    flask_session["oauth_state"] = state
    return state


def _verify_oauth_state(state, saved_state):
    """ตรวจสอบ OAuth state ทั้งจาก Session Cookie และลายเซ็น HMAC พร้อมป้องกันการใช้ซ้ำ"""
    if not state:
        return False
    now = time.time()
    expired_keys = [k for k, ts in _USED_OAUTH_STATES.items() if now - ts > _OAUTH_STATE_MAX_AGE]
    for k in expired_keys:
        _USED_OAUTH_STATES.pop(k, None)
    if state in _USED_OAUTH_STATES:
        return False
    if saved_state and hmac.compare_digest(state, saved_state):
        _USED_OAUTH_STATES[state] = now
        return True
    try:
        s = URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="line-oauth-state")
        s.loads(state, max_age=_OAUTH_STATE_MAX_AGE)
        _USED_OAUTH_STATES[state] = now
        return True
    except (BadSignature, SignatureExpired):
        return False
