"""แปลงไฟล์ข้อมูล (PDF/DOCX/TXT/MD) เป็น Markdown และหั่นเป็นชิ้นให้แชทบอทค้นหา (RAG)"""
import io
import os
import re

KNOWLEDGE_MAX_BYTES = 10 * 1024 * 1024        # ไม่เกิน 10 MB ต่อไฟล์
KNOWLEDGE_MAX_MD_CHARS = 1_000_000            # กัน TXT ใหญ่มากจนกินหน่วยความจำของ CHAT_CONTEXT
KNOWLEDGE_TYPES = ("pdf", "docx", "txt", "md")
KNOWLEDGE_DEFAULT_CATEGORY = "ทั่วไป"
KNOWLEDGE_SOURCE_PREFIX = "ไฟล์ข้อมูล AI: "
KNOWLEDGE_CHUNK_CHARS = 5000                  # ต่ำกว่า max_doc_short (6000) ของ _perform_retrieval
_MIN_TEXT_CHARS = 20


class ConvertError(Exception):
    """แปลงไฟล์ไม่สำเร็จ ข้อความใน exception แสดงให้แอดมินเห็นได้เลย"""


# ── ชื่อไฟล์ / ประเภท ─────────────────────────────

def clean_filename(name: str) -> str:
    name = os.path.basename((name or "").replace("\\", "/"))
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip() or "file"
    if len(name) > 255:
        stem, ext = os.path.splitext(name)
        name = stem[:255 - len(ext)] + ext
    return name


def file_type_of(filename: str) -> str:
    """คืนประเภทไฟล์จากนามสกุล หรือ raise ConvertError ถ้าไม่รองรับ"""
    ext = os.path.splitext(filename or "")[1].lower().lstrip(".")
    if ext == "doc":
        raise ConvertError("ไม่รองรับไฟล์ .doc แบบเก่า กรุณาเปิดใน Word แล้วบันทึกเป็น .docx ก่อน")
    if ext not in KNOWLEDGE_TYPES:
        raise ConvertError("รองรับเฉพาะไฟล์ PDF, DOCX, TXT และ MD")
    return ext


def default_title(filename: str) -> str:
    stem = os.path.splitext(filename or "")[0]
    return re.sub(r"\s+", " ", stem.replace("_", " ")).strip()[:255] or "ไฟล์ไม่มีชื่อ"


def clean_category(value) -> str:
    cat = re.sub(r"\s+", " ", str(value or "")).strip()[:100]
    return cat or KNOWLEDGE_DEFAULT_CATEGORY


def clean_title(value, filename="") -> str:
    title = re.sub(r"\s+", " ", str(value or "")).strip()[:255]
    return title or default_title(filename)


# ── ทำความสะอาดข้อความ ────────────────────────────

# ฟอนต์ไทยใน PDF หลายตัววางสระ/วรรณยุกต์ตำแหน่งพิเศษไว้ในช่อง Private Use Area (U+F700-F71A)
# ตอนดึงข้อความจึงได้อักขระแปลก ๆ แทนสระบน/ล่างและวรรณยุกต์ แปลงกลับเป็นอักขระไทยปกติ
_THAI_PUA = {
    0xF700: "\u0e10", 0xF701: "\u0e34", 0xF702: "\u0e35", 0xF703: "\u0e36", 0xF704: "\u0e37",
    0xF705: "\u0e48", 0xF706: "\u0e49", 0xF707: "\u0e4a", 0xF708: "\u0e4b", 0xF709: "\u0e4c",
    0xF70A: "\u0e48", 0xF70B: "\u0e49", 0xF70C: "\u0e4a", 0xF70D: "\u0e4b", 0xF70E: "\u0e4c",
    0xF70F: "\u0e0d", 0xF710: "\u0e31", 0xF711: "\u0e4d", 0xF712: "\u0e47", 0xF713: "\u0e48",
    0xF714: "\u0e49", 0xF715: "\u0e4a", 0xF716: "\u0e4b", 0xF717: "\u0e4c", 0xF718: "\u0e38",
    0xF719: "\u0e39", 0xF71A: "\u0e3a",
}
_THAI_COMBINING = "\u0e31\u0e34-\u0e3a\u0e47-\u0e4e"


