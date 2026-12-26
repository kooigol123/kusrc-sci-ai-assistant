"""API สำรองและนำเข้าข้อมูลหน้าเว็บที่บอทใช้ตอบ"""
import json
import os
from datetime import datetime

from flask import Blueprint, Response, current_app, jsonify, request

from backend.config import BASE_DIR
from backend.models import ScrapedPage, ScrapeLog, db
from backend.services.auth_guard import admin_required
from backend.utils import utc_now

knowledge_bp = Blueprint("knowledge", __name__)


@knowledge_bp.route("/api/admin/knowledge/export", methods=["GET"])
@admin_required
def export_knowledge():
    pages = ScrapedPage.query.order_by(ScrapedPage.id.asc()).all()
    payload = {
        "exported_at": utc_now().isoformat(),
        "count": len(pages),
        "pages": [{
            "url": p.url,
            "category": p.category or "auto",
            "content": p.content or "",
            "last_scraped": p.last_scraped.isoformat() if p.last_scraped else None
        } for p in pages]
    }
    json_bytes = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    filename = f"kusrc_knowledge_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    return Response(
        json_bytes,
        mimetype="application/json",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Content-Type": "application/json; charset=utf-8"
        }
    )


@knowledge_bp.route("/api/admin/knowledge/import", methods=["POST"])
@admin_required
def import_knowledge():
    pages_data = []
    if "file" in request.files:
        uploaded_file = request.files["file"]
        if not uploaded_file or uploaded_file.filename == "":
            return jsonify({"success": False, "error": "กรุณาเลือกไฟล์ JSON สำหรับนำเข้า"}), 400
        try:
            raw_data = json.load(uploaded_file)
            if isinstance(raw_data, dict) and "pages" in raw_data:
                pages_data = raw_data["pages"]
            elif isinstance(raw_data, list):
                pages_data = raw_data
            else:
                return jsonify({"success": False, "error": "รูปแบบไฟล์ JSON ไม่ถูกต้อง"}), 400
        except Exception as e:
            return jsonify({"success": False, "error": f"อ่านไฟล์ JSON ไม่สำเร็จ: {str(e)}"}), 400
    else:
        req_json = request.get_json(silent=True) or {}
        if req_json.get("use_default_seed"):
            seed_path = os.path.join(BASE_DIR, "static", "seed_scraped_pages.json")
            if not os.path.exists(seed_path):
                return jsonify({"success": False, "error": "ไม่พบไฟล์ seed_scraped_pages.json ในระบบ"}), 404
            with open(seed_path, "r", encoding="utf-8") as f:
                pages_data = json.load(f)
        elif "pages" in req_json:
            pages_data = req_json["pages"]
        elif isinstance(req_json, list):
            pages_data = req_json
        else:
            return jsonify({"success": False, "error": "ไม่พบข้อมูลสำหรับนำเข้า"}), 400

    if not isinstance(pages_data, list) or len(pages_data) == 0:
        return jsonify({"success": False, "error": "ไม่พบรายการหน้าเว็บในข้อมูลที่ส่งมา"}), 400

    imported = 0
    updated = 0
    for item in pages_data:
        url = item.get("url") or item.get("source")
        if not url:
            continue
        content = item.get("content", "")
        category = item.get("category", "auto")
        existing = ScrapedPage.query.filter_by(url=url).first()
        if existing:
            existing.content = content
            existing.category = category
            existing.last_scraped = utc_now()
            updated += 1
        else:
            db.session.add(ScrapedPage(
                url=url,
                category=category,
                content=content,
                last_scraped=utc_now()
            ))
            imported += 1

    try:
        db.session.commit()
        total_affected = imported + updated
        log = ScrapeLog(
            trigger="import_backup",
            pages=total_affected,
            status="done",
            started_at=utc_now(),
            finished_at=utc_now()
        )
        db.session.add(log)
        db.session.commit()

        # ซิงก์เข้า memory context และลิงก์ทันที
        current_app.extensions["load_context_from_db"]()
        current_app.extensions["sync_discovered_links_from_db"]()

        return jsonify({
            "success": True,
            "message": f"นำเข้าข้อมูลสำเร็จ: เพิ่มใหม่ {imported} หน้า, อัปเดต {updated} หน้า (รวม {total_affected} หน้า)",
            "imported": imported,
            "updated": updated,
            "total": total_affected
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": f"เกิดข้อผิดพลาดในการบันทึก: {str(e)}"}), 500
