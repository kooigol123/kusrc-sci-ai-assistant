"""วิชาที่เปิดสอนในภาคเรียนปัจจุบัน จากระบบสำนักทะเบียน มก.ศรีราชา (regis.src.ku.ac.th)

หน้า res/cs_sectx.php เปิดได้โดยไม่ต้องล็อกอิน ตารางในหน้านั้นโหลดจาก api/get_coursesx.php
(JSON ทีละ 50 แถว) ภาคเรียน/ปีปัจจุบันอ่านจากค่า smm/yrr ที่หน้าเว็บตั้งไว้
ระบบจึงเปลี่ยนเทอมตามสำนักทะเบียนเองโดยไม่ต้องแก้โค้ด
"""
import json
import re
import threading
from datetime import datetime, timezone, timedelta

import requests

REGIS_PAGE_URL = "https://regis.src.ku.ac.th/res/cs_sectx.php"
REGIS_API_URL = "https://regis.src.ku.ac.th/api/get_coursesx.php"
_HEADERS = {"User-Agent": "Mozilla/5.0 (KUSRC-Sci-Assistant)"}
_PAGE_SIZE = 50
_MAX_PAGES = 200

_SEM_NAMES = {"0": "ภาคฤดูร้อน", "1": "ภาคต้น", "2": "ภาคปลาย"}
_DAY_NAMES = {"M": "จันทร์", "Tu": "อังคาร", "W": "พุธ", "Th": "พฤหัสบดี",
              "F": "ศุกร์", "Sa": "เสาร์", "Su": "อาทิตย์"}

# คีย์สาขาเดียวกับ _MAJOR_MAP ใน app.py → เลข 5 หลักแรกของรหัสวิชาเฉพาะของสาขา
MAJOR_PREFIXES = {
    "cs": ("01418",),
    "chem": ("03652",),
    "data": ("03651", "02731"),
    "dst": ("03659", "02739"),
    "env": ("01651", "03657"),
    "physics": ("01420",),
    "sports": ("03654",),
}

_lock = threading.Lock()
_state = {"sm": None, "yr": None, "rows": [], "fetched_at": None}


def _get_json(params, timeout=20):
    r = requests.get(REGIS_API_URL, params=params, headers=_HEADERS, timeout=timeout)
    r.raise_for_status()
    text = r.content.decode("utf-8-sig").strip()
    if not text:
        return []
    data = json.loads(text)
    return data if isinstance(data, list) else []


def detect_current_term(timeout=20):
    """คืน (sm, yr) ที่หน้าวิชาที่เปิดสอนตั้งเป็นค่าเริ่มต้น เช่น ("2", "69")"""
    r = requests.get(REGIS_PAGE_URL, headers=_HEADERS, timeout=timeout)
    r.raise_for_status()
    html = r.text
    sm = re.search(r'name="smm"[^>]*value="(\d)"', html)
    yr = re.search(r'name="yrr"[^>]*value="(\d{2})"', html)
    if not sm or not yr:
        raise ValueError("ไม่พบภาคเรียน/ปีการศึกษาในหน้า cs_sectx.php")
    return sm.group(1), yr.group(1)


def fetch_sections(sm, yr, search="", timeout=20):
    """ดึงทุกหมู่เรียนของภาค sm ปี yr (กรองด้วย search ได้ เช่น รหัสวิชา)"""
    rows = []
    for page in range(1, _MAX_PAGES + 1):
        batch = _get_json({"sm": sm, "yr": yr, "Search": search, "Page": page,
                           "cl": "Bachelor", "mj": "", "room": ""}, timeout=timeout)
        rows.extend(x for x in batch if isinstance(x, dict) and x.get("CS_CODE"))
        if len(batch) < _PAGE_SIZE:
            break
    return rows


