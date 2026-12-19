# Qwerty Job Agent changes

Review-first pipeline. Nothing sends automatically.

## Offline demo

```bash
cd qwerty-job-agent
python3 main.py --demo
cat data/review_queue.md
python3 -m unittest discover -s tests -v
```

The demo queues 2 sample drafts and defers the 3rd by cap, proving deferred
jobs are preserved, not consumed.

## Safety model

- Job lifecycle: new, queued_review, needs_contact, deferred_cap, failed,
  approved, rejected, sent. Transitions are enforced.
- Caps are checked before any LLM call and again before sending.
- Only a hiring email printed in the posting is sendable. Guessed addresses
  are labelled suggestions and the sender refuses them.
- Approval is read from tracker state, never trusted from caller arguments.
- Recipient and subject are validated against header injection.
- Drafts, tailored summaries, and matched keywords are saved in the review
  queue as Markdown and JSON.
- Daily caps use local midnight from `JOB_AGENT_TZ`, default Asia/Kolkata.
- Secrets load from `.env` or the environment, never from `config.py`.

## Still yours to decide before real use

- Real domains, keywords, location, and real resumes. Placeholder resumes are
  refused for live drafting.
- Adzuna keys and Ollama or Anthropic model, if you want live search and
  tailoring.
- Which drafts to approve. Sending is always the manual `send-approved` step.
