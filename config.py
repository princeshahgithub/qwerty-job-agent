"""
Central configuration. Fill in your own values before running.
Nothing here talks to LinkedIn/Indeed/Naukri login sessions -> no account-ban risk.
"""

import os

# ── Domains (sub-agents) ─────────────────────────────────────────────
# Each domain runs as its own independent "sub-agent": its own keywords,
# its own resume (tailored to that field), its own daily email quota.
# Add/remove domains freely — just add/remove dicts from this list.
# Set "active": False to pause a domain without deleting its config.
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
    # {
    #     "id": "your_new_domain",
    #     "active": True,
    #     "keywords": ["keyword one", "keyword two"],
    #     "location": "Surat, India",
    #     "resume_path": "data/resumes/your_new_domain.txt",
    #     "daily_email_cap": 5,
    # },
]

MAX_RESULTS_PER_SOURCE = 20
DAYS_BACK = 1  # only fetch postings from the last N days (daily-run friendly)

# ── Free job-search APIs ─────────────────────────────────────────────
# Adzuna: sign up free at https://developer.adzuna.com/  (no card required)
ADZUNA_APP_ID = os.getenv("ADZUNA_APP_ID", "")
ADZUNA_APP_KEY = os.getenv("ADZUNA_APP_KEY", "")
ADZUNA_COUNTRY = "in"  # country code, e.g. "in", "gb", "us"

# Remotive & RemoteOK need no key at all (public JSON endpoints)
USE_REMOTIVE = True
USE_REMOTEOK = True
USE_ADZUNA = True

# ── Resume tailoring (LLM) ───────────────────────────────────────────
# Pick ONE: "anthropic" (needs API key, small free credits) or "ollama" (fully free, local)
LLM_PROVIDER = "ollama"  # "anthropic" or "ollama"
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
OLLAMA_MODEL = "llama3.1:8b"  # requires `ollama pull llama3.1:8b` locally
OLLAMA_URL = "http://localhost:11434/api/generate"

# ── Email sending (Gmail via App Password — NOT your normal password) ──
# Setup: Google Account -> Security -> 2-Step Verification -> App Passwords
GMAIL_ADDRESS = os.getenv("GMAIL_ADDRESS", "you@gmail.com")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")
# Hard ceiling across ALL domains combined, even if per-domain caps add up to more.
# Keeps total daily sending volume safe for your Gmail account's reputation.
GLOBAL_DAILY_EMAIL_CAP = 15
SENDER_NAME = "Your Name"

# ── Reply alerts ─────────────────────────────────────────────────────
ALERT_METHOD = "telegram"  # "telegram" or "none" (extend as needed)
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# ── Storage ───────────────────────────────────────────────────────────
DB_PATH = "data/tracker.db"

# ── Safety defaults (v2) ─────────────────────────────────────────────
# Review-first: drafts go to a queue; nothing is sent automatically.
REVIEW_ONLY = True
# Guessed careers@ addresses are suggestions only, never sendable.
ALLOW_GUESSED_EMAILS = False
# Daily caps reset at local midnight in this timezone.
LOCAL_TIMEZONE = os.getenv("JOB_AGENT_TZ", "Asia/Kolkata")
REVIEW_QUEUE_PATH = "data/review_queue.md"


# ── Local overrides (never pushed) ───────────────────────────────────
# Put real roles/resume paths in config_local.py (git-ignored). See
# config_local.example.py. Safety switches cannot be loosened locally.
try:
    import config_local as _local
    for _name in ("DOMAINS", "SENDER_NAME", "GLOBAL_DAILY_EMAIL_CAP",
                  "ADZUNA_COUNTRY", "DAYS_BACK"):
        if hasattr(_local, _name):
            globals()[_name] = getattr(_local, _name)
except ImportError:
    pass
REVIEW_ONLY = True
ALLOW_GUESSED_EMAILS = False
