import os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["JOB_AGENT_DB"] = str(Path(tempfile.mkdtemp())/"t.db")
import tracker, main
from email_finder import find_candidate_email
JOBS=[{"job_id":f"j{i}","title":"AI Engineer","company":f"Co{i}","source":"demo",
       "url":"https://example.com","description":"AI engineer role. hiring@co.example" if i==0 else "AI engineer role"}
      for i in range(3)]
class T(unittest.TestCase):
    def test_cap_defers_not_consumes(self):
        tracker.init_db()
        d={"id":"ai_engineer","keywords":["AI engineer"],"daily_email_cap":2}
        main.process_domain(d, JOBS, lambda j,dom: main.fallback_draft(j))
        rows={r["job_id"]:r["status"] for r in tracker.review_queue()}
        self.assertEqual(rows["j0"],"queued_review")
        self.assertEqual(rows["j1"],"needs_contact")
        self.assertEqual(rows["j2"],"deferred_cap")  # eligible again tomorrow
    def test_guessed_never_sendable(self):
        c=find_candidate_email("Acme Pvt Ltd","no email here")
        self.assertFalse(c["sendable"]); self.assertEqual(c["email"],"careers@acme.com")
    def test_posting_email_sendable(self):
        self.assertTrue(find_candidate_email("X","write to jobs@x.example")["sendable"])
if __name__=="__main__": unittest.main()
