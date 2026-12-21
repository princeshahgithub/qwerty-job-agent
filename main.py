"""Review-first pipeline (v2). Search -> rank -> draft -> YOU approve -> send.
Nothing is sent from this entry point while REVIEW_ONLY is True.
Usage: python main.py          # live search, drafts to review queue
       python main.py --demo   # sample jobs, no network, no LLM, no sending
"""
import argparse, json, re, sys
from pathlib import Path
from config import DOMAINS, GLOBAL_DAILY_EMAIL_CAP, REVIEW_QUEUE_PATH
from tracker import init_db, upsert_job, set_status, save_draft, review_queue, drafts_today, get_job
from email_finder import find_candidate_email
from draft_templates import hr_email_draft

BASE_DIR=Path(__file__).resolve().parent
ELIGIBLE={"new","deferred_cap","failed","needs_contact"}

def score(job, domain):
    text=f"{job.get('title','')} {job.get('description','')}".lower()
    return sum(3 if kw.lower() in job.get("title","").lower() else 1
               for kw in domain["keywords"] if kw.lower() in text)

EXCLUDE_TITLE=("senior","sr.","lead","principal","staff","manager","director","head of","architect","tier iii","vp ","chief")
OK_LOCATION=("worldwide","india","asia","apac","anywhere","remote","global","")
def is_relevant(job, domain):
    title=(job.get("title","") or "").lower()
    if any(x in title for x in EXCLUDE_TITLE): return False
    terms=domain.get("match_terms") or domain.get("keywords",[])
    if terms and not any(t.lower() in title for t in terms): return False
    loc=(job.get("location","") or "").lower()
    if loc and not any(x in loc for x in OK_LOCATION): return False
    return True

CATEGORY_LABELS={
 "ai_engineer":"AI Engineer","software_engineering":"Software Engineering",
 "cybersecurity":"Cybersecurity","business_analyst":"Business Analyst",
 "qa_automation":"QA Automation","business_development":"Business Development"}

def fallback_draft(job, domain=None):
    """HR email draft in the exact format shown to Cherry for approval."""
    from config import SENDER_NAME
    return hr_email_draft(job, (domain or {}).get("id", ""), SENDER_NAME)

def process_domain(domain, jobs, tailor):
    ranked=sorted(jobs, key=lambda j: score(j,domain), reverse=True)
    cap=domain.get("daily_email_cap",5)
    made=0
    for job in ranked:
        if not is_relevant(job, domain):
            continue
        existing=get_job(job["job_id"])
        if existing and existing.get("domain") not in (None, domain["id"]):
            continue  # another category already owns this job; don't overwrite its draft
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
        label=CATEGORY_LABELS.get(r['domain'], r['domain'])
        guessed = (r['contact_confidence'] or '') == 'guessed'
        lines += [f"## [{r['status']}] {r['title']} @ {r['company']}",
                  f"- Category / Resume: {label} | Source: {r['source']} \u00b7 {r['url']}",
                  f"- Note: {r['status_reason'] or ''}",
                  f"\n**To:** {r['contact_email'] or 'none'} ({r['contact_confidence'] or 'n/a'}" + (", NOT sendable" if guessed else "") + ")",
                  f"**Subject:** {r['subject'] or ''}",
                  f"**Resume to attach:** {label} resume (PDF)\n",
                  f"{r['body'] or ''}\n",
                  "**Your options:** Approve & send \u00b7 Edit \u00b7 Reject\n"]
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
            def _tailor(job, d):
                draft=tailor_for_job(job, str(BASE_DIR/d["resume_path"]), d["id"])
                if "Auto-draft fallback" in (draft.get("email_body") or ""):
                    return fallback_draft(job, d)
                return draft
            process_domain(domain, jobs, _tailor)
    path,n=export_queue()
    print(f"\nReview queue: {n} item(s) -> {path}  (nothing sent)")

if __name__=="__main__": main()
