import argparse
import json
import sys
from pathlib import Path

from config import DOMAINS, GLOBAL_DAILY_EMAIL_CAP, REVIEW_QUEUE_PATH
from email_finder import find_candidate_email
from tracker import (
    approve_job,
    approved_queue,
    drafts_today,
    init_db,
    reject_job,
    review_queue,
    save_draft,
    set_status,
    upsert_job,
)

BASE_DIR = Path(__file__).resolve().parent
ELIGIBLE = {"new", "deferred_cap", "failed", "needs_contact"}


def score(job, domain):
    text = f"{job.get('title', '')} {job.get('description', '')}".lower()
    title = job.get("title", "").lower()
    return sum(
        3 if keyword.lower() in title else 1
        for keyword in domain["keywords"] if keyword.lower() in text
    )


def fallback_draft(job):
    return {
        "tailored_summary": "",
        "matched_keywords": [],
        "email_subject": f"Application for {job.get('title', '')} at {job.get('company', '')}",
        "email_body": (
            f"Hi,\n\nI'd like to be considered for the {job.get('title', '')} role at "
            f"{job.get('company', '')}.\n\n[Review and personalise before sending.]"
        ),
    }


def process_domain(domain, jobs, tailor):
    ranked = sorted(jobs, key=lambda job: score(job, domain), reverse=True)
    cap = domain.get("daily_email_cap", 5)
    made = 0
    for job in ranked:
        status = upsert_job(job, domain["id"])
        if status not in ELIGIBLE:
            print(f"[{domain['id']}] skip ({status}): {job.get('title')}")
            continue
        if drafts_today(domain["id"]) >= cap or drafts_today() >= GLOBAL_DAILY_EMAIL_CAP:
            set_status(job["job_id"], "deferred_cap",
                       "daily draft cap reached; retry tomorrow", domain["id"])
            print(f"[{domain['id']}] deferred (cap): {job.get('title')}")
            continue
        try:
            contact = find_candidate_email(job.get("company", ""), job.get("description", ""))
            draft = tailor(job, domain)
            save_draft(job["job_id"], domain["id"], contact, draft)
            made += 1
            if contact["sendable"]:
                set_status(job["job_id"], "queued_review",
                           "draft ready for your approval", domain["id"])
            else:
                set_status(job["job_id"], "needs_contact", contact["note"], domain["id"])
            print(f"[{domain['id']}] queued ({contact['confidence']}): "
                  f"{job.get('title')} @ {job.get('company')}")
        except Exception as error:
            set_status(job["job_id"], "failed",
                       f"{type(error).__name__}: {error}", domain["id"])
            print(f"[{domain['id']}] failed (will retry): {job.get('title')} - {error}")
    return made


def export_queue():
    rows = review_queue()
    out = BASE_DIR / REVIEW_QUEUE_PATH
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Review queue\n",
        "Nothing here has been sent. Approve/edit each draft, verify the contact, "
        "then send manually or via an approved send step.\n",
    ]
    for row in rows:
        lines += [
            f"## [{row['status']}] {row['title']} @ {row['company']}",
            f"- Job: {row['job_id']} - Domain: {row['domain']} - Source: {row['source']} - {row['url']}",
            f"- Contact: {row['contact_email'] or 'none'} ({row['contact_confidence'] or 'n/a'})",
            f"- Note: {row['status_reason'] or ''}",
            f"- Tailored summary: {row['tailored_summary'] or '(none)'}",
            f"- Matched keywords: {row['matched_keywords'] or '[]'}",
            f"\n**Subject:** {row['subject'] or ''}\n\n{row['body'] or ''}\n",
        ]
    out.write_text("\n".join(lines), encoding="utf-8")
    out.with_suffix(".json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return out, len(rows)


def run_search(demo=False):
    init_db()
    if demo:
        jobs = json.loads((BASE_DIR / "sample_jobs.json").read_text(encoding="utf-8"))
        domain = dict(DOMAINS[0])
        domain["daily_email_cap"] = 2
        process_domain(domain, jobs, lambda job, item: fallback_draft(job))
    else:
        from job_search import search_jobs_for_domain
        from resume_tailor import tailor_for_job

        for domain in [item for item in DOMAINS if item.get("active", True)]:
            try:
                jobs = search_jobs_for_domain(domain)
            except Exception as error:
                print(f"[{domain['id']}] search failed, continuing: {error}")
                continue
            process_domain(
                domain, jobs,
                lambda job, item: tailor_for_job(job, str(BASE_DIR / item["resume_path"])),
            )
    path, count = export_queue()
    print(f"\nReview queue: {count} item(s) -> {path}  (nothing sent)")
    return 0


def list_review():
    init_db()
    path, count = export_queue()
    for row in review_queue():
        print(f"{row['job_id']} [{row['domain']}] {row['status']} "
              f"{row['title']} @ {row['company']} contact={row['contact_email'] or 'none'} "
              f"({row['contact_confidence'] or 'n/a'})")
    print(f"Review queue: {count} item(s) -> {path}  (nothing sent)")
    return 0


def send_approved(job_id=None, domain_id=None):
    init_db()
    from email_sender import send_approved as send_one

    rows = approved_queue()
    if job_id:
        rows = [row for row in rows if row["job_id"] == job_id
                and (domain_id is None or row["domain"] == domain_id)]
    if not rows:
        print("No approved drafts to send.")
        return 0
    sent = 0
    for row in rows:
        try:
            if send_one(row["job_id"], row["domain"]):
                sent += 1
        except ValueError as error:
            print(f"[{row['domain']}] not sent {row['job_id']}: {error}")
    print(f"Sent {sent} approved draft(s).")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Review-first daily job search and outreach agent")
    parser.add_argument("--demo", action="store_true",
                        help="sample jobs, no network, no LLM, no sending")
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("search", help="live search, drafts to review queue")
    subparsers.add_parser("demo", help="sample jobs, no network, no LLM, no sending")
    subparsers.add_parser("review", help="list and export the review queue")
    approve = subparsers.add_parser("approve", help="approve one queued draft")
    approve.add_argument("job_id")
    approve.add_argument("domain")
    reject = subparsers.add_parser("reject", help="reject one queued draft")
    reject.add_argument("job_id")
    reject.add_argument("domain")
    send = subparsers.add_parser("send-approved", help="send tracker-approved drafts only")
    send.add_argument("--job-id")
    send.add_argument("--domain")
    subparsers.add_parser("check-replies", help="poll Gmail for replies and alert")
    args = parser.parse_args(argv)
    try:
        if args.demo or args.command == "demo":
            return run_search(demo=True)
        if args.command == "review":
            return list_review()
        if args.command == "approve":
            init_db()
            approve_job(args.job_id, args.domain)
            print(f"Approved {args.job_id} [{args.domain}]. Nothing sent yet.")
            return 0
        if args.command == "reject":
            init_db()
            reject_job(args.job_id, args.domain)
            print(f"Rejected {args.job_id} [{args.domain}].")
            return 0
        if args.command == "send-approved":
            return send_approved(args.job_id, args.domain)
        if args.command == "check-replies":
            init_db()
            from reply_checker import check_replies
            check_replies()
            return 0
        return run_search(demo=False)
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
