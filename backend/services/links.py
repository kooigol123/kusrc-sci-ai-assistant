"""แคชรายการลิงก์ที่แอดมินซ่อนไว้"""
from backend.models import DiscoveredLink
from backend.services.settings import invalidate_stats_cache

# ห้าม import ตัวแปรนี้ไปใช้ตรงๆ เพราะค่าถูกเปลี่ยนใหม่เรื่อยๆ ให้เรียก get_ignored_urls()
_IGNORED_URLS_CACHE = None


def invalidate_links_cache():
    global _IGNORED_URLS_CACHE
    _IGNORED_URLS_CACHE = None
    invalidate_stats_cache()


def get_ignored_urls():
    global _IGNORED_URLS_CACHE
    if _IGNORED_URLS_CACHE is not None:
        return _IGNORED_URLS_CACHE
    try:
        _IGNORED_URLS_CACHE = {l.url.rstrip("/").lower() for l in DiscoveredLink.query.filter_by(is_ignored=True).all()}
    except Exception:
        _IGNORED_URLS_CACHE = set()
    return _IGNORED_URLS_CACHE
