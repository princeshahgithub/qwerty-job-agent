import re

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
HIRING_PREFIXES = ("careers", "hr", "jobs", "recruiting", "talent", "apply", "hiring", "people")
BLOCKED_PREFIXES = (
    "noreply", "no-reply", "donotreply", "support", "privacy", "legal",
    "sales", "info", "contact", "admin", "webmaster", "abuse",
)


def extract_posting_email(text):
    candidates = []
    for match in EMAIL_RE.findall(text or ""):
        address = match.lower()
        prefix = address.split("@", 1)[0]
        if prefix.startswith(BLOCKED_PREFIXES):
            continue
        candidates.append(address)
    for address in candidates:
        if address.split("@", 1)[0].startswith(HIRING_PREFIXES):
            return address
    return None


def guess_domain_from_company(company):
    if not company or company == "Unknown":
        return None
    name = re.sub(r"\b(pvt|private|ltd|limited|inc|llc|corp|company)\b", "", company.lower())
    name = re.sub(r"[^a-z0-9]", "", name)
    return f"{name}.com" if name else None


def find_candidate_email(company, description=""):
    posted = extract_posting_email(description)
    if posted:
        return {
            "email": posted,
            "confidence": "from_posting",
            "sendable": True,
            "note": "Hiring address printed in the posting; still review before sending.",
        }
    if EMAIL_RE.search(description or ""):
        return {
            "email": None,
            "confidence": "manual_needed",
            "sendable": False,
            "domain": None,
            "note": "Posting contains only non-hiring addresses; confirm a real contact manually.",
        }
    domain = guess_domain_from_company(company)
    return {
        "email": f"careers@{domain}" if domain else None,
        "confidence": "guessed" if domain else "manual_needed",
        "sendable": False,
        "domain": domain,
        "note": "Unverified guess - confirm a real contact or use the apply link. Never auto-send.",
    }
