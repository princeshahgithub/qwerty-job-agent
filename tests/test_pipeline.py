import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["JOB_AGENT_DB"] = str(Path(tempfile.mkdtemp()) / "t.db")

import config
import email_sender
import job_search
import main
import reply_checker
import resume_tailor
import tracker
from email_finder import extract_posting_email, find_candidate_email, guess_domain_from_company

JOBS = [
    {"job_id": f"j{i}", "title": "AI Engineer", "company": f"Co{i}", "source": "demo",
     "url": "https://example.com",
     "description": "AI engineer role. hiring@co.example" if i == 0 else "AI engineer role"}
    for i in range(3)
]


def fresh_db():
    path = Path(tempfile.mkdtemp()) / "t.db"
    os.environ["JOB_AGENT_DB"] = str(path)
    tracker.init_db()
    return path


class PipelineTests(unittest.TestCase):
    def setUp(self):
        fresh_db()

    def test_cap_defers_not_consumes(self):
        domain = {"id": "ai_engineer", "keywords": ["AI engineer"], "daily_email_cap": 2}
        main.process_domain(domain, JOBS, lambda job, item: main.fallback_draft(job))
        rows = {row["job_id"]: row["status"] for row in tracker.review_queue()}
        self.assertEqual(rows["j0"], "queued_review")
        self.assertEqual(rows["j1"], "needs_contact")
        self.assertEqual(rows["j2"], "deferred_cap")

    def test_guessed_never_sendable(self):
        contact = find_candidate_email("Acme Pvt Ltd", "no email here")
        self.assertFalse(contact["sendable"])
        self.assertEqual(contact["email"], "careers@acme.com")

    def test_posting_email_sendable(self):
        self.assertTrue(find_candidate_email("X", "write to jobs@x.example")["sendable"])

    def test_non_hiring_email_not_sendable(self):
        contact = find_candidate_email("X", "privacy@x.example support@x.example")
        self.assertFalse(contact["sendable"])
        self.assertEqual(contact["confidence"], "manual_needed")
        self.assertIsNone(extract_posting_email("sales@x.example"))

    def test_guess_keeps_technologies_word(self):
        self.assertEqual(
            guess_domain_from_company("Acme Technologies Pvt Ltd"),
            "acmetechnologies.com",
        )

    def test_same_job_two_domains(self):
        job = dict(JOBS[0])
        tracker.upsert_job(job, "ai_engineer")
        tracker.upsert_job(job, "data_analyst")
        tracker.set_status(job["job_id"], "failed", "x", "ai_engineer")
        self.assertEqual(tracker.get_status(job["job_id"], "data_analyst"), "new")

    def test_transition_guard(self):
        tracker.upsert_job(JOBS[0], "ai_engineer")
        with self.assertRaises(ValueError):
            tracker.set_status("j0", "approved", "", "ai_engineer")
        with self.assertRaises(ValueError):
            tracker.set_status("j0", "sent", "", "ai_engineer")

    def test_approve_requires_posting_contact(self):
        domain = {"id": "ai_engineer", "keywords": ["AI engineer"], "daily_email_cap": 5}
        main.process_domain(domain, JOBS[:2], lambda job, item: main.fallback_draft(job))
        tracker.approve_job("j0", "ai_engineer")
        self.assertEqual(tracker.get_status("j0", "ai_engineer"), "approved")
        with self.assertRaises(ValueError):
            tracker.approve_job("j1", "ai_engineer")

    def test_reject(self):
        domain = {"id": "ai_engineer", "keywords": ["AI engineer"], "daily_email_cap": 5}
        main.process_domain(domain, JOBS[:1], lambda job, item: main.fallback_draft(job))
        tracker.reject_job("j0", "ai_engineer")
        self.assertEqual(tracker.get_status("j0", "ai_engineer"), "rejected")

    def test_sender_requires_tracker_approval(self):
        domain = {"id": "ai_engineer", "keywords": ["AI engineer"], "daily_email_cap": 5}
        main.process_domain(domain, JOBS[:1], lambda job, item: main.fallback_draft(job))
        self.assertIsNone(email_sender.send_approved("j0", "ai_engineer"))

    def test_sender_dry_run_does_not_mark_sent(self):
        domain = {"id": "ai_engineer", "keywords": ["AI engineer"], "daily_email_cap": 5}
        main.process_domain(domain, JOBS[:1], lambda job, item: main.fallback_draft(job))
        tracker.approve_job("j0", "ai_engineer")
        with patch.object(email_sender, "GMAIL_APP_PASSWORD", ""):
            self.assertIsNone(email_sender.send_approved("j0", "ai_engineer"))
        self.assertEqual(tracker.get_status("j0", "ai_engineer"), "approved")

    def test_sender_mock_smtp(self):
        domain = {"id": "ai_engineer", "keywords": ["AI engineer"], "daily_email_cap": 5}
        main.process_domain(domain, JOBS[:1], lambda job, item: main.fallback_draft(job))
        tracker.approve_job("j0", "ai_engineer")
        server = MagicMock()
        factory = MagicMock(return_value=MagicMock(
            __enter__=MagicMock(return_value=server),
            __exit__=MagicMock(return_value=False),
        ))
        with patch.object(email_sender, "GMAIL_APP_PASSWORD", "app-password"), \
                patch.object(email_sender, "GMAIL_ADDRESS", "me@example.com"):
            message_id = email_sender.send_approved("j0", "ai_engineer", smtp_factory=factory)
        self.assertTrue(message_id)
        server.sendmail.assert_called_once()
        self.assertEqual(tracker.get_status("j0", "ai_engineer"), "sent")

    def test_header_injection_guards(self):
        with self.assertRaises(ValueError):
            email_sender.validate_recipient("a@example.com\nBcc: x@example.com")
        with self.assertRaises(ValueError):
            email_sender.validate_subject("Hello\nBcc: x@example.com")

    def test_env_loading(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ".env"
            path.write_text("QWERTY_TEST_VALUE=from-file\n", encoding="utf-8")
            os.environ.pop("QWERTY_TEST_VALUE", None)
            config.load_env(path)
            self.assertEqual(os.environ["QWERTY_TEST_VALUE"], "from-file")

    def test_strip_html_and_remoteok_matching(self):
        self.assertEqual(job_search.strip_html("<p>AI &amp; ML</p>"), "AI & ML")
        self.assertTrue(job_search._keyword_matches("machine learning engineer", "ML Engineer", ["machine", "learning", "engineer"]))
        self.assertFalse(job_search._keyword_matches("data analyst", "Data Engineer", ["data"]))

    def test_llm_schema_validation(self):
        good = {
            "tailored_summary": "Summary",
            "matched_keywords": ["Python"],
            "email_subject": "Application",
            "email_body": "Body",
        }
        self.assertEqual(resume_tailor.validate_draft(good)["email_subject"], "Application")
        for bad in ([], {"tailored_summary": []}, {**good, "matched_keywords": "Python"},
                    {**good, "email_subject": "Hi\nBcc: x@example.com"}):
            with self.assertRaises(ValueError):
                resume_tailor.validate_draft(bad)

    def test_placeholder_resume_refused(self):
        with self.assertRaises(ValueError):
            resume_tailor.load_resume_for_domain("data/resumes/ai_engineer.example.txt")

    def test_reply_checker_logout_and_alert_order(self):
        tracker.upsert_job(JOBS[0], "ai_engineer")
        tracker.set_status("j0", "queued_review", "", "ai_engineer")
        with tracker.get_conn() as conn:
            conn.execute(
                "INSERT INTO emails_sent (job_id,domain,to_email,subject,message_id,sent_at) VALUES (?,?,?,?,?,?)",
                ("j0", "ai_engineer", "hiring@co.example", "Application", "<m1@x>", "2026-12-19T09:00:00"),
            )
        raw = b"Subject: Re: Application\r\n\r\nThanks, let us talk."
        imap = MagicMock()
        imap.search.return_value = ("OK", [b"1"])
        imap.fetch.return_value = ("OK", [(b"1", raw)])
        with patch.object(reply_checker, "GMAIL_APP_PASSWORD", "app-password"), \
                patch.object(reply_checker, "GMAIL_ADDRESS", "me@example.com"), \
                patch.object(reply_checker, "fire_alert", return_value=True):
            found = reply_checker.check_replies(imap_factory=lambda: imap)
        self.assertEqual(found, 1)
        imap.logout.assert_called_once()
        self.assertEqual(tracker.get_unreplied_threads(), [])


if __name__ == "__main__":
    unittest.main()
