import os
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

BASE_DIR = Path(__file__).resolve().parent


def load_env(path=None):
    env_path = Path(path) if path else BASE_DIR / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_env()

DOMAINS = [
    {
        "id": "ai_engineer",
        "active": True,
        "keywords": ["AI engineer", "machine learning engineer", "LLM engineer"],
        "location": "Surat, India",
        "resume_path": "data/resumes/ai_engineer.example.txt",
        "daily_email_cap": 5,
    },
    {
        "id": "cybersecurity",
        "active": True,
        "keywords": ["cybersecurity analyst", "SOC analyst", "security engineer"],
        "location": "Surat, India",
        "resume_path": "data/resumes/cybersecurity.example.txt",
        "daily_email_cap": 5,
    },
    {
        "id": "data_analyst",
        "active": True,
        "keywords": ["data analyst", "business analyst"],
        "location": "Surat, India",
        "resume_path": "data/resumes/data_analyst.example.txt",
        "daily_email_cap": 5,
    },
]

MAX_RESULTS_PER_SOURCE = 20
DAYS_BACK = int(os.getenv("DAYS_BACK", "1"))
ADZUNA_APP_ID = os.getenv("ADZUNA_APP_ID", "")
ADZUNA_APP_KEY = os.getenv("ADZUNA_APP_KEY", "")
ADZUNA_COUNTRY = os.getenv("ADZUNA_COUNTRY", "in")
USE_REMOTIVE = True
USE_REMOTEOK = True
USE_ADZUNA = True
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama").strip().lower()
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
GMAIL_ADDRESS = os.getenv("GMAIL_ADDRESS", "")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")
GLOBAL_DAILY_EMAIL_CAP = int(os.getenv("GLOBAL_DAILY_EMAIL_CAP", "15"))
SENDER_NAME = os.getenv("SENDER_NAME", "Your Name")
ALERT_METHOD = os.getenv("ALERT_METHOD", "telegram").strip().lower()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
DB_PATH = "data/tracker.db"
REVIEW_ONLY = True
ALLOW_GUESSED_EMAILS = False
LOCAL_TIMEZONE = os.getenv("JOB_AGENT_TZ", "Asia/Kolkata")
REVIEW_QUEUE_PATH = "data/review_queue.md"

try:
    ZoneInfo(LOCAL_TIMEZONE)
except (ZoneInfoNotFoundError, ValueError) as error:
    raise ValueError(f"Invalid JOB_AGENT_TZ: {LOCAL_TIMEZONE}") from error
if DAYS_BACK < 1:
    raise ValueError("DAYS_BACK must be at least 1")
if GLOBAL_DAILY_EMAIL_CAP < 1:
    raise ValueError("GLOBAL_DAILY_EMAIL_CAP must be at least 1")