def refresh():
    """ดึงวิชาที่เปิดสอนของเทอมปัจจุบันใหม่ทั้งหมด ถ้าดึงไม่ได้จะเก็บข้อมูลเดิมไว้"""
    try:
        sm, yr = detect_current_term()
        rows = fetch_sections(sm, yr)
    except Exception as e:
        print(f"[OpenCourses] Refresh failed: {e}")
        return False
    if not rows:
        print(f"[OpenCourses] No sections for {sm}/{yr}, keeping previous data")
        return False
    with _lock:
        _state.update(sm=sm, yr=yr, rows=rows, fetched_at=datetime.now(timezone.utc))
    print(f"[OpenCourses] Loaded {len(rows)} sections ({len({r['CS_CODE'] for r in rows})} courses) "
          f"for {_SEM_NAMES.get(sm, sm)} 25{yr}")
    return True


def refresh_in_background():
    threading.Thread(target=refresh, daemon=True).start()


def _snapshot():
    with _lock:
        return dict(_state)


def _fmt_time(slot):
    """'Tu-8-12' → 'อังคาร 08:00-12:00', 'M-16.3-19.3' → 'จันทร์ 16:30-19:30'"""
    m = re.fullmatch(r"([A-Za-z]+)-(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)", (slot or "").strip())
    if not m:
        return "" if (slot or "-").strip() == "-" else slot.strip()

    def hhmm(v):
        h, _, frac = v.partition(".")
        return f"{int(h):02d}:{(frac or '0').ljust(2, '0')[:2]}"
    return f"{_DAY_NAMES.get(m.group(1), m.group(1))} {hhmm(m.group(2))}-{hhmm(m.group(3))}"


def _fmt_section(r, show_used):
    parts = []
    if r.get("SEC_LEC1"):
        parts.append(f"หมู่บรรยาย {r['SEC_LEC1']} {_fmt_time(r.get('LEC_DAY'))} ห้อง {r.get('LEC_ROOM') or '-'}".strip())
    if r.get("SEC_LAB1"):
        parts.append(f"หมู่ปฏิบัติ {r['SEC_LAB1']} {_fmt_time(r.get('LAB_DAY'))} ห้อง {r.get('LAB_ROOM') or '-'}".strip())
    seats = f"รับ {r.get('Q_QUOTA')} คน"
    if show_used:
        seats = f"ลงแล้ว {r.get('Q_USED') or 0}/{r.get('Q_QUOTA')} คน"
    teacher = (r.get("TEACHER") or "").replace(",", ", ").strip() or "-"
    return f"  • {' | '.join(parts) or 'ไม่ระบุหมู่'} | ผู้สอน: {teacher} | {seats}"


def _group(rows):
    by_code = {}
    for r in rows:
        by_code.setdefault(r["CS_CODE"], []).append(r)
    return dict(sorted(by_code.items()))


_CODE_RE = re.compile(r"(?<!\d)(0\d{7})(?!\d)")
_OPEN_Q_KWS = (
    "เปิดสอน", "เปิดไหม", "เปิดมั้ย", "เปิดมั๊ย", "เปิดป่าว", "เปิดเปล่า", "เปิดรึเปล่า", "เปิดหรือไม่",
    "เปิดหรือเปล่า", "เปิดบ้าง", "เปิดกี่หมู่", "วิชาที่เปิด", "เปิดวิชา", "เปิดอะไร", "มีเปิด", "เปิดให้ลง",
    "หมู่เรียน", "กี่หมู่", "เซค", "sec", "ตารางสอน", "เรียนวันไหน", "เรียนกี่โมง", "เรียนห้องไหน",
    "ใครสอน", "อาจารย์คนไหนสอน", "ผู้สอน", "ที่นั่ง", "รับกี่คน", "ลงกี่คน", "คนลง", "เต็มยัง", "เต็มหรือยัง",
)


def is_open_course_question(user_message):
    compact = user_message.lower().replace(" ", "")
    return any(k in compact for k in _OPEN_Q_KWS)


