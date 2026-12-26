"""API จัดการลิงก์ที่ระบบค้นพบ สำหรับแอดมิน"""
from urllib.parse import unquote

import requests
from flask import Blueprint, current_app, jsonify, request

from backend.models import DiscoveredLink, db
from backend.services.auth_guard import admin_required
from backend.services.links import invalidate_links_cache
from backend.utils import to_thai_time, utc_now

links_bp = Blueprint("links", __name__)


@links_bp.route("/api/admin/discovered-links")
@admin_required
def api_admin_discovered_links():
    summary_only = bool(request.args.get("summary_only", 0, type=int))
    if summary_only:
        from sqlalchemy import case, func
        row = db.session.query(
            func.count(case((DiscoveredLink.is_ignored == False, DiscoveredLink.id))).label("total"),
            func.count(case(((DiscoveredLink.is_system_mapped == False) & (DiscoveredLink.is_ignored == False), DiscoveredLink.id))).label("unmapped_count"),
            func.count(case(((DiscoveredLink.is_system_mapped == True) & (DiscoveredLink.is_ignored == False), DiscoveredLink.id))).label("mapped_count"),
            func.count(case((DiscoveredLink.is_ignored == True, DiscoveredLink.id))).label("ignored_count")
        ).first()
        return jsonify({
            "total": row.total if row else 0,
            "unmapped_count": row.unmapped_count if row else 0,
            "mapped_count": row.mapped_count if row else 0,
            "ignored_count": row.ignored_count if row else 0,
            "links": []
        })

    search = request.args.get("search", "").strip()
    status_filter = request.args.get("status", "all")

    query = DiscoveredLink.query
    if search:
        query = query.filter(
            (DiscoveredLink.url.ilike(f"%{search}%")) |
            (DiscoveredLink.title.ilike(f"%{search}%")) |
            (DiscoveredLink.source_page.ilike(f"%{search}%"))
        )

    if status_filter == "unmapped":
        query = query.filter(DiscoveredLink.is_system_mapped == False, DiscoveredLink.is_ignored == False)
    elif status_filter == "mapped":
        query = query.filter(DiscoveredLink.is_system_mapped == True, DiscoveredLink.is_ignored == False)
    elif status_filter == "ignored":
        query = query.filter(DiscoveredLink.is_ignored == True)
    elif status_filter == "active":
        query = query.filter(DiscoveredLink.is_ignored == False)
    # "all": คืนค่าทุกรายการเพื่อให้ฝั่ง Frontend แคชและสลับแท็บได้ทันทีโดยไม่ต้องโหลดใหม่

    links = query.order_by(
        DiscoveredLink.is_ignored.asc(),
        DiscoveredLink.is_system_mapped.asc(),
        DiscoveredLink.mapped_at.desc(),
        DiscoveredLink.last_seen.desc()
    ).all()

    if status_filter == "all" and not search:
        total = sum(1 for l in links if not l.is_ignored)
        unmapped_count = sum(1 for l in links if not l.is_system_mapped and not l.is_ignored)
        mapped_count = sum(1 for l in links if l.is_system_mapped and not l.is_ignored)
        ignored_count = sum(1 for l in links if l.is_ignored)
    else:
        from sqlalchemy import case, func
        row = db.session.query(
            func.count(case((DiscoveredLink.is_ignored == False, DiscoveredLink.id))).label("total"),
            func.count(case(((DiscoveredLink.is_system_mapped == False) & (DiscoveredLink.is_ignored == False), DiscoveredLink.id))).label("unmapped_count"),
            func.count(case(((DiscoveredLink.is_system_mapped == True) & (DiscoveredLink.is_ignored == False), DiscoveredLink.id))).label("mapped_count"),
            func.count(case((DiscoveredLink.is_ignored == True, DiscoveredLink.id))).label("ignored_count")
        ).first()
        total = row.total if row else 0
        unmapped_count = row.unmapped_count if row else 0
        mapped_count = row.mapped_count if row else 0
        ignored_count = row.ignored_count if row else 0

    return jsonify({
        "total": total,
        "unmapped_count": unmapped_count,
        "mapped_count": mapped_count,
        "ignored_count": ignored_count,
        "links": [
            {
                "id": l.id,
                "url": l.url,
                "url_decoded": unquote(l.url or ""),
                "title": l.title,
                "source_page": l.source_page,
                "source_page_decoded": unquote(l.source_page or "") if l.source_page else "",
                "category": l.category,
                "link_type": getattr(l, "link_type", "website") or ("document" if any(l.url.lower().endswith(ext) for ext in (".pdf", ".doc", ".docx", ".xls", ".xlsx")) else "website"),
                "is_system_mapped": bool(l.is_system_mapped),
                "is_ignored": bool(getattr(l, "is_ignored", False)),
                "mapped_at": to_thai_time(l.mapped_at) if getattr(l, "mapped_at", None) else "-",
                "last_seen": to_thai_time(l.last_seen).split(" ")[0] if l.last_seen else "-"
            }
            for l in links
        ]
    })


