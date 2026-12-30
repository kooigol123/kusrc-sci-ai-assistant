"""API จัดการไฟล์ข้อมูลให้ AI (อัปโหลด PDF/DOCX/TXT → แปลงเป็น Markdown → แชทบอทใช้ตอบ)"""
import io

from flask import Blueprint, abort, current_app, jsonify, request, send_file
from sqlalchemy import or_
from sqlalchemy.orm import undefer

from backend.models import KnowledgeFile, db
from backend.services.auth_guard import admin_required
from backend.services.knowledge_files import (
    KNOWLEDGE_DEFAULT_CATEGORY, KNOWLEDGE_MAX_BYTES, KNOWLEDGE_TYPES, ConvertError,
    clean_category, clean_filename, clean_title, convert_to_markdown, default_title, file_type_of,
)
from backend.utils import utc_now

knowledge_files_bp = Blueprint("knowledge_files", __name__)

_MIMES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
}


def _get_file(file_id, *load):
    """ดึงไฟล์ตาม id (load = คอลัมน์ deferred ที่ต้องใช้ เช่น markdown, file_data) ไม่พบ → 404"""
    f = db.session.get(KnowledgeFile, file_id, options=[undefer(c) for c in load])
    if f is None:
        abort(404)
    return f


def _reload_context():
    current_app.extensions["load_knowledge_files"]()


def _to_dict(f, with_markdown=False):
    d = {
        "id": f.id, "title": f.title, "filename": f.filename, "file_type": f.file_type,
        "file_size": f.file_size or 0, "page_count": f.page_count, "category": f.category or KNOWLEDGE_DEFAULT_CATEGORY,
        "md_chars": f.md_chars or 0, "md_edited": bool(f.md_edited), "status": f.status, "error": f.error,
        "is_active": bool(f.is_active),
        "converted_at": f.converted_at.isoformat() if f.converted_at else None,
        "created_at": f.created_at.isoformat() if f.created_at else None,
        "updated_at": f.updated_at.isoformat() if f.updated_at else None,
    }
    if with_markdown:
        d["markdown"] = f.markdown or ""
    return d


def _read_upload():
    """อ่านไฟล์จากฟอร์ม คืน (ชื่อไฟล์, ประเภท, bytes) หรือ raise ConvertError"""
    up = request.files.get("file")
    if not up or not up.filename:
        raise ConvertError("กรุณาเลือกไฟล์")
    filename = clean_filename(up.filename)
    ftype = file_type_of(filename)
    data = up.stream.read(KNOWLEDGE_MAX_BYTES + 1)
    if len(data) > KNOWLEDGE_MAX_BYTES:
        raise ConvertError("ไฟล์ใหญ่เกิน 10 MB")
    if not data:
        raise ConvertError("ไฟล์ว่างเปล่า")
    return filename, ftype, data


def _convert_into(f, data):
    """แปลงไฟล์แล้วเก็บผลลง record (สำเร็จ → done, ไม่สำเร็จ → failed พร้อมเหตุผล)"""
    try:
        md, pages = convert_to_markdown(data, f.file_type)
        f.markdown, f.md_chars, f.page_count = md, len(md), pages
        f.status, f.error, f.md_edited = "done", None, False
    except ConvertError as e:
        f.markdown, f.md_chars = "", 0
        f.status, f.error, f.md_edited = "failed", str(e), False
    except Exception as e:  # ตัวแปลงพังแบบไม่คาดคิด ไม่ให้ทั้ง request ล่ม
        current_app.logger.exception("knowledge file convert failed")
        f.markdown, f.md_chars = "", 0
        f.status, f.error, f.md_edited = "failed", f"แปลงไฟล์ไม่สำเร็จ ({type(e).__name__})", False
    f.converted_at = utc_now()


def _truthy(v, default=True):
    if v is None:
        return default
    return str(v).strip().lower() in ("1", "true", "yes", "on")


@knowledge_files_bp.route("/api/admin/knowledge-files", methods=["GET"])
@admin_required
def api_kf_list():
    q = request.args.get("q", "").strip()
    ftype = request.args.get("type", "").strip().lower()
    status = request.args.get("status", "").strip().lower()
    query = KnowledgeFile.query
    if q:
        like = f"%{q}%"
        query = query.filter(or_(KnowledgeFile.title.ilike(like), KnowledgeFile.filename.ilike(like),
                                 KnowledgeFile.category.ilike(like), KnowledgeFile.markdown.ilike(like)))
    if ftype in KNOWLEDGE_TYPES:
        query = query.filter(KnowledgeFile.file_type == ftype)
    if status == "active":
        query = query.filter(KnowledgeFile.status == "done", KnowledgeFile.is_active.is_(True))
    elif status == "inactive":
        query = query.filter(KnowledgeFile.status == "done", KnowledgeFile.is_active.is_(False))
    elif status in ("done", "failed"):
        query = query.filter(KnowledgeFile.status == status)
    items = query.order_by(KnowledgeFile.updated_at.desc(), KnowledgeFile.id.desc()).limit(500).all()

    rows = db.session.query(KnowledgeFile.status, KnowledgeFile.is_active, KnowledgeFile.md_chars,
                            KnowledgeFile.category).all()
    cats = sorted({r.category for r in rows if r.category} | {KNOWLEDGE_DEFAULT_CATEGORY})
    return jsonify({
        "items": [_to_dict(f) for f in items],
        "stats": {
            "total": len(rows),
            "active": sum(1 for r in rows if r.status == "done" and r.is_active),
            "failed": sum(1 for r in rows if r.status == "failed"),
            "md_chars": sum((r.md_chars or 0) for r in rows if r.status == "done" and r.is_active),
        },
        "categories": cats,
        "max_bytes": KNOWLEDGE_MAX_BYTES,
        "types": list(KNOWLEDGE_TYPES),
    })


