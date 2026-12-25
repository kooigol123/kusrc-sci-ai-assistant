"""หน้าดาวน์โหลดเอกสารและ API ค้นหาเอกสาร"""
import os

from flask import Blueprint, jsonify, render_template, request, send_from_directory

from backend.services.auth_guard import login_required
from backend.services.documents import _list_downloadable_pdfs

documents_bp = Blueprint("documents", __name__)

_DOCUMENTS_CACHE = None


@documents_bp.route("/downloads")
@login_required
def downloads():
    docs = []
    for i, (doc_dir, fn, title, cat) in enumerate(_list_downloadable_pdfs(), 1):
        fp = os.path.join(doc_dir, fn)
        size_kb = round(os.path.getsize(fp) / 1024, 1) if os.path.exists(fp) else 0
        size_str = f"{size_kb} KB" if size_kb < 1024 else f"{round(size_kb / 1024, 2)} MB"
        docs.append({
            "id": i,
            "filename": fn,
            "title": title,
            "category": cat,
            "size_str": size_str,
        })
    cats = {}
    for d in docs:
        cats.setdefault(d["category"], []).append(d)
    return render_template("downloads.html", categories=cats, all_docs=docs, total_docs=len(docs))


@documents_bp.route("/download/<int:doc_id>")
@login_required
def download_file(doc_id):
    items = _list_downloadable_pdfs()
    if doc_id < 1 or doc_id > len(items):
        return "File not found", 404
    doc_dir, fn, _, _ = items[doc_id - 1]
    as_attachment = (request.args.get("view") != "1")
    return send_from_directory(doc_dir, fn, as_attachment=as_attachment)


@documents_bp.route("/api/documents/search", methods=["GET", "POST"])
@login_required
def api_documents_search():
    keyword = ""
    if request.is_json:
        keyword = (request.get_json(silent=True) or {}).get("keyword", "").strip().lower()
    else:
        keyword = request.args.get("q", "").strip().lower()

    docs = []
    for i, (doc_dir, fn, title, cat) in enumerate(_list_downloadable_pdfs(), 1):
        if not keyword or keyword in fn.lower() or keyword in cat.lower() or keyword in title.lower():
            fp = os.path.join(doc_dir, fn)
            size_kb = round(os.path.getsize(fp) / 1024, 1) if os.path.exists(fp) else 0
            size_str = f"{size_kb} KB" if size_kb < 1024 else f"{round(size_kb / 1024, 2)} MB"
            docs.append({
                "id": i,
                "filename": fn,
                "title": title,
                "category": cat,
                "size": size_str,
            })
    return jsonify(docs)


@documents_bp.route("/api/documents")
@login_required
def api_documents():
    global _DOCUMENTS_CACHE
    if _DOCUMENTS_CACHE is not None:
        return jsonify(_DOCUMENTS_CACHE)
    docs = [
        {"id": i, "name": fn, "title": title, "category": cat}
        for i, (_, fn, title, cat) in enumerate(_list_downloadable_pdfs(), 1)
    ]
    _DOCUMENTS_CACHE = docs
    return jsonify(docs)
