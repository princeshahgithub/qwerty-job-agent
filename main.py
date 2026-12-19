"""Review-first pipeline (v2). Search -> rank -> draft -> YOU approve -> send.
Nothing is sent from this entry point while REVIEW_ONLY is True.
Usage: python main.py          # live search, drafts to review queue
       python main.py --demo   # sample jobs, no network, no LLM, no sending
"""
import argparse, json, re, sys
from pathlib import Path
from config import DOMAINS, GLOBAL_DAILY_EMAIL_CAP, REVIEW_QUEUE_PATH
from tracker import init_db, upsert_job, set_status, save_draft, review_queue, drafts_today
from email_finder import find_candidate_email

BASE_DIR=Path(__file__).resolve().parent
ELIGIBLE={"new","deferred_cap","failed","needs_contact"}

def score(job, domain):
    text=f"{job.get('title','')} {job.get('description','')}".lower()
    return sum(3 if kw.lower() in job.get("title","").lower() else 1
               for kw in domain["keywords"] if kw.lower() in text)

def fallback_draft(job):
    return {"tailored_summary":"","matched_keywords":[],
      "email_subject":f"Application for {job.get('title','')} at {job.get('company','')}",
      "email_body":f"Hi,\n\nI'd like to be considered for the {job.get('title','')} role at {job.get('company','')}.\n\n[Review and personalise before sending.]"}

def process_domain(domain, jobs, tailor):
    ranked=sorted(jobs, key=lambda j: score(j,domain), reverse=True)
    cap=domain.get("daily_email_cap",5)
    made=0
    for job in ranked:
        status=upsert_job(job, domain["id"])
        if status not in ELIGIBLE:
            print(f"[{domain['id']}] skip ({status}): {job.get('title')}"); continue
        # Cap BEFORE any LLM call, counting drafts already queued today.
        if drafts_today(domain["id"]) >= cap or drafts_today() >= GLOBAL_DAILY_EMAIL_CAP:
            set_status(job["job_id"],"deferred_cap","daily draft cap reached; retry tomorrow")
            print(f"[{domain['id']}] deferred (cap): {job.get('title')}"); continue
        try:
            contact=find_candidate_email(job.get("company",""), job.get("description",""))
            draft=tailor(job, domain)
            save_draft(job["job_id"], domain["id"], contact, draft)
            made+=1
            if contact["sendable"]:
                set_status(job["job_id"],"queued_review","draft ready for your approval")
            else:
                set_status(job["job_id"],"needs_contact",contact["note"])
            print(f"[{domain['id']}] queued ({contact['confidence']}): {job.get('title')} @ {job.get('company')}")
        except Exception as e:  # one bad job must not kill the run
            set_status(job["job_id"],"failed",f"{type(e).__name__}: {e}")
            print(f"[{domain['id']}] failed (will retry): {job.get('title')} — {e}")
    return made

def export_queue():
    rows=review_queue(); out=BASE_DIR/REVIEW_QUEUE_PATH
    out.parent.mkdir(parents=True,exist_ok=True)
    lines=["# Review queue\n","Nothing here has been sent. Approve/edit each draft, verify the contact, then send manually or via an approved send step.\n"]
    for r in rows:
        lines += [f"## [{r['status']}] {r['title']} @ {r['company']}",
                  f"- Domain: {r['domain']} · Source: {r['source']} · {r['url']}",
                  f"- Contact: {r['contact_email'] or 'none'} ({r['contact_confidence'] or 'n/a'})",
                  f"- Note: {r['status_reason'] or ''}",
                  f"- Tailored summary: {r['tailored_summary'] or '(none)'}",
                  f"- Matched keywords: {r['matched_keywords'] or '[]'}",
                  f"\n**Subject:** {r['subject'] or ''}\n\n{r['body'] or ''}\n"]
    out.write_text("\n".join(lines),encoding="utf-8")
    (out.with_suffix(".json")).write_text(json.dumps(rows,indent=2),encoding="utf-8")
    return out, len(rows)

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--demo",action="store_true"); a=ap.parse_args()
    init_db()
    if a.demo:
        jobs=json.loads((BASE_DIR/"sample_jobs.json").read_text())
        domain=dict(DOMAINS[0]); domain["daily_email_cap"]=2
        process_domain(domain, jobs, lambda job,d: fallback_draft(job))
    else:
        from job_search import search_jobs_for_domain
        from resume_tailor import tailor_for_job
        for domain in [d for d in DOMAINS if d.get("active",True)]:
            try:
                jobs=search_jobs_for_domain(domain)
            except Exception as e:
                print(f"[{domain['id']}] search failed, continuing: {e}"); continue
            process_domain(domain, jobs,
                lambda job,d: tailor_for_job(job, str(BASE_DIR/d["resume_path"])))
    path,n=export_queue()
    print(f"\nReview queue: {n} item(s) -> {path}  (nothing sent)")

if __name__=="__main__": main()
