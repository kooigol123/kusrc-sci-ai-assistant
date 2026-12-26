"""API สั่งดึงข้อมูลเว็บและดูสถานะ สำหรับแอดมิน"""
from flask import Blueprint, current_app, jsonify

from backend.models import ScrapeLog
from backend.services.auth_guard import admin_required
from backend.utils import to_thai_time

scrape_bp = Blueprint("scrape", __name__)


@scrape_bp.route("/admin/scrape", methods=["POST"])
@admin_required
def admin_scrape():
    current_app.extensions["scrape_in_background"](trigger="manual")
    return jsonify({"message": "เริ่ม scrape ในพื้นหลังแล้วครับ"})


@scrape_bp.route("/admin/scrape/status")
@admin_required
def scrape_status():
    logs = ScrapeLog.query.order_by(ScrapeLog.started_at.desc()).limit(5).all()
    return jsonify([{
        "id": l.id, "trigger": l.trigger, "status": l.status, "pages": l.pages,
        "started_at":  to_thai_time(l.started_at),
        "finished_at": to_thai_time(l.finished_at),
    } for l in logs])
