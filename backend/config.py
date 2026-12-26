"""ค่าจาก environment และ path หลักของโปรเจกต์"""
import os

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Admin credentials (ตั้งผ่าน env เท่านั้น ไม่มี default เพื่อกันรหัสหลุดใน repo สาธารณะ)
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")

# Gemini API Keys
GEMINI_API_KEY  = os.getenv("GEMINI_API_KEY")
GEMINI_API_KEY2 = os.getenv("GEMINI_API_KEY2")
GEMINI_API_KEY3 = os.getenv("GEMINI_API_KEY3")

# LINE Login
LINE_CLIENT_ID     = os.getenv("LINE_CLIENT_ID") or os.getenv("LINE_CHANNEL_ID")
LINE_CLIENT_SECRET = os.getenv("LINE_CLIENT_SECRET") or os.getenv("LINE_CHANNEL_SECRET")
LINE_REDIRECT_URI  = os.getenv("LINE_REDIRECT_URI")
