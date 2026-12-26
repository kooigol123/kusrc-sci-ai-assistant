"""API จัดการ FAQ สำหรับแอดมิน"""
from flask import Blueprint, current_app, jsonify, request

from backend.models import FAQ, db
from backend.services.auth_guard import admin_required
from backend.services.faq import FAQ_DEFAULT_CATEGORIES, FAQ_FALLBACK_CATEGORY, _clean_faq_category
from backend.utils import utc_now

faq_bp = Blueprint("faq", __name__)


@faq_bp.route("/api/admin/faq", methods=["GET"])
@admin_required
def api_faq_list():
    page     = request.args.get("page", 1, type=int)
    per_page = 20
    search   = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    query    = FAQ.query
    if search:
        query = query.filter(FAQ.question.ilike(f"%{search}%") | FAQ.answer.ilike(f"%{search}%"))
    if category:
        query = query.filter(FAQ.category == category)
    paginated = query.order_by(FAQ.id.desc()).paginate(page=page, per_page=per_page, error_out=False)
    return jsonify({
        "items": [_faq_to_dict(f) for f in paginated.items],
        "total": paginated.total,
        "pages": paginated.pages,
        "current": page,
        "categories": _faq_category_summary(),
    })


def _faq_to_dict(f):
    return {"id": f.id, "question": f.question, "answer": f.answer,
            "category": f.category or FAQ_FALLBACK_CATEGORY}


def _faq_category_summary():
    """หมวดเริ่มต้น + หมวดที่ admin เพิ่มเอง พร้อมจำนวน FAQ ในแต่ละหมวด (หมวดเริ่มต้นแสดงแม้ยังไม่มี FAQ)"""
    counts = dict(db.session.query(FAQ.category, db.func.count(FAQ.id)).group_by(FAQ.category).all())
    if None in counts:
        counts[FAQ_FALLBACK_CATEGORY] = counts.get(FAQ_FALLBACK_CATEGORY, 0) + counts.pop(None)
    names = list(FAQ_DEFAULT_CATEGORIES) + sorted(c for c in counts if c and c not in FAQ_DEFAULT_CATEGORIES)
    return [{"name": n, "count": counts.get(n, 0), "custom": n not in FAQ_DEFAULT_CATEGORIES} for n in names]


@faq_bp.route("/api/admin/faq", methods=["POST"])
@admin_required
def api_faq_create():
    data = request.get_json(silent=True) or {}
    q = (data.get("question") or "").strip()
    a = (data.get("answer") or "").strip()
    if not q or not a:
        return jsonify({"error": "กรุณาใส่คำถามและคำตอบ"}), 400
    faq = FAQ(question=q, answer=a, category=_clean_faq_category(data.get("category"), q))
    db.session.add(faq)
    db.session.commit()
    current_app.extensions["load_faq_from_db"]()
    return jsonify(_faq_to_dict(faq)), 201


@faq_bp.route("/api/admin/faq/<int:faq_id>", methods=["PUT"])
@admin_required
def api_faq_update(faq_id):
    faq = db.get_or_404(FAQ, faq_id)
    data = request.get_json(silent=True) or {}
    q = (data.get("question") or "").strip()
    a = (data.get("answer") or "").strip()
    if not q or not a:
        return jsonify({"error": "กรุณาใส่คำถามและคำตอบ"}), 400
    faq.question = q
    faq.answer   = a
    if "category" in data:
        faq.category = _clean_faq_category(data.get("category"), q)
    faq.updated_at = utc_now()
    db.session.commit()
    current_app.extensions["load_faq_from_db"]()
    return jsonify(_faq_to_dict(faq))


@faq_bp.route("/api/admin/faq/<int:faq_id>", methods=["DELETE"])
@admin_required
def api_faq_delete(faq_id):
    faq = db.get_or_404(FAQ, faq_id)
    db.session.delete(faq)
    db.session.commit()
    current_app.extensions["load_faq_from_db"]()
    return jsonify({"ok": True})
