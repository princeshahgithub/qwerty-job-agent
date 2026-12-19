# Qwerty Job Agent

Review-first daily job search and outreach agent. It searches public job APIs,
ranks postings per domain, drafts a tailored summary and cold email, and writes
drafts to a review queue. Nothing sends automatically. A draft can be sent only
after you approve it in the tracker, only to a hiring address printed in the
posting, and only within the daily caps.

Safety defaults: `REVIEW_ONLY=True` and `ALLOW_GUESSED_EMAILS=False`. Guessed
`careers@` addresses are suggestions only and are never sendable. There is no
scraping and no logged-in job-board session. Gmail sending still carries normal
deliverability and account-reputation risk, so keep caps low and review drafts.

The shipped resumes in `data/resumes/*.example.txt` are placeholders. Live
drafting refuses placeholder resumes. Copy an example to a non-example `.txt`
name, fill in real experience, and point the domain at it in `config.py`. Real
resumes are git-ignored. If you select Anthropic, resume and job text are sent
to that cloud API; Ollama keeps drafting local.

## Install

```bash
cd qwerty-job-agent
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Windows activation: `venv\Scripts\activate`. Put every secret in `.env` or the
environment. Never edit secrets into `config.py`; this repository is public.
`.env` is loaded automatically and existing environment variables win.

## Command cheat sheet

| Command | What it does |
|---|---|
| `python3 main.py --demo` | Offline sample jobs, no network, no LLM, no sending |
| `python3 main.py demo` | Same offline demo |
| `python3 main.py search` | Live search, rank, draft, export review queue |
| `python3 main.py` | Same live search |
| `python3 main.py review` | List queued drafts and export `data/review_queue.md` and `.json` |
| `python3 main.py approve JOB_ID DOMAIN` | Approve one queued draft with a verified posting contact |
| `python3 main.py reject JOB_ID DOMAIN` | Reject one queued draft |
| `python3 main.py send-approved` | Send tracker-approved drafts only, within caps |
| `python3 main.py send-approved --job-id JOB_ID --domain DOMAIN` | Send one specific approved draft |
| `python3 main.py check-replies` | Poll Gmail IMAP for replies and alert |
| `python3 reply_checker.py` | Same reply check |
| `python3 -m unittest discover -s tests -v` | Offline test suite with mocks |
| `python3 main.py --help` | Command help |

Find one specific draft with `python3 main.py review`, then approve it by the
printed job id and domain. The same id and domain appear in
`data/review_queue.md` and `data/review_queue.json`.

## How a trade through the pipeline works

1. Search Adzuna, Remotive, and RemoteOK per active domain in `config.py`.
   `DAYS_BACK` limits posting age where the source provides dates.
2. Rank by keyword match. Daily draft caps are checked before any LLM call;
   capped jobs become `deferred_cap` and stay eligible tomorrow.
3. Find a contact. Only a hiring address printed in the posting, such as
   `careers@`, `hr@`, `jobs@`, `recruiting@`, `talent@`, `apply@`, or
   `hiring@`, is sendable. Support, privacy, sales, and similar addresses are
   not treated as hiring contacts. A guessed address is never sendable.
4. Draft with Ollama or Anthropic. LLM JSON is schema-validated; invalid output
   falls back to a plain draft. Posting and resume text are delimited as
   untrusted data in the prompt.
5. Review the queue. `approve` moves `queued_review` to `approved` only when
   the tracker holds a verified posting contact. `reject` closes the draft.
6. `send-approved` re-reads approval, contact confidence, recipient, and
   subject from the tracker, validates them against header injection, enforces
   per-domain and global daily send caps, and only then uses Gmail SMTP. With
   Gmail credentials unset it prints a dry run and marks nothing sent.
7. `check-replies` matches replies by Message-ID references, skips
   auto-responders by reply subject and body, alerts first, and only then
   marks the thread replied.

Statuses: `new`, `queued_review`, `needs_contact`, `deferred_cap`, `failed`,
`approved`, `rejected`, `sent`. Transitions are enforced in `tracker.py`. The
same posting can exist independently in two domains.

## Offline demo

`docs/index.html` is a static offline replay of the sample pipeline and review
queue: sample jobs only, no network, no LLM, and no sending. It shows
`queued_review`, `needs_contact` with a guessed address that can never be
approved, and `deferred_cap`, lets you approve or reject in the browser, and
its send-approved dry run sends 0 drafts. Open the file locally, or serve the
`docs` folder with any static file server. Validate the demo data against the
sample pipeline with `node tools/validate-demo.js`.

## Configuration

Domains live in `config.py`: id, active flag, keywords, location, resume path,
and daily email cap. Ships with `ai_engineer`, `cybersecurity`, and
`data_analyst` examples around Surat, India.

Environment variables are listed in `.env.example`: Adzuna keys and country,
`DAYS_BACK`, LLM provider and models, Gmail address and App Password, sender
name, global cap, alert method, Telegram token and chat id, and
`JOB_AGENT_TZ`. Verify `ANTHROPIC_MODEL` against your Anthropic account before
selecting that provider. Invalid timezone, days-back, and global cap values
fail fast with a clear error.

Credentials: Adzuna from developer.adzuna.com, Gmail App Password from Google
Account security settings after 2-Step Verification, Ollama from ollama.com
then `ollama pull llama3.1:8b`, Telegram bot from BotFather.

## Schedule

Linux or Mac cron example:

```bash
0 9 * * * cd /path/to/qwerty-job-agent && venv/bin/python main.py search >> data/run.log 2>&1
0 15 * * * cd /path/to/qwerty-job-agent && venv/bin/python main.py check-replies >> data/run.log 2>&1
```

Scheduling search and reply checks does not approve or send anything. Sending
stays a manual `send-approved` step after your review.

## Limitations

- Email discovery is conservative. Many postings have no hiring address, and
  those drafts wait as `needs_contact` instead of guessing a recipient.
- Tailoring is text-only. No formatted resume attachment is generated yet.
- Search quality depends on public API coverage and keyword matching.
- Review every draft before approving, especially for a new domain. The LLM is
  instructed not to invent experience, but only your review makes a draft true.
- Keep sending volume low and varied to protect Gmail reputation.
