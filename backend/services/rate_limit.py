"""จำกัดความถี่ใน RAM ต่อบัญชีผู้ใช้/เซสชัน (ไม่ใช้ IP เพื่อรองรับ Campus Wi-Fi NAT)"""
import threading
import time

_chat_rate_buckets = {}   # session_key -> [timestamps ภายใน 60 วินาทีล่าสุด]
_CHAT_RATE_LIMIT = 10     # สูงสุด 10 ข้อความต่อนาทีต่อคน (ป้องกันชนเพดาน Gemini 15 RPM)
_CHAT_RATE_WINDOW = 60
_RATE_LIMIT_LOCK = threading.Lock()


def _prune_sliding_window(buckets: dict, key: str, window: int, max_keys: int = 2000) -> list:
    """คัดกรอง timestamp ในหน้าต่างเวลา และล้างคีย์หมดอายุเพื่อคุมหน่วยความจำ"""
    now = time.time()
    if len(buckets) > max_keys:
        expired = [k for k, ts in list(buckets.items()) if not ts or (now - ts[-1]) >= window]
        for k in expired:
            buckets.pop(k, None)
    return [t for t in buckets.get(key, []) if now - t < window]


def _check_sliding_bucket(buckets: dict, key: str, limit: int, window: int) -> bool:
    """ตรวจสอบและบันทึกความถี่แบบ Sliding Window ภายใต้ Lock"""
    with _RATE_LIMIT_LOCK:
        timestamps = _prune_sliding_window(buckets, key, window)
        if len(timestamps) >= limit:
            if timestamps:
                buckets[key] = timestamps
            else:
                buckets.pop(key, None)
            return False
        timestamps.append(time.time())
        buckets[key] = timestamps
        return True


def _check_chat_rate_limit(session_key: str) -> bool:
    """ตรวจสอบความถี่การส่งแชทใน RAM (True = ผ่าน, False = ส่งถี่เกินไป)"""
    return _check_sliding_bucket(_chat_rate_buckets, session_key, _CHAT_RATE_LIMIT, _CHAT_RATE_WINDOW)