def fix_thai_text(text: str) -> str:
    """แก้ข้อความไทยที่ดึงจาก PDF แล้วเพี้ยนบ่อย: สระในช่อง PUA, สระอำแยกเป็น ํ+า, วรรณยุกต์มาก่อนสระบน, ช่องว่างแทรกหน้าสระ"""
    if not text:
        return ""
    t = text.translate(_THAI_PUA)
    t = re.sub(r"\u0e4d([\u0e48-\u0e4b])\u0e32", "\\1\u0e33", t)   # ํ ่ า → ่ำ
    t = re.sub(r"([\u0e48-\u0e4b])\u0e4d\u0e32", "\\1\u0e33", t)   # ่ ํ า → ่ำ
    t = t.replace("\u0e4d\u0e32", "\u0e33")                        # ํ า → ำ
    t = re.sub(r"([\u0e48-\u0e4c])([\u0e31\u0e34-\u0e37\u0e47])", "\\2\\1", t)  # วรรณยุกต์ก่อนสระบน → สลับ
    t = re.sub(rf"[ \t]+([{_THAI_COMBINING}\u0e33])", "\\1", t)   # ช่องว่างหน้าสระบน/ล่าง/อำ ไม่มีทางถูก
    # PyPDF2 มักทำ ํ ของสระอำหายเหลือช่องว่าง เช่น "จ านวน", "น้ า" (คำไทยไม่ขึ้นต้นด้วย า จึงแปลงกลับได้)
    t = re.sub(r"([\u0e01-\u0e2e\u0e48-\u0e4b]) \u0e32", "\\1\u0e33", t)
    return t


