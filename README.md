# Daily Job Search + Outreach Agent

> **v2 safety defaults:** `REVIEW_ONLY=True` and `ALLOW_GUESSED_EMAILS=False`.
> Nothing is sent automatically, and guessed `careers@…` addresses are never
> sendable. Drafts land in `data/review_queue.md` for your approval first.
> Try the offline demo with `python3 main.py --demo`, and run tests with
> `python3 -m unittest discover -s tests -v`. See `CHANGES_V2.md`.
>
> The resumes in `data/resumes/*.example.txt` are placeholders. Copy one to
> a non-example `.txt` name for your real resume — real resumes are
> git-ignored so they are not pushed by accident.

A free, self-hosted pipeline that runs on your own PC:
1. Searches free job APIs (Adzuna, Remotive, RemoteOK) daily — no scraping,
   no logged-in sessions on LinkedIn/Indeed/Naukri, so **no account-ban risk**.
2. Tailors your resume summary + a cold email per job using a free local LLM
   (Ollama) or Anthropic's API.
3. Sends the email via your Gmail account.
4. Checks for replies and alerts you on Telegram.


## User-defined targets (no predefined targets)

Targets are set by the user at runtime, never hardcoded:

```bash
python main.py --target ai_engineer=20 --target cybersecurity=15
python main.py --india-ai 20 --india-software 15 --india-cyber 15 --ba 1 --qa 1 --bd 1
python main.py --india-ai 0   # 0 pauses that domain for this run
python main.py --target ai_engineer=20 --global-cap 25 --region india
```

When targets are given, the global daily cap defaults to their sum unless
`--global-cap` is passed. Unknown domain names are rejected with the list of
known domains.

## 1. Install

```bash
cd job-agent
python3 -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## 2. Set up your domains (sub-agents)

Each domain in `config.py`'s `DOMAINS` list is an independent sub-agent: its
own search keywords, its own resume, its own daily email quota. Ships with
`ai_engineer`, `cybersecurity`, and `data_analyst` as examples.

- **Fill in each resume**: copy an example in `data/resumes/` to a real `.txt` resume (one per domain)
  with real experience relevant to that field.
- **Add a domain**: copy one of the dicts in `DOMAINS`, give it a new `id`,
  keywords, and a new resume file path in `data/resumes/`.
- **Remove/pause a domain**: delete its dict, or just set `"active": False`.

The LLM only rewrites the *summary/framing* per job — it's instructed not to
invent skills, but you should still **review every email before this runs
unattended** for the first week or two, especially for a new domain.

## 3. Get free credentials

| Service | Why | Cost | Link |
|---|---|---|---|
| Adzuna | Job search API | Free | https://developer.adzuna.com/ |
| Gmail App Password | Sending email | Free | Google Account → Security → 2-Step Verification → App Passwords |
| Ollama | Local free LLM (skip if using Anthropic) | Free | https://ollama.com then `ollama pull llama3.1:8b` |
| Telegram Bot | Reply alerts | Free | Message @BotFather on Telegram to create a bot + get chat ID |

Set these as environment variables (or edit `config.py` directly — simpler for solo use):

```bash
export ADZUNA_APP_ID="..."
export ADZUNA_APP_KEY="..."
export GMAIL_ADDRESS="you@gmail.com"
export GMAIL_APP_PASSWORD="...16-char app password..."
export TELEGRAM_BOT_TOKEN="..."
export TELEGRAM_CHAT_ID="..."
```

## 4. Edit `config.py`

Set `JOB_KEYWORDS`, `JOB_LOCATION`, and `DAILY_EMAIL_CAP` (keep this low —
10-20/day — to protect your Gmail sending reputation).

## 5. Test in dry-run first

Leave `GMAIL_APP_PASSWORD` unset and run:

```bash
python main.py
```

It will print every email it *would* send instead of sending it. Check the
output looks right before wiring up real sending.

## 6. Schedule it daily

**Linux/Mac (cron):**
```bash
crontab -e
# add:
0 9 * * * cd /path/to/job-agent && venv/bin/python main.py >> data/run.log 2>&1
0 15 * * * cd /path/to/job-agent && venv/bin/python -c "from reply_checker import check_replies; check_replies()" >> data/run.log 2>&1
```

**Windows (Task Scheduler):**
Create a Basic Task → Trigger: Daily → Action: start a program →
`C:\path\to\job-agent\venv\Scripts\python.exe` with argument `main.py` and
"Start in" set to the job-agent folder. Add a second task for `reply_checker.py`.

## Known limitations (please read)

- **Email discovery is a weak point.** `email_finder.py` guesses
  `careers@company.com`-style addresses and only checks the website exists —
  it does NOT verify the mailbox is real. Expect some bounces. For a better
  hit rate, add Hunter.io (25 free searches/month) or manually curate emails
  for companies you really want.
- **Resume tailoring is text-only for now.** It rewrites a summary and drafts
  an email; it doesn't yet generate a new formatted resume file. Once you
  upload your real resume (docx/PDF), this can be extended to produce a
  tailored resume attachment per job.
- **Deliverability**: sending too many near-identical emails from one Gmail
  account can trigger spam flags. Keep `DAILY_EMAIL_CAP` low, keep emails
  genuinely varied, and warm up gradually.
- **Review before scaling up.** Run in dry-run mode and read every drafted
  email for the first couple weeks before trusting it to run fully unattended.
