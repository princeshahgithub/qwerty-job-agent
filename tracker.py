"""SQLite tracker with a real job-status lifecycle (v2).

Statuses: new -> queued_review | needs_contact | deferred_cap | failed
          queued_review -> approved | rejected | sent
A job is never consumed by a dry run, a cap, or a failure: deferred/failed
jobs stay eligible on the next run.
"""
import json, os, sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from config import DB_PATH, LOCAL_TIMEZONE

BASE_DIR = Path(__file__).resolve().parent
def _db_path():
    p = Path(os.getenv("JOB_AGENT_DB", DB_PATH))
    return p if p.is_absolute() else BASE_DIR / p
def _now():
    return datetime.now(ZoneInfo(LOCAL_TIMEZONE))
SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
 job_id TEXT PRIMARY KEY, domain TEXT, title TEXT, company TEXT,
 source TEXT, url TEXT, seen_at TEXT, status TEXT DEFAULT 'new',
 status_reason TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS drafts (
 job_id TEXT PRIMARY KEY, domain TEXT, contact_email TEXT,
 contact_confidence TEXT, subject TEXT, body TEXT,
 tailored_summary TEXT, matched_keywords TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS emails_sent (
 id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT, domain TEXT,
 to_email TEXT, subject TEXT, message_id TEXT, sent_at TEXT,
 replied INTEGER DEFAULT 0);
"""
@contextmanager
def get_conn():
    path=_db_path(); path.parent.mkdir(parents=True, exist_ok=True)
    conn=sqlite3.connect(path); conn.row_factory=sqlite3.Row
    try:
        yield conn; conn.commit()
    finally: conn.close()
def init_db():
    with get_conn() as c:
        c.executescript(SCHEMA)
        cols={r[1] for r in c.execute("PRAGMA table_info(jobs)")}
        for col in ("status TEXT DEFAULT 'new'","status_reason TEXT","updated_at TEXT"):
            if col.split()[0] not in cols: c.execute(f"ALTER TABLE jobs ADD COLUMN {col}")
def upsert_job(job, domain_id):
    """Insert if new; return current status. Never resets an existing status."""
    now=_now().isoformat()
    with get_conn() as c:
        c.execute("INSERT OR IGNORE INTO jobs VALUES (?,?,?,?,?,?,?,'new','',?)",
          (job["job_id"],domain_id,job.get("title",""),job.get("company",""),
           job.get("source",""),job.get("url",""),now,now))
        return c.execute("SELECT status FROM jobs WHERE job_id=?",(job["job_id"],)).fetchone()[0]
def get_job(job_id):
    with get_conn() as c:
        r=c.execute("SELECT * FROM jobs WHERE job_id=?",(job_id,)).fetchone()
        return dict(r) if r else None
def set_status(job_id,status,reason=""):
    with get_conn() as c:
        c.execute("UPDATE jobs SET status=?,status_reason=?,updated_at=? WHERE job_id=?",
                  (status,reason,_now().isoformat(),job_id))
def save_draft(job_id,domain,contact,draft):
    with get_conn() as c:
        c.execute("INSERT OR REPLACE INTO drafts VALUES (?,?,?,?,?,?,?,?,?)",
          (job_id,domain,contact.get("email"),contact.get("confidence"),
           draft.get("email_subject",""),draft.get("email_body",""),
           draft.get("tailored_summary",""),json.dumps(draft.get("matched_keywords",[])),
           _now().isoformat()))
def review_queue():
    with get_conn() as c:
        return [dict(r) for r in c.execute("""
          SELECT j.*,d.contact_email,d.contact_confidence,d.subject,d.body,
                 d.tailored_summary,d.matched_keywords
          FROM jobs j LEFT JOIN drafts d ON d.job_id=j.job_id
          WHERE j.status IN ('queued_review','needs_contact','deferred_cap','failed')
          ORDER BY j.domain,j.updated_at""")]
def record_email_sent(job_id,domain,to_email,subject,message_id):
    with get_conn() as c:
        c.execute("INSERT INTO emails_sent (job_id,domain,to_email,subject,message_id,sent_at) VALUES (?,?,?,?,?,?)",
                  (job_id,domain,to_email,subject,message_id,_now().isoformat()))
    set_status(job_id,"sent")
def emails_sent_today(domain=None):
    today=_now().date().isoformat()
    with get_conn() as c:
        q="SELECT COUNT(*) FROM emails_sent WHERE sent_at LIKE ?"
        args=[f"{today}%"]
        if domain: q+=" AND domain=?"; args.append(domain)
        return c.execute(q,args).fetchone()[0]
def drafts_today(domain=None):
    today=_now().date().isoformat()
    with get_conn() as c:
        q="SELECT COUNT(*) FROM drafts WHERE created_at LIKE ?"; args=[f"{today}%"]
        if domain: q+=" AND domain=?"; args.append(domain)
        return c.execute(q,args).fetchone()[0]
def get_unreplied_threads():
    with get_conn() as c:
        return c.execute("SELECT id,domain,job_id,to_email,subject,message_id FROM emails_sent WHERE replied=0").fetchall()
def mark_replied(row_id):
    with get_conn() as c: c.execute("UPDATE emails_sent SET replied=1 WHERE id=?",(row_id,))
# Back-compat shims
def is_new_job(job_id):
    with get_conn() as c:
        r=c.execute("SELECT status FROM jobs WHERE job_id=?",(job_id,)).fetchone()
        return r is None or r[0] in ("new","deferred_cap","failed","needs_contact")
def mark_job_seen(*a): pass  # v2: deliberately a no-op; use set_status
