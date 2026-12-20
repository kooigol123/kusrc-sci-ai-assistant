<div align="center">
<h1>
    <img src="assets/robot-chat-icon.svg" width="100" valign="middle" >
    <b>KUSRC-SCI-CHATBOT</b>
</h1>
    RAG-based AI chatbot for the Faculty of Science, Kasetsart University Sriracha Campus — automating student inquiries on curricula, registration, and official documents using Google Gemini.

 **Live Site:** [https://kusrc-sci-ai-assistant.onrender.com/](https://kusrc-sci-ai-assistant.onrender.com/)

<img alt="Static Badge" src="https://img.shields.io/badge/-Python-gray">
<img alt="Static Badge" src="https://img.shields.io/badge/-Flask-gray">
<img alt="Static Badge" src="https://img.shields.io/badge/-Chatbot-gray">
<img alt="Static Badge" src="https://img.shields.io/badge/-RAG-gray">
<img alt="Static Badge" src="https://img.shields.io/badge/-LLM-gray">
<img alt="Static Badge" src="https://img.shields.io/badge/-Gemini%20API-gray">
<img alt="Static Badge" src="https://img.shields.io/badge/-Kasetsart%20University%20Sriracha%20Campus-forestgreen">
<img src="assets/Chatbot-Q&A.gif" width="96%">
</div>


<!-- ## How It Work -->


## Features

- **AI Q&A Chatbot** — answers Thai student questions on curricula, registration, academic calendars, and official forms using Google Gemini (`gemini-3.1-flash-lite`) with multi-key failover
- **Multi-Source Retrieval** — pulls answers from FAQs, scraped faculty pages, curriculum PDFs, and live Registrar course/calendar data, with slang expansion and local rules to save API quota
- **Faithfulness Check** — checks generated numbers and facts against retrieved context before replying to reduce unsupported answers
- **Document Center** — searchable downloads for official forms and curriculum PDFs with in-browser preview and mobile-responsive layout
- **Quick-Access Links** — attaches relevant action buttons to MyKU, Registrar Office systems, TCAS admissions, and `/downloads`
- **LINE Login & Guest Mode** — supports LINE Login (OAuth 2.0) and a trial guest mode (up to 5 questions/day)
- **Admin Dashboard** — usage statistics, filterable chat logs with CSV export, per-log debug inspection, and FAQ management
- **Automated Data Sync** — daily scraper (`scraper.py`, 00:00 UTC+7) for faculty announcements and academic calendar updates with timeout protection

## Tech Stack

| Layer      | Technology                                              |
| ---------- | ------------------------------------------------------- |
| Backend    | Python, Flask, Flask-SQLAlchemy                        |
| AI         | Google Gemini API (gemini-3.1-flash-lite, multi-key)    |
| Auth       | LINE Login (OAuth 2.0) and trial guest mode                  |
| Database   | SQLite (dev with WAL mode) / PostgreSQL (production)    |
| Frontend   | HTML, CSS, JavaScript (Jinja2 templates, Responsive)   |
| Data       | BeautifulSoup, PyPDF2, openpyxl                         |
| Deployment | Render (gunicorn)                                       |

## Getting Started

```bash
# Clone the repository
git clone https://github.com/kooigol123/kusrc-sci-ai-assistant.git
cd kusrc-sci-ai-assistant

# Create a virtual environment and install dependencies
python -m venv venv
venv\Scripts\activate        # Windows (use source venv/bin/activate on macOS/Linux)
pip install -r requirements.txt

# Configure environment variables
# Create a .env file with:
#   SECRET_KEY=your_secret_key
#   GEMINI_API_KEY=your_primary_gemini_api_key
#   GEMINI_API_KEY2=your_secondary_gemini_api_key
#   GEMINI_API_KEY3=your_tertiary_gemini_api_key
#   GEMINI_MODEL=gemini-3.1-flash-lite
#   LINE_CLIENT_ID=your_line_channel_id
#   LINE_CLIENT_SECRET=your_line_channel_secret
#   LINE_REDIRECT_URI=http://localhost:3000/auth/line/callback
#   ADMIN_USERNAME=admin
#   ADMIN_PASSWORD=your_admin_password
#   DATABASE_URL=your_postgres_db_url   # Optional: PostgreSQL in production

# Run the app
python app.py
```

## Evaluation

```bash
python eval.py
```
Runs automated tests against the FAQ benchmark set, scoring answer accuracy and appropriateness.

## Screenshots

|  User — Chat |  Admin — Dashboard |
|:---:|:---:|
| <img width="450" alt="User chat interface" src="https://github.com/user-attachments/assets/7be5f293-d689-4b51-86ab-4444bfbdfc62" /> | <img width="450" alt="Admin dashboard" src="https://github.com/user-attachments/assets/1111ad49-4738-4f5d-bdfa-7b1abe5056f6" /> |

## Authors & Contributors

**Original Development Team (Computer Science, Faculty of Science, Kasetsart University Sriracha Campus):**  
Original Project ([Gunqeq/science-assistant](https://github.com/Gunqeq/science-assistant)) by:
- **Songwut Sudtalai** — [@Gunqeq](https://github.com/Gunqeq)
- **Pattarawut Sukbot**
- **Ukriss Joraeka**

**Enhanced & Maintained by:**
- **Anupat Sombatsri** — [@kooigol123](https://github.com/kooigol123) *(Faculty Student Assistant)* — RAG & prompt tuning, admin tools, mobile UI, and deployment