"""ตัวช่วยเรื่องเวลา ใช้ร่วมกันทั้งระบบ"""
from datetime import datetime, timedelta as _td, timezone


def utc_now() -> datetime:
    """ส่งคืน naive UTC datetime (ทดแทน datetime.utcnow() ที่ deprecated ใน Python 3.12+)"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _get_thai_date_str() -> str:
    """ส่งคืนวันที่ไทยปัจจุบัน YYYY-MM-DD (UTC+7) สำหรับรีเซ็ตโควตา Guest รายวัน"""
    return (utc_now() + _td(hours=7)).strftime("%Y-%m-%d")


def to_thai_time(dt):
    """แปลง UTC datetime เป็นเวลาไทย UTC+7"""
    if dt is None:
        return "-"
    from datetime import timedelta
    thai = dt + timedelta(hours=7)
    return thai.strftime("%d/%m/%Y %H:%M")