@links_bp.route("/api/admin/discovered-links/<int:link_id>", methods=["PUT"])
@admin_required
def api_admin_update_discovered_link(link_id):
    link = db.session.get(DiscoveredLink, link_id)
    if not link:
        return jsonify({"error": "ไม่พบข้อมูลลิงก์ที่ต้องการแก้ไข"}), 404
    data = request.get_json(silent=True) or {}
    title = data.get("title", "").strip()
    url = data.get("url", "").strip()
    link_type = data.get("link_type", "website")
    is_mapped = data.get("is_system_mapped", True)
    is_ignored = data.get("is_ignored", False)

    if title:
        link.title = title
    if url:
        link.url = url
    if link_type in ("website", "document"):
        link.link_type = link_type

    new_mapped = bool(is_mapped)
    if new_mapped:
        if not link.is_system_mapped or not getattr(link, "mapped_at", None):
            link.mapped_at = utc_now()
    else:
        link.mapped_at = None
    link.is_system_mapped = new_mapped
    link.is_ignored = bool(is_ignored)

    db.session.commit()
    invalidate_links_cache()
    return jsonify({
        "success": True,
        "message": "บันทึกข้อมูลเรียบร้อยแล้ว",
        "link": {
            "id": link.id,
            "title": link.title,
            "url": link.url,
            "url_decoded": unquote(link.url or ""),
            "link_type": link.link_type,
            "is_system_mapped": link.is_system_mapped,
            "is_ignored": link.is_ignored,
            "mapped_at": to_thai_time(link.mapped_at) if link.mapped_at else "-"
        }
    })


@links_bp.route("/api/admin/discovered-links/<int:link_id>/ignore", methods=["POST"])
@admin_required
def api_admin_ignore_discovered_link(link_id):
    link = db.session.get(DiscoveredLink, link_id)
    if not link:
        return jsonify({"error": "ไม่พบข้อมูลลิงก์"}), 404
    data = request.get_json(silent=True) or {}
    if "ignored" in data:
        link.is_ignored = bool(data["ignored"])
    else:
        link.is_ignored = not bool(link.is_ignored)

    db.session.commit()
    invalidate_links_cache()
    return jsonify({
        "success": True,
        "is_ignored": link.is_ignored,
        "message": "ซ่อนลิงก์เรียบร้อยแล้ว" if link.is_ignored else "ยกเลิกการซ่อนเรียบร้อยแล้ว"
    })


@links_bp.route("/api/admin/discovered-links/bulk", methods=["POST"])
@admin_required
def api_admin_bulk_discovered_links():
    data = request.get_json(silent=True) or {}
    ids = data.get("ids", [])
    action = data.get("action", "")

    if not ids or not isinstance(ids, list):
        return jsonify({"error": "กรุณาเลือกอย่างน้อย 1 รายการ"}), 400

    links = DiscoveredLink.query.filter(DiscoveredLink.id.in_(ids)).all()
    count = len(links)

    if action == "map":
        for l in links:
            l.is_system_mapped = True
            l.is_ignored = False
            if not getattr(l, 'mapped_at', None):
                l.mapped_at = utc_now()
        msg = f"เปิดใช้งาน {count} รายการสำเร็จ"
    elif action == "ignore":
        for l in links:
            l.is_ignored = True
        msg = f"ซ่อน {count} รายการสำเร็จ"
    elif action == "unignore":
        for l in links:
            l.is_ignored = False
        msg = f"ยกเลิกการซ่อน {count} รายการสำเร็จ"
    else:
        return jsonify({"error": "Action ไม่ถูกต้อง"}), 400

    db.session.commit()
    invalidate_links_cache()
    return jsonify({"success": True, "count": count, "message": msg})


@links_bp.route("/api/admin/discovered-links/resync", methods=["POST"])
@admin_required
def api_admin_discovered_links_resync():
    total, new_count = current_app.extensions["sync_discovered_links_from_db"]()
    return jsonify({
        "success": True,
        "total": total,
        "new": new_count,
        "message": f"สแกนสำเร็จ พบลิงก์ทั้งหมด {total} รายการ (ลิงก์ใหม่ {new_count} รายการ)"
    })


