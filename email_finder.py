"""Contact discovery (v2): only an address printed in the posting is sendable.
A guessed careers@ address is returned as a suggestion with sendable=False."""
import re
GENERIC_PREFIXES=["careers","hr","jobs","recruiting","talent"]
EMAIL_RE=re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
def extract_posting_email(text):
    for m in EMAIL_RE.findall(text or ""):
        if not m.lower().startswith(("noreply@","no-reply@","donotreply@")):
            return m
    return None
def guess_domain_from_company(company):
    if not company or company=="Unknown": return None
    name=re.sub(r"\b(pvt|private|ltd|limited|inc|llc|corp|company|technologies|solutions)\b","",company.lower())
    name=re.sub(r"[^a-z0-9]","",name)
    return f"{name}.com" if name else None
def find_candidate_email(company, description=""):
    posted=extract_posting_email(description)
    if posted:
        return {"email":posted,"confidence":"from_posting","sendable":True,
                "note":"Address printed in the posting; still review before sending."}
    domain=guess_domain_from_company(company)
    return {"email":f"careers@{domain}" if domain else None,
            "confidence":"guessed" if domain else "manual_needed",
            "sendable":False,"domain":domain,
            "note":"Unverified guess — confirm a real contact or use the apply link. Never auto-send."}
