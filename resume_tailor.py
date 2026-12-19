"""Tailors your base resume + drafts a cold email, per job description,
using either a local free LLM (Ollama) or the Anthropic API."""

import json
import requests

from config import (
    LLM_PROVIDER, OLLAMA_MODEL, OLLAMA_URL,
    ANTHROPIC_API_KEY, SENDER_NAME,
)

PROMPT_TEMPLATE = """You are helping tailor a job application. Given the base resume and
a job description, produce STRICT JSON (no markdown, no commentary) with these keys:

- "tailored_summary": a 2-3 sentence resume summary rewritten to mirror this job's
  key requirements and keywords, based only on real experience in the base resume
  (never invent skills or experience not present in the base resume).
- "matched_keywords": list of up to 8 keywords from the job description that genuinely
  match the candidate's real background.
- "email_subject": short, specific subject line for a cold email to this company.
- "email_body": a concise (120-180 word) cold email to a hiring manager, referencing
  the specific role and company, highlighting 2-3 genuinely relevant points from the
  resume, and asking to be considered / requesting a conversation. Sign off with:
  {sender_name}

BASE RESUME:
{resume}

JOB TITLE: {title}
COMPANY: {company}
JOB DESCRIPTION:
{description}

Return ONLY the JSON object.
"""


def load_resume_for_domain(resume_path: str) -> str:
    """Each domain (sub-agent) has its own resume file — a cybersecurity resume
    should NOT be used to apply for AI engineer roles and vice versa."""
    try:
        with open(resume_path, "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return (
            f"[No resume on file yet at {resume_path} — using placeholder. "
            "Add real resume content before sending real emails for this domain.]"
        )


def _call_ollama(prompt: str) -> str:
    r = requests.post(
        OLLAMA_URL,
        json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False, "format": "json"},
        timeout=120,
    )
    r.raise_for_status()
    return r.json().get("response", "{}")


def _call_anthropic(prompt: str) -> str:
    r = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": "claude-sonnet-4-6",
            "max_tokens": 800,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=60,
    )
    r.raise_for_status()
    content = r.json().get("content", [])
    text = "".join(b.get("text", "") for b in content if b.get("type") == "text")
    return text.replace("```json", "").replace("```", "").strip()


def tailor_for_job(job: dict, resume_path: str) -> dict:
    resume = load_resume_for_domain(resume_path)
    prompt = PROMPT_TEMPLATE.format(
        resume=resume,
        title=job.get("title", ""),
        company=job.get("company", ""),
        description=(job.get("description", "") or "")[:3000],  # keep prompt manageable
        sender_name=SENDER_NAME,
    )

    try:
        raw = _call_ollama(prompt) if LLM_PROVIDER == "ollama" else _call_anthropic(prompt)
    except Exception:
        raw = ""  # fall through to the safe fallback draft below

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # LLM occasionally wraps output oddly; fall back to a safe minimal draft
        return {
            "tailored_summary": "",
            "matched_keywords": [],
            "email_subject": f"Application for {job.get('title', 'the role')} at {job.get('company', '')}",
            "email_body": (
                f"Hi,\n\nI'd like to be considered for the {job.get('title','')} role at "
                f"{job.get('company','')}. (Auto-draft fallback — please review before sending.)\n\n"
                f"{SENDER_NAME}"
            ),
        }
