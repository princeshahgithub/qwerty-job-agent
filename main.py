"""Review-first pipeline (v2). Search -> rank -> draft -> YOU approve -> send.
Nothing is sent from this entry point while REVIEW_ONLY is True.
Usage: python main.py          # live search, drafts to review queue
       python main.py --demo   # sample jobs, no network, no LLM, no sending
       python main.py --target ai_engineer=20 --target cybersecurity=15
       python main.py --india-ai 20 --india-software 15 --india-cyber 15
Targets are user-defined at runtime; nothing is predefined in code.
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

def process_domain(domain, jobs, tailor, global_cap=None):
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
        if drafts_today(domain["id"]) >= cap or drafts_today() >= (GLOBAL_DAILY_EMAIL_CAP if global_cap is None else global_cap):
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


ALIASES={"ai":"ai_engineer","india-ai":"ai_engineer","software":"software_engineering",
 "india-software":"software_engineering","cyber":"cybersecurity","india-cyber":"cybersecurity",
 "ba":"business_analyst","qa":"qa_automation","bd":"business_development"}
def parse_targets(items):
    """Parse user-defined targets like ai_engineer=20. No predefined values."""
    out={}
    for item in items or []:
        if "=" not in item: raise ValueError(f"target must be name=number, got {item!r}")
        name,value=item.split("=",1); name=ALIASES.get(name.strip(),name.strip())
        n=int(value)
        if n<0: raise ValueError("target cannot be negative")
        out[name]=n
    return out
def apply_targets(domains, targets):
    """Return copies of domains with daily cap = user target; 0 pauses domain."""
    known={d["id"] for d in domains}; unknown=set(targets)-known
    if unknown: raise ValueError(f"unknown target domain(s): {', '.join(sorted(unknown))}; known: {', '.join(sorted(known))}")
    result=[]
    for d in domains:
        d=dict(d)
        if d["id"] in targets:
            d["daily_email_cap"]=targets[d["id"]]; d["active"]=targets[d["id"]]>0
        result.append(d)
    return result

def main():
    ap=argparse.ArgumentParser(description="Qwerty job agent. Targets are user-defined; pass --target name=number.")
    ap.add_argument("--demo",action="store_true")
    ap.add_argument("--target",action="append",default=[],metavar="NAME=N",help="user-defined daily target per domain, repeatable, e.g. --target ai_engineer=20")
    for flag,domain_id in [("--india-ai","ai_engineer"),("--india-software","software_engineering"),("--india-cyber","cybersecurity"),("--ba","business_analyst"),("--qa","qa_automation"),("--bd","business_development")]:
        ap.add_argument(flag,type=int,default=None,metavar="N",help=f"user-defined daily target for {domain_id}")
    ap.add_argument("--global-cap",type=int,default=None,metavar="N",help="user-defined global daily cap; default is sum of targets when targets are given")
    ap.add_argument("--region",action="append",default=[],metavar="NAME",help="region label for this run, repeatable (india, uk, us, dubai); recorded in output only")
    a=ap.parse_args()
    try:
        targets=parse_targets(a.target)
        for flag,domain_id in [("india_ai","ai_engineer"),("india_software","software_engineering"),("india_cyber","cybersecurity"),("ba","business_analyst"),("qa","qa_automation"),("bd","business_development")]:
            v=getattr(a,flag)
            if v is not None:
                if v<0: raise ValueError("target cannot be negative")
                targets[domain_id]=v
        domains=apply_targets(DOMAINS,targets)
    except ValueError as e:
        ap.error(str(e))
    global_cap=a.global_cap if a.global_cap is not None else (sum(targets.values()) if targets else None)
    if targets: print(f"User-defined targets: {targets} global_cap={global_cap} regions={a.region or ['default']}")
    init_db()
    if a.demo:
        jobs=json.loads((BASE_DIR/"sample_jobs.json").read_text())
        domain=dict(domains[0]); domain["daily_email_cap"]=targets.get(domain["id"],2)
        process_domain(domain, jobs, lambda job,d: fallback_draft(job), global_cap)
    else:
        from job_search import search_jobs_for_domain
        from resume_tailor import tailor_for_job
        for domain in [d for d in domains if d.get("active",True)]:
            try:
                jobs=search_jobs_for_domain(domain)
            except Exception as e:
                print(f"[{domain['id']}] search failed, continuing: {e}"); continue
            def _tailor(job, d):
                draft=tailor_for_job(job, str(BASE_DIR/d["resume_path"]), d["id"])
                if "Auto-draft fallback" in (draft.get("email_body") or ""):
                    return fallback_draft(job, d)
                return draft
            process_domain(domain, jobs, _tailor, global_cap)
    path,n=export_queue()
    print(f"\nReview queue: {n} item(s) -> {path}  (nothing sent)")

if __name__=="__main__": main()