def clean_text(text: str) -> str:
    t = (text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ").replace("\ufeff", "")
    t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", t)
    t = re.sub(r"[ \t]+", " ", t)
    t = "\n".join(line.strip() for line in t.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def _text_len(text: str) -> int:
    return len(re.sub(r"\s", "", text or ""))


# ── ตัวแปลงแต่ละประเภท ─────────────────────────────

def _pdf_to_markdown(data: bytes):
    if b"%PDF" not in data[:1024]:
        raise ConvertError("ไฟล์นี้ไม่ใช่ PDF จริง (อาจเปลี่ยนนามสกุลมา)")
    from PyPDF2 import PdfReader
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                ok = reader.decrypt("")
            except Exception:
                ok = 0
            if not ok:
                raise ConvertError("ไฟล์ PDF ถูกตั้งรหัสผ่าน กรุณาปลดรหัสผ่านก่อนอัปโหลด")
        pages = [clean_text(fix_thai_text(p.extract_text() or "")) for p in reader.pages]
    except ConvertError:
        raise
    except Exception as e:
        raise ConvertError(f"อ่านไฟล์ PDF ไม่สำเร็จ ไฟล์อาจเสียหาย ({type(e).__name__})")
    if _text_len("".join(pages)) < _MIN_TEXT_CHARS:
        raise ConvertError("ไม่พบข้อความในไฟล์ (อาจเป็นภาพสแกน) ให้อัปโหลด PDF ที่คัดลอกข้อความได้ หรือพิมพ์เนื้อหาเองในหน้าแก้ไข")
    if len(pages) == 1:
        md = pages[0]
    else:
        md = "\n\n".join(f"## หน้า {i}\n\n{p}" for i, p in enumerate(pages, 1) if p)
    return md, len(pages)


def _docx_table_md(table) -> str:
    rows = []
    for row in table.rows:
        cells, seen = [], set()
        for cell in row.cells:
            if id(cell._tc) in seen:          # เซลล์ที่ผสานกัน python-docx คืนตัวเดิมซ้ำ
                continue
            seen.add(id(cell._tc))
            cells.append(re.sub(r"\s+", " ", cell.text).strip().replace("|", "\\|"))
        if any(cells):
            rows.append(cells)
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    if width == 1:                            # ตาราง 1 คอลัมน์มักใช้ทำกรอบข้อความ ไม่ใช่ตารางจริง
        return "\n\n".join(r[0] for r in rows if r[0])
    rows = [r + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
    lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(lines)


def _docx_paragraph_md(p) -> str:
    text = clean_text(p.text)
    if not text:
        return ""
    style = (p.style.name if p.style is not None else "").lower()
    if style == "title":
        return "# " + text.replace("\n", " ")
    m = re.match(r"heading (\d)", style)
    if m:
        return "#" * min(int(m.group(1)), 6) + " " + text.replace("\n", " ")
    ppr = p._p.pPr
    if "list" in style or (ppr is not None and ppr.numPr is not None):
        # สไตล์ "List Number" → รายการเลข (Markdown เรียงเลขให้เองแม้ทุกบรรทัดเป็น 1.)
        return ("1. " if "number" in style else "- ") + text.replace("\n", " ")
    runs = [r for r in p.runs if r.text.strip()]
    if runs and len(text) <= 120 and all(r.bold for r in runs):
        return f"**{text}**"
    return text


def _docx_to_markdown(data: bytes):
    if not data.startswith(b"PK"):
        raise ConvertError("ไฟล์นี้ไม่ใช่ DOCX จริง (อาจเป็น .doc แบบเก่าที่เปลี่ยนนามสกุลมา)")
    try:
        from docx import Document
        from docx.oxml.ns import qn
        from docx.text.paragraph import Paragraph
        doc = Document(io.BytesIO(data))
        blocks = []
        for block in doc.iter_inner_content():
            blocks.append(_docx_paragraph_md(block) if isinstance(block, Paragraph) else _docx_table_md(block))
        md = "\n\n".join(b for b in blocks if b)
        if _text_len(md) < _MIN_TEXT_CHARS:
            # ข้อความอยู่ใน Text Box/รูปร่าง ซึ่ง iter_inner_content ไม่เห็น ดึงทุกย่อหน้าในเอกสารแทน
            paras = ("".join(t.text or "" for t in p.iter(qn("w:t"))) for p in doc.element.body.iter(qn("w:p")))
            md = "\n\n".join(clean_text(x) for x in paras if x.strip())
    except ConvertError:
        raise
    except Exception as e:
        raise ConvertError(f"อ่านไฟล์ DOCX ไม่สำเร็จ ไฟล์อาจเสียหาย ({type(e).__name__})")
    if _text_len(md) < _MIN_TEXT_CHARS:
        raise ConvertError("ไม่พบข้อความในไฟล์ DOCX (อาจมีแต่รูปภาพ)")
    return md, None


def _decode_text(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    if b"\x00" in data[:4096]:
        raise ConvertError("ไฟล์นี้ไม่ใช่ไฟล์ข้อความ (TXT) จริง")
    for enc in ("utf-8-sig", "cp874"):          # cp874 = ภาษาไทยของ Windows (ไฟล์จาก Notepad รุ่นเก่า)
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _text_to_markdown(data: bytes):
    md = clean_text(_decode_text(data))
    if _text_len(md) < _MIN_TEXT_CHARS:
        raise ConvertError("ไฟล์ไม่มีข้อความ หรือมีข้อความน้อยเกินไป")
    return md, None


def convert_to_markdown(data: bytes, file_type: str):
    """แปลงไฟล์เป็น Markdown คืน (markdown, จำนวนหน้า หรือ None) ถ้าไม่สำเร็จ raise ConvertError"""
    if not data:
        raise ConvertError("ไฟล์ว่างเปล่า")
    if file_type == "pdf":
        md, pages = _pdf_to_markdown(data)
    elif file_type == "docx":
        md, pages = _docx_to_markdown(data)
    elif file_type in ("txt", "md"):
        md, pages = _text_to_markdown(data)
    else:
        raise ConvertError("รองรับเฉพาะไฟล์ PDF, DOCX, TXT และ MD")
    if len(md) > KNOWLEDGE_MAX_MD_CHARS:
        raise ConvertError(f"เนื้อหายาวเกิน {KNOWLEDGE_MAX_MD_CHARS:,} ตัวอักษร กรุณาแบ่งเป็นหลายไฟล์")
    return md, pages


# ── หั่นเป็นชิ้นให้ RAG ─────────────────────────────

def knowledge_source_name(title: str) -> str:
    """ชื่อแหล่งข้อมูลใน CHAT_CONTEXT ตัดนามสกุลไฟล์ออก เพราะ _perform_retrieval
    มีกฎพิเศษกับชื่อที่มี .txt/.pdf (มองเป็นเล่มหลักสูตร และข้ามในคำถามทั่วไป)"""
    name = re.sub(r"\.(pdf|docx?|txt|md)\b", "", title or "", flags=re.IGNORECASE).strip()
    return KNOWLEDGE_SOURCE_PREFIX + (name or "ไฟล์ไม่มีชื่อ")


def _split_long(text: str, limit: int):
    """หั่นข้อความยาวตามย่อหน้า → บรรทัด → ตัดตรง ๆ เป็นทางสุดท้าย"""
    pieces, cur = [], ""
    for unit in re.split(r"(\n\n)", text):
        if len(cur) + len(unit) <= limit:
            cur += unit
            continue
        if cur.strip():
            pieces.append(cur.strip())
        cur = ""
        if len(unit) <= limit:
            cur = unit
            continue
        for line in unit.split("\n"):
            while len(line) > limit:
                pieces.append(line[:limit])
                line = line[limit:]
            if len(cur) + len(line) + 1 > limit and cur.strip():
                pieces.append(cur.strip())
                cur = ""
            cur += line + "\n"
    if cur.strip():
        pieces.append(cur.strip())
    return pieces


def chunk_markdown(markdown: str, title: str, limit: int = KNOWLEDGE_CHUNK_CHARS):
    """หั่น Markdown ตามหัวข้อ (#) รวมหัวข้อสั้น ๆ ไว้ชิ้นเดียวกัน ทุกชิ้นขึ้นต้นด้วยชื่อไฟล์และหัวข้อ
    ให้ทั้งตัวค้นหาและ AI รู้ว่าข้อความมาจากไฟล์ไหน ส่วนไหน"""
    sections, path, cur = [], [], []

    def flush():
        body = "\n".join(cur).strip()
        if body:
            sections.append((" > ".join(h for _, h in path), body))

    for line in (markdown or "").split("\n"):
        m = re.match(r"^(#{1,6})\s+(.+)", line)
        if m:
            flush()
            cur = []
            level = len(m.group(1))
            path = [p for p in path if p[0] < level] + [(level, m.group(2).strip())]
        cur.append(line)
    flush()

    def header(heading):
        return f"[ไฟล์ข้อมูล: {title}]" + (f" หัวข้อ: {heading}" if heading else "") + "\n"

    chunks, pack, pack_heading = [], "", None
    budget = limit - 200
    for heading, body in sections:
        if len(body) > budget:
            if pack:
                chunks.append(header(pack_heading) + pack)
                pack, pack_heading = "", None
            for i, piece in enumerate(_split_long(body, budget)):
                chunks.append(header(heading + (" (ต่อ)" if i else "")) + piece)
            continue
        if pack and len(pack) + len(body) + 2 > budget:
            chunks.append(header(pack_heading) + pack)
            pack, pack_heading = "", None
        if not pack:
            pack_heading = heading
        pack = (pack + "\n\n" + body) if pack else body
    if pack:
        chunks.append(header(pack_heading) + pack)
    return chunks
