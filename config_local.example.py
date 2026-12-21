"""Copy to config_local.py (git-ignored) and fill in your real setup.
Your real resume/roles live only there and in data/resumes/*.local.txt,
so pushing to the public repo cannot leak them.
REVIEW_ONLY stays on regardless of anything set here.
"""
SENDER_NAME = "Your Name"
GLOBAL_DAILY_EMAIL_CAP = 5
DOMAINS = [
    {
        "id": "my_role",
        "active": True,
        "keywords": ["your target title", "alternate title"],
        "location": "Your City, India",
        "resume_path": "data/resumes/my_resume.local.txt",
        "daily_email_cap": 5,
    },
]
