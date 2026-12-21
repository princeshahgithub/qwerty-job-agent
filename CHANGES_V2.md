# Qwerty Job Agent v2 — safe review-first version

Built from your original zip. **Nothing sends automatically.**

## Try it (no network, no LLM, no email)
    cd job-agent
    python3 main.py --demo
    cat data/review_queue.md
    python3 -m unittest discover -s tests -v

The demo queues 2 sample drafts and defers the 3rd by cap — proving deferred
jobs are preserved, not consumed.

## What changed
- Job lifecycle: new / queued_review / needs_contact / deferred_cap / failed /
  approved / rejected / sent. Dry runs, caps and failures no longer consume jobs.
- Caps are checked **before** any LLM call, counting today's queued drafts.
- Jobs are ranked by keyword match before drafting.
- Only an email printed in the posting is sendable. Guessed `careers@…`
  addresses are labelled suggestions; the sender refuses them, and refuses
  everything while `REVIEW_ONLY=True` unless explicitly approved.
- Tailored summary + matched keywords are saved and shown in the review queue
  (`data/review_queue.md` + `.json`) instead of being discarded.
- Per-job and per-domain error isolation; LLM/network failure falls back to a
  plain draft instead of killing the run.
- Daily caps use local midnight (`JOB_AGENT_TZ`, default Asia/Kolkata).
- Paths resolve relative to the project folder, not your current directory.
- Legal suffixes (Pvt Ltd etc.) stripped when suggesting a domain.

## Still yours to decide before real use
- Real domains/keywords/location and real resumes (the ones in the zip are
  placeholders — I didn't assume they're yours).
- Adzuna keys / Ollama model, if you want live search + tailoring.
- How approved drafts get sent (manual, or an approve-then-send step with a
  tailored resume attached).
