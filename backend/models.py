"""ตารางในฐานข้อมูล (db ยังไม่ผูกกับแอป app.py เป็นคนเรียก db.init_app)"""
from flask_sqlalchemy import SQLAlchemy

from backend.utils import utc_now

db = SQLAlchemy()


class ScrapedPage(db.Model):
    __tablename__ = "scraped_pages"
    id           = db.Column(db.Integer, primary_key=True)
    url          = db.Column(db.String(500), unique=True, nullable=False)
    category     = db.Column(db.String(100))
    content      = db.Column(db.Text, nullable=False)
    last_scraped = db.Column(db.DateTime, default=utc_now)


class ScrapeLog(db.Model):
    __tablename__ = "scrape_logs"
    id          = db.Column(db.Integer, primary_key=True)
    started_at  = db.Column(db.DateTime, default=utc_now)
    finished_at = db.Column(db.DateTime, nullable=True)
    pages       = db.Column(db.Integer, default=0)
    status      = db.Column(db.String(50), default="running")
    trigger     = db.Column(db.String(50), default="auto")


class ChatLog(db.Model):
    __tablename__ = "chat_log"
    id           = db.Column(db.Integer, primary_key=True)
    user_id      = db.Column(db.Integer, nullable=True)
    user_message = db.Column(db.Text, nullable=False)
    bot_answer   = db.Column(db.Text, nullable=False)
    timestamp    = db.Column(db.DateTime, default=utc_now, index=True)
    session_id   = db.Column(db.String(100), nullable=True)
    feedback     = db.Column(db.Integer, nullable=True)
    is_guest     = db.Column(db.Boolean, default=False, index=True)
    debug_info   = db.Column(db.Text, nullable=True)


class LineUser(db.Model):
    __tablename__ = "line_users"
    id            = db.Column(db.Integer, primary_key=True)
    line_user_id  = db.Column(db.String(100), unique=True, nullable=False)
    display_name  = db.Column(db.String(100))
    picture_url   = db.Column(db.String(300))
    first_login   = db.Column(db.DateTime, default=utc_now)
    last_login    = db.Column(db.DateTime, default=utc_now)
    login_count   = db.Column(db.Integer, default=1)


class FAQ(db.Model):
    __tablename__ = "faq"
    id         = db.Column(db.Integer, primary_key=True)
    question   = db.Column(db.Text, nullable=False)
    answer     = db.Column(db.Text, nullable=False)
    category   = db.Column(db.String(100), default="ทั่วไป")
    categories = db.Column(db.Text)   # JSON list หลายหมวด (#40) หมวดแรกตรงกับ category
    created_at = db.Column(db.DateTime, default=utc_now)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now)


class DiscoveredLink(db.Model):
    """ลิงก์ภายนอกเครือข่าย มก. ที่ตรวจพบจากการ Scrape หน้าเว็บและ FAQ"""
    __tablename__ = "discovered_links"
    id               = db.Column(db.Integer, primary_key=True)
    url              = db.Column(db.String(500), unique=True, nullable=False, index=True)
    title            = db.Column(db.String(255), nullable=True)
    source_page      = db.Column(db.String(500), nullable=True)
    category         = db.Column(db.String(100), default="ku-network")
    link_type        = db.Column(db.String(50), default="website")
    is_system_mapped = db.Column(db.Boolean, default=False)
    is_ignored       = db.Column(db.Boolean, default=False)
    mapped_at        = db.Column(db.DateTime, nullable=True)
    created_at       = db.Column(db.DateTime, default=utc_now)
    last_seen        = db.Column(db.DateTime, default=utc_now)


class SystemSetting(db.Model):
    """การตั้งค่าระบบ เช่น เปิด/ปิดโหมดทดลองใช้งาน"""
    __tablename__ = "system_settings"
    key   = db.Column(db.String(100), primary_key=True)
    value = db.Column(db.String(255), nullable=False)