@links_bp.route("/api/admin/discovered-links/auto-verify", methods=["POST"])
@admin_required
def api_admin_discovered_links_auto_verify():
    """
    Smart Auto-Verification สำหรับ Discovered Links:
    1. ตรวจสอบสถานะการเชื่อมต่อ (Alive/HTTP Status) แบบ Multi-threaded
    2. คัดกรองและเปิดใช้งาน (Auto-Activate) เฉพาะบริการและเอกสาร มก. ที่จำเป็นและใช้งานได้จริง
    3. ซ่อนลิงก์เสียถาวร (HTTP 404, 410 หรือ URL สะกดผิด/ไฟล์วิดีโอ) โดยอัตโนมัติ
    """
    try:
        from concurrent.futures import ThreadPoolExecutor

        unmapped_links = DiscoveredLink.query.filter_by(is_system_mapped=False, is_ignored=False).all()
        if not unmapped_links:
            return jsonify({
                "success": True,
                "total_checked": 0,
                "activated_count": 0,
                "dead_count": 0,
                "skipped_count": 0,
                "message": "ไม่มีลิงก์ที่รอการตรวจสอบ (ทุกลิงก์ได้รับการจัดสถานะเรียบร้อยแล้ว)"
            })

        def is_essential_link(title, url):
            title = (title or "").lower()
            url = (url or "").lower()
            # ข้ามลิงก์ที่ไม่พึงประสงค์
            if any(bad in url for bad in ("login_admin", "login_c.php", "wp-admin", "wp-login", ".mp4", ".avi", ".mov")):
                return False
            if "admissionssrc.ku.ac.th" in url:
                return False
            # รับสมัคร / TCAS
            if any(k in url or k in title for k in ("tcas", "criteria", "announce", "เกณฑ์การรับสมัคร", "โครงการขยายโอกาส", "รับตรง")):
                return True
            # ทะเบียน & คำร้อง & เอกสารสำคัญ
            if any(k in url or k in title for k in ("curriculum", "download.php", "rules", "help_pay", "help_reg", "ข้อบังคับ", "คำร้อง", "ผ่อนผัน", "กยศ", "ปฏิทิน", "table_test", "ตารางคุมสอบ", "กู้ยืม")):
                return True
            # หลักสูตรสาขาวิชา มก.
            if "listcur.aspx" in url and any(k in title for k in ("วิทยาการคอมพิวเตอร์", "เทคโนโลยีสารสนเทศ", "ดิจิทัล", "เคมี", "ฟิสิกส์", "คณิตศาสตร์", "สิ่งแวดล้อม", "วิศวกรรม")):
                return True
            # บริการกลาง
            if any(h in url for h in ("dorms.src.ku.ac.th", "accounts.ku.ac.th", "isea.ku.ac.th", "verify.src.ku.ac.th", "my.ku.th", "nisit.ku.ac.th")):
                return True
            # เอกสาร PDF ระเบียบ/คู่มือ
            if url.endswith(".pdf") and any(k in url or k in title for k in ("ระเบียบ", "ข้อบังคับ", "tcas", "help", "คู่มือ", "คำร้อง", "ประกาศ")):
                return True
            return False

        def check_health(link_obj):
            url = link_obj.url
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
            try:
                r = requests.head(url, timeout=3.5, headers=headers, allow_redirects=True)
                if r.status_code == 405:
                    r = requests.get(url, timeout=3.5, headers=headers, stream=True)
                is_alive = (r.status_code < 400)
                return link_obj.id, is_alive, r.status_code
            except Exception:
                return link_obj.id, False, 0

        with ThreadPoolExecutor(max_workers=15) as executor:
            check_results = list(executor.map(check_health, unmapped_links))

        status_map = {cid: (alive, code) for cid, alive, code in check_results}

        activated_count = 0
        dead_count = 0
        skipped_count = 0
        now = utc_now()

        for l in unmapped_links:
            alive, code = status_map.get(l.id, (False, 0))
            essential = is_essential_link(l.title, l.url)

            # 1. จำเป็น + เข้าถึงได้ -> Auto-Activate
            if essential and alive:
                l.is_system_mapped = True
                l.is_ignored = False
                l.mapped_at = now
                activated_count += 1
            # 2. ลิงก์เสียถาวร (HTTP 404, 410 หรือโดเมนพิมพ์ผิด/ไฟล์วิดีโอ) -> Auto-Hide
            elif code in (404, 410) or "admissionssrc.ku.ac.th" in l.url or any(l.url.lower().endswith(ext) for ext in (".mp4", ".avi", ".mov")):
                l.is_ignored = True
                dead_count += 1
            else:
                skipped_count += 1

        db.session.commit()
        invalidate_links_cache()

        return jsonify({
            "success": True,
            "total_checked": len(unmapped_links),
            "activated_count": activated_count,
            "dead_count": dead_count,
            "skipped_count": skipped_count,
            "message": f"ตรวจสอบสำเร็จ: เปิดใช้งานบริการจำเป็น {activated_count} รายการ, ซ่อนลิงก์เสีย {dead_count} รายการ, คงไว้รอพิจารณา {skipped_count} รายการ"
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": f"เกิดข้อผิดพลาดในการตรวจสอบ: {str(e)}"}), 500
