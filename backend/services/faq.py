"""หมวดหมู่ FAQ และการเดาหมวดจากคำถาม

FAQ 1 ข้อมีได้หลายหมวด (#40): เก็บเป็น JSON list ในคอลัมน์ faq.categories
ส่วน faq.category เก็บหมวดแรกไว้ เพื่อให้โค้ด/ข้อมูลเดิมที่อ่านคอลัมน์นี้ยังใช้ได้
"""
import json
import re

# หมวดหมู่ FAQ เริ่มต้นในหน้าจัดการ (admin พิมพ์หมวดใหม่เพิ่มเองได้)
FAQ_DEFAULT_CATEGORIES = [
    "นิสิตใหม่และการรายงานตัว",
    "หอพัก",
    "ลงทะเบียนและการเรียน",
    "ค่าเทอมและทุนการศึกษา",
    "เอกสารและคำร้อง",
    "ระบบออนไลน์และบัญชี",
    "ชีวิตในมหาวิทยาลัย",
    "ทั่วไป",
]
FAQ_FALLBACK_CATEGORY = "ทั่วไป"
FAQ_MAX_CATEGORIES = 5      # หมวดสูงสุดต่อ FAQ 1 ข้อ
_FAQ_MAX_GUESSED = 3        # จัดหมวดอัตโนมัติได้ไม่เกินกี่หมวด

# เดาหมวดจากคำในคำถาม ใช้กับ FAQ เดิมที่ยังไม่มีหมวด และ FAQ ที่บันทึกโดยไม่เลือกหมวด
# ได้ทุกหมวดที่มีคำตรง เรียงตามลำดับในรายการนี้ (หมวดแรกคือหมวดหลัก เช่น "ขอผ่อนผันค่าเทอม" ได้ค่าเทอมก่อนเอกสาร)
_FAQ_CATEGORY_RULES = [
    ("หอพัก", ("หอพัก", "หอใน", "กุญแจหอ")),
    ("ค่าเทอมและทุนการศึกษา", ("ค่าเทอม", "ทุนการศึกษา", "ทุน", "ค่าธรรมเนียม", "กยศ", "กู้ยืม")),
    ("เอกสารและคำร้อง", ("ผ่อนผัน", "ทหาร", "ทรานสคริปต์", "transcript", "หนังสือรับรอง", "ใบรับรอง", "คำร้อง", "ขาดสอบ", "ป่วย", "ลาป่วย")),
    ("นิสิตใหม่และการรายงานตัว", ("ขึ้นทะเบียน", "รายงานตัว", "ปฐมนิเทศ", "สบศ", "รูปถ่าย", "ไฟล์รูป", "สอบวัดระดับ", "นิสิตใหม่")),
    ("ระบบออนไลน์และบัญชี", ("myku", "pin", "รหัส 6 หลัก", "รหัสผ่าน", "แอป", "ล็อกอิน", "บัญชีผู้ใช้", "nontri")),
    # ไม่ใช้คำว่า "สอบ" เดี่ยวๆ เพราะไปตรงกับ "ตรวจสอบ"
    ("ลงทะเบียนและการเรียน", ("ลงทะเบียน", "ถอนรายวิชา", "ดรอป", "เกรด", "หลักสูตร", "รายวิชา", "วิชา", "ตารางสอบ", "สอบกลางภาค", "สอบปลายภาค", "สอบไล่", "จบการศึกษา",
                             "ติดโปร", "โปรต่ำ", "โปรสูง", "วิทยาทัณฑ์", "พ้นสภาพ", "เกรดเฉลี่ย", "gpa")),
    ("ชีวิตในมหาวิทยาลัย", ("ประกัน", "อุบัติเหตุ", "สกูตเตอร์", "อาคาร", "กิจกรรม", "ผู้ช่วยสอน", "ชมรม", "ที่จอดรถ")),
]


def guess_faq_categories(question):
    """ทุกหมวดที่มีคำในคำถามตรงกับกฎ (ไม่เกิน 3 หมวด) ไม่ตรงเลยได้ ["ทั่วไป"]"""
    q = (question or "").lower()
    cats = [cat for cat, kws in _FAQ_CATEGORY_RULES if any(k in q for k in kws)]
    return cats[:_FAQ_MAX_GUESSED] or [FAQ_FALLBACK_CATEGORY]


def guess_faq_category(question):
    return guess_faq_categories(question)[0]


def clean_faq_categories(values, question=""):
    """หมวดที่ admin ส่งมา (list หรือ string เดี่ยวแบบเดิม): ตัดช่องว่าง ไม่เกิน 100 ตัวอักษร ตัดตัวซ้ำ
    ไม่เกิน 5 หมวด ถ้าไม่เลือกเลยให้จัดหมวดอัตโนมัติจากคำถาม"""
    if isinstance(values, str):
        values = [values]
    if not isinstance(values, (list, tuple)):
        values = []
    out = []
    for v in values:
        cat = re.sub(r"\s+", " ", str(v or "")).strip()[:100]
        if cat and cat not in out:
            out.append(cat)
    return out[:FAQ_MAX_CATEGORIES] or guess_faq_categories(question)


def dump_faq_categories(cats):
    return json.dumps(list(cats), ensure_ascii=False)


def faq_categories_of(categories_json, category=None):
    """อ่านรายการหมวดของ FAQ จากคอลัมน์ categories (JSON) ถ้ายังไม่มีใช้ category เดิม"""
    try:
        cats = json.loads(categories_json) if categories_json else None
    except (TypeError, ValueError):
        cats = None
    if isinstance(cats, list):
        cats = [c for c in cats if isinstance(c, str) and c.strip()]
        if cats:
            return cats
    return [category] if category else [FAQ_FALLBACK_CATEGORY]
