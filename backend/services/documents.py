"""รายการ PDF แบบฟอร์มและเล่มหลักสูตรใน static/docs"""
import os
import re

from backend.config import BASE_DIR

PDF_DIR = os.path.join(BASE_DIR, "static", "docs", "forms")
CURRICULUM_PDF_DIR = os.path.join(BASE_DIR, "static", "docs", "curriculum", "pdf")

_CURRICULUM_PDF_TITLES = {
    "AppliedChemistry_65.pdf": "เล่มหลักสูตร วิทยาศาสตร์และเทคโนโลยีเคมีประยุกต์ (2565)",
    "ComputerScience_65.pdf": "เล่มหลักสูตร วิทยาการคอมพิวเตอร์ (2565)",
    "DataAnalytics_Actuarial_65.pdf": "เล่มหลักสูตร วิทยาการวิเคราะห์ข้อมูลและคณิตศาสตร์ประกันภัย (2565)",
    "DigitalTechnology_66.pdf": "เล่มหลักสูตร วิทยาการและเทคโนโลยีดิจิทัล (2566)",
    "EnvironmentalScience_65.pdf": "เล่มหลักสูตร วิทยาศาสตร์และเทคโนโลยีสิ่งแวดล้อม (2565)",
    "GeneralEducation_67.pdf": "เล่มหลักสูตร หมวดวิชาศึกษาทั่วไป มก. (2567)",
    "Physics_66.pdf": "เล่มหลักสูตร ฟิสิกส์ (2566)",
}


def _list_downloadable_pdfs():
    """คืนค่ารายการ (dir_path, filename, title, category) โดยเรียงแบบฟอร์มก่อนเพื่อคง doc_id เดิม"""
    items = []
    if os.path.exists(PDF_DIR):
        for fn in sorted(os.listdir(PDF_DIR)):
            if fn.endswith(".pdf"):
                clean_title = re.sub(r'\.pdf$', '', fn, flags=re.I)
                clean_title = re.sub(r'[-_]?(?:revised|revision)', '', clean_title, flags=re.I).strip()
                items.append((PDF_DIR, fn, clean_title, get_pdf_category(fn)))
    if os.path.exists(CURRICULUM_PDF_DIR):
        for fn in sorted(os.listdir(CURRICULUM_PDF_DIR)):
            if fn.endswith(".pdf"):
                fallback_title = re.sub(r'\.pdf$', '', fn, flags=re.I).replace("_", " ").strip()
                items.append((CURRICULUM_PDF_DIR, fn, _CURRICULUM_PDF_TITLES.get(fn, fallback_title), "เล่มหลักสูตร"))
    return items


def get_pdf_category(fn):
    cats = {
        "ทั่วไป":     ["คำร้องทั่วไป","ขอลาพักการศึกษา","ขอรักษาสถานภาพ","ขอคืนสภาพนิสิต","ใบลา","คำสั่งแต่งตั้ง"],
        "ลงทะเบียน":  ["ขอลงทะเบียน","ขอกลับเข้าศึกษา","KU","ลงทะเบียน","Admission"],
        "การเงิน":    ["ขอผ่อนผัน","ขอลาออก","ขอคืน","Refund","Insurance","tuition"],
        "สอบ":        ["ขอสอบชดใช้","แนวปฏิบัติ","make-up","exam"],
        "เอกสาร":     ["รับรอง","Certificate","รายวิชา"],
        "แบบฟอร์ม":   ["format","Form"],
    }
    for cat, kws in cats.items():
        for kw in kws:
            if kw.lower() in fn.lower():
                return cat
    return "เอกสารอื่นๆ"


ALL_PDFS     = sorted([f for f in os.listdir(PDF_DIR) if f.endswith(".pdf")]) if os.path.exists(PDF_DIR) else []
PDF_LIST_STR = "\n".join(f"- {f}" for f in ALL_PDFS)