def build_open_courses_note(user_message, detected_majors=(), live_lookup=True):
    """หมายเหตุระบบสำหรับ prompt เมื่อถามเรื่องวิชาที่เปิดสอน/หมู่เรียน/ผู้สอนของเทอมนี้
    - มีรหัสวิชา 8 หลักในคำถาม → ดึงหมู่เรียนของรหัสนั้นสดจากสำนักทะเบียน (ล้มเหลวใช้ข้อมูลที่เก็บไว้)
    - ไม่มีรหัส แต่ถามว่าเปิดอะไร และรู้สาขา → รายวิชาเฉพาะของสาขาที่เปิดเทอมนี้
    ไม่เกี่ยวข้องหรือไม่มีข้อมูล คืน "" """
    codes = list(dict.fromkeys(_CODE_RE.findall(user_message)))[:3]
    if not codes and not is_open_course_question(user_message):
        return ""
    snap = _snapshot()
    sm, yr, rows, fetched_at = snap["sm"], snap["yr"], snap["rows"], snap["fetched_at"]
    if not sm:
        return ""

    if codes:
        selected = []
        for code in codes:
            found = None
            if live_lookup:
                try:
                    found = [r for r in fetch_sections(sm, yr, search=code, timeout=6) if r["CS_CODE"] == code]
                except Exception as e:
                    print(f"[OpenCourses] Live lookup {code} failed: {e}")
            if found is None:
                found = [r for r in rows if r["CS_CODE"] == code]
            selected.extend(found)
        missing = [c for c in codes if not any(r["CS_CODE"] == c for r in selected)]
        detail = True
    else:
        prefixes = tuple(p for m in detected_majors for p in MAJOR_PREFIXES.get(m, ()))
        if not prefixes:
            return ""
        selected = [r for r in rows if r["CS_CODE"].startswith(prefixes)]
        missing = []
        detail = len(_group(selected)) <= 15

    term = f"{_SEM_NAMES.get(sm, 'ภาค ' + sm)} ปีการศึกษา 25{yr}"
    when = (fetched_at + timedelta(hours=7)).strftime("%d/%m/%Y %H:%M") if fetched_at else "-"
    show_used = any((r.get("Q_USED") or 0) > 0 for r in (selected or rows))

    lines = [f"\n[ข้อมูลวิชาที่เปิดสอน {term} จากระบบสำนักทะเบียน มก.ศรีราชา ({REGIS_PAGE_URL}) "
             f"ข้อมูลรายวิชาทั้งหมดดึงเมื่อ {when} น.]"]
    for code, secs in _group(selected).items():
        first = secs[0]
        lines.append(f"- {code} {first.get('COURSE_NAM', '')} {first.get('TT_CREDIT', '')} หน่วยกิต ({len(secs)} รายการหมู่)")
        if detail:
            lines.extend(_fmt_section(r, show_used) for r in secs)
    for code in missing:
        lines.append(f"- {code}: ไม่พบในรายการวิชาที่เปิดสอน{term}")
    if not selected and not missing:
        lines.append("- ไม่พบรายวิชาของสาขานี้ในรายการเปิดสอนเทอมนี้")

    lines.append(
        "[หมายเหตุระบบ] ใช้รายการนี้ตอบเรื่องวิชาที่เปิดสอน หมู่เรียน วันเวลา ห้อง และผู้สอนของเทอมนี้ "
        f"บอกผู้ใช้ว่าเป็นข้อมูล{term} จากระบบสำนักทะเบียน และแนบลิงก์ {REGIS_PAGE_URL} ใน links "
        "ถ้ารหัสใดไม่อยู่ในรายการ ให้บอกว่าไม่พบในรายการเปิดสอนเทอมนี้ (ไม่ได้แปลว่าไม่เคยเปิด) "
        "จำนวนที่นั่งอาจเปลี่ยนตลอดช่วงลงทะเบียน ให้แนะนำตรวจสอบล่าสุดใน MyKU เมนู \"วิชาที่เปิดให้ลงทะเบียน\""
        + ("" if show_used else " ตอนนี้ระบบยังไม่แสดงจำนวนคนที่ลงทะเบียนแล้ว ห้ามบอกจำนวนคนลง")
        + "\n"
    )
    return "\n".join(lines)
