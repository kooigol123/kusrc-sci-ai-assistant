"""การตั้งค่าระบบ และแคชสถิติของ Dashboard"""
from backend.models import SystemSetting, db

_SETTINGS_CACHE = {}
_STATS_CACHE = {"data": None, "ts": 0}
_STATS_CACHE_TTL = 15  # seconds


def invalidate_stats_cache():
    # แก้ค่าใน dict เดิม ห้ามสร้าง dict ใหม่ทับ เพราะไฟล์อื่น import ตัวนี้ไปใช้
    _STATS_CACHE.update(data=None, ts=0)


def get_setting(key, default="false"):
    if key in _SETTINGS_CACHE:
        return _SETTINGS_CACHE[key]
    try:
        s = SystemSetting.query.filter_by(key=key).first()
        val = s.value if s else default
        _SETTINGS_CACHE[key] = val
        return val
    except Exception:
        return default


def set_setting(key, value):
    try:
        s = SystemSetting.query.filter_by(key=key).first()
        if not s:
            s = SystemSetting(key=key, value=str(value))
            db.session.add(s)
        else:
            s.value = str(value)
        db.session.commit()
        _SETTINGS_CACHE[key] = str(value)
        invalidate_stats_cache()
        return True
    except Exception as e:
        db.session.rollback()
        print(f"[Setting Error] {e}")
        return False