@knowledge_files_bp.route("/api/admin/knowledge-files", methods=["POST"])
@admin_required
def api_kf_upload():
    try:
        filename, ftype, data = _read_upload()
    except ConvertError as e:
        return jsonify({"error": str(e)}), 400
    f = KnowledgeFile(
        title=clean_title(request.form.get("title"), filename), filename=filename, file_type=ftype,
        file_size=len(data), file_data=data, category=clean_category(request.form.get("category")),
        is_active=_truthy(request.form.get("is_active")),
    )
    _convert_into(f, data)
    db.session.add(f)
    db.session.commit()
    _reload_context()
    return jsonify(_to_dict(f)), 201


@knowledge_files_bp.route("/api/admin/knowledge-files/<int:file_id>", methods=["GET"])
@admin_required
def api_kf_get(file_id):
    f = _get_file(file_id, KnowledgeFile.markdown)
    return jsonify(_to_dict(f, with_markdown=True))


@knowledge_files_bp.route("/api/admin/knowledge-files/<int:file_id>", methods=["PUT"])
@admin_required
def api_kf_update(file_id):
    """แก้บางช่องได้ (ส่งมาเฉพาะช่องที่จะแก้) เช่น เปิด/ปิดสวิตช์อย่างเดียว"""
    f = _get_file(file_id)
    data = request.get_json(silent=True) or {}
    if "title" in data:
        f.title = clean_title(data.get("title"), f.filename)
    if "category" in data:
        f.category = clean_category(data.get("category"))
    if "is_active" in data:
        f.is_active = bool(data.get("is_active"))
    if "markdown" in data:
        md = str(data.get("markdown") or "").replace("\r\n", "\n").strip()
        if len(md) > 1_000_000:
            return jsonify({"error": "เนื้อหายาวเกิน 1,000,000 ตัวอักษร"}), 400
        if md != (f.markdown or "").strip():
            f.markdown, f.md_chars, f.md_edited = md, len(md), True
            # ไฟล์ที่แปลงไม่สำเร็จ (เช่น ภาพสแกน) แอดมินพิมพ์เนื้อหาเองแล้วใช้งานได้
            if md:
                f.status, f.error = "done", None
            else:
                f.status, f.error = "failed", "ไม่มีเนื้อหา Markdown"
    f.updated_at = utc_now()
    db.session.commit()
    _reload_context()
    return jsonify(_to_dict(f, with_markdown="markdown" in data))


@knowledge_files_bp.route("/api/admin/knowledge-files/<int:file_id>/reconvert", methods=["POST"])
@admin_required
def api_kf_reconvert(file_id):
    f = _get_file(file_id, KnowledgeFile.file_data)
    if not f.file_data:
        return jsonify({"error": "ไม่มีไฟล์ต้นฉบับเก็บไว้ กรุณาใช้ \"แทนที่ไฟล์\""}), 400
    _convert_into(f, f.file_data)
    f.updated_at = utc_now()
    db.session.commit()
    _reload_context()
    return jsonify(_to_dict(f))


@knowledge_files_bp.route("/api/admin/knowledge-files/<int:file_id>/replace", methods=["POST"])
@admin_required
def api_kf_replace(file_id):
    f = _get_file(file_id)
    try:
        filename, ftype, data = _read_upload()
    except ConvertError as e:
        return jsonify({"error": str(e)}), 400
    if f.title == default_title(f.filename):      # ชื่อที่ระบบตั้งให้ → เปลี่ยนตามไฟล์ใหม่ ถ้าแอดมินตั้งเองไว้ → คงเดิม
        f.title = default_title(filename)
    f.filename, f.file_type, f.file_size, f.file_data = filename, ftype, len(data), data
    f.page_count = None
    _convert_into(f, data)
    f.updated_at = utc_now()
    db.session.commit()
    _reload_context()
    return jsonify(_to_dict(f))


@knowledge_files_bp.route("/api/admin/knowledge-files/<int:file_id>/download", methods=["GET"])
@admin_required
def api_kf_download(file_id):
    if request.args.get("format") == "original":
        f = _get_file(file_id, KnowledgeFile.file_data)
        if not f.file_data:
            return jsonify({"error": "ไม่มีไฟล์ต้นฉบับ"}), 404
        return send_file(io.BytesIO(f.file_data), mimetype=_MIMES.get(f.file_type, "application/octet-stream"),
                         as_attachment=True, download_name=f.filename)
    f = _get_file(file_id, KnowledgeFile.markdown)
    stem = f.filename.rsplit(".", 1)[0] if "." in f.filename else f.filename
    return send_file(io.BytesIO((f.markdown or "").encode("utf-8")), mimetype="text/markdown; charset=utf-8",
                     as_attachment=True, download_name=stem + ".md")


@knowledge_files_bp.route("/api/admin/knowledge-files/<int:file_id>", methods=["DELETE"])
@admin_required
def api_kf_delete(file_id):
    f = _get_file(file_id)
    db.session.delete(f)
    db.session.commit()
    _reload_context()
    return jsonify({"ok": True})
