import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from config import DB_PATH, LOCAL_TIMEZONE

BASE_DIR = Path(__file__).resolve().parent
TRANSITIONS = {
    "new": {"queued_review", "needs_contact", "deferred_cap", "failed"},
    "deferred_cap": {"queued_review", "needs_contact", "deferred_cap", "failed"},
    "failed": {"queued_review", "needs_contact", "deferred_cap", "failed"},
    "needs_contact": {"queued_review", "needs_contact", "deferred_cap", "failed", "rejected"},
    "queued_review": {"approved", "rejected", "needs_contact", "failed"},
    "approved": {"sent", "rejected", "failed"},
    "rejected": set(),
    "sent": set(),
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
 job_id TEXT, domain TEXT, title TEXT, company TEXT,
 source TEXT, url TEXT, seen_at TEXT, status TEXT DEFAULT 'new',
 status_reason TEXT, updated_at TEXT, PRIMARY KEY (job_id, domain));
CREATE TABLE IF NOT EXISTS drafts (
 job_id TEXT, domain TEXT, contact_email TEXT,
 contact_confidence TEXT, subject TEXT, body TEXT,
 tailored_summary TEXT, matched_keywords TEXT, created_at TEXT,
 PRIMARY KEY (job_id, domain));
CREATE TABLE IF NOT EXISTS emails_sent (
 id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT, domain TEXT,
 to_email TEXT, subject TEXT, message_id TEXT, sent_at TEXT,
 replied INTEGER DEFAULT 0);
"""


def _db_path():
    path = Path(os.getenv("JOB_AGENT_DB", DB_PATH))
    return path if path.is_absolute() else BASE_DIR / path


def _now():
    return datetime.now(ZoneInfo(LOCAL_TIMEZONE))


@contextmanager
def get_conn():
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _primary_key(conn, table):
    return [row[1] for row in conn.execute(f"PRAGMA table_info({table})") if row[5]]


def _migrate(conn):
    for table in ("jobs", "drafts"):
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        if exists and _primary_key(conn, table) == ["job_id"]:
            conn.execute(f"ALTER TABLE {table} RENAME TO {table}_old")
            conn.executescript(SCHEMA)
            columns = [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]
            old = {row[1] for row in conn.execute(f"PRAGMA table_info({table}_old)")}
            shared = [column for column in columns if column in old]
            names = ",".join(shared)
            conn.execute(f"INSERT OR IGNORE INTO {table} ({names}) SELECT {names} FROM {table}_old")
            conn.execute(f"DROP TABLE {table}_old")


def init_db():
    with get_conn() as conn:
        _migrate(conn)
        conn.executescript(SCHEMA)


def upsert_job(job, domain_id):
    now = _now().isoformat()
    with get_conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO jobs VALUES (?,?,?,?,?,?,?,'new','',?)",
            (job["job_id"], domain_id, job.get("title", ""), job.get("company", ""),
             job.get("source", ""), job.get("url", ""), now, now),
        )
        return conn.execute(
            "SELECT status FROM jobs WHERE job_id=? AND domain=?",
            (job["job_id"], domain_id),
        ).fetchone()[0]


def get_status(job_id, domain_id):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT status FROM jobs WHERE job_id=? AND domain=?", (job_id, domain_id)
        ).fetchone()
        return row[0] if row else None


def set_status(job_id, status, reason="", domain_id=None):
    with get_conn() as conn:
        if domain_id is None:
            rows = conn.execute(
                "SELECT domain,status FROM jobs WHERE job_id=?", (job_id,)
            ).fetchall()
            if len(rows) != 1:
                raise ValueError("domain_id is required when a job exists in multiple domains")
            domain_id, current = rows[0]
        else:
            row = conn.execute(
                "SELECT status FROM jobs WHERE job_id=? AND domain=?", (job_id, domain_id)
            ).fetchone()
            if row is None:
                raise ValueError(f"Unknown job {job_id} in domain {domain_id}")
            current = row[0]
        if status != current and status not in TRANSITIONS.get(current, set()):
            raise ValueError(f"Invalid status transition {current} -> {status}")
        conn.execute(
            "UPDATE jobs SET status=?,status_reason=?,updated_at=? WHERE job_id=? AND domain=?",
            (status, reason, _now().isoformat(), job_id, domain_id),
        )


def save_draft(job_id, domain, contact, draft):
    now = _now().isoformat()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO drafts VALUES (?,?,?,?,?,?,?,?,?)
            ON CONFLICT(job_id,domain) DO UPDATE SET
             contact_email=excluded.contact_email,
             contact_confidence=excluded.contact_confidence,
             subject=excluded.subject, body=excluded.body,
             tailored_summary=excluded.tailored_summary,
             matched_keywords=excluded.matched_keywords
            """,
            (job_id, domain, contact.get("email"), contact.get("confidence"),
             draft.get("email_subject", ""), draft.get("email_body", ""),
             draft.get("tailored_summary", ""),
             json.dumps(draft.get("matched_keywords", [])), now),
        )


def _queue(statuses):
    marks = ",".join("?" for _ in statuses)
    with get_conn() as conn:
        return [dict(row) for row in conn.execute(
            f"""
            SELECT j.*,d.contact_email,d.contact_confidence,d.subject,d.body,
                   d.tailored_summary,d.matched_keywords
            FROM jobs j LEFT JOIN drafts d
              ON d.job_id=j.job_id AND d.domain=j.domain
            WHERE j.status IN ({marks})
            ORDER BY j.domain,j.updated_at
            """, statuses)]


def review_queue():
    return _queue(("queued_review", "needs_contact", "deferred_cap", "failed"))


def approved_queue():
    return _queue(("approved",))


def get_job_draft(job_id, domain_id):
    rows = [row for row in _queue(tuple(TRANSITIONS))
            if row["job_id"] == job_id and row["domain"] == domain_id]
    return rows[0] if rows else None


def approve_job(job_id, domain_id):
    row = get_job_draft(job_id, domain_id)
    if row is None:
        raise ValueError(f"Unknown job {job_id} in domain {domain_id}")
    if row["contact_confidence"] != "from_posting" or not row["contact_email"]:
        raise ValueError("Only a verified posting contact can be approved for sending")
    set_status(job_id, "approved", "approved by reviewer", domain_id)


def reject_job(job_id, domain_id):
    set_status(job_id, "rejected", "rejected by reviewer", domain_id)


def record_email_sent(job_id, domain, to_email, subject, message_id):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO emails_sent (job_id,domain,to_email,subject,message_id,sent_at) VALUES (?,?,?,?,?,?)",
            (job_id, domain, to_email, subject, message_id, _now().isoformat()),
        )
    set_status(job_id, "sent", "", domain)


def _count_today(table, column, domain=None):
    today = _now().date().isoformat()
    query = f"SELECT COUNT(*) FROM {table} WHERE {column} LIKE ?"
    args = [f"{today}%"]
    if domain:
        query += " AND domain=?"
        args.append(domain)
    with get_conn() as conn:
        return conn.execute(query, args).fetchone()[0]


def emails_sent_today(domain=None):
    return _count_today("emails_sent", "sent_at", domain)


def drafts_today(domain=None):
    return _count_today("drafts", "created_at", domain)


def get_unreplied_threads():
    with get_conn() as conn:
        return conn.execute(
            "SELECT id,domain,job_id,to_email,subject,message_id FROM emails_sent WHERE replied=0"
        ).fetchall()


def mark_replied(row_id):
    with get_conn() as conn:
        conn.execute("UPDATE emails_sent SET replied=1 WHERE id=?", (row_id,))
