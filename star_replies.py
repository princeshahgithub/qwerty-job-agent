"""Star inbox mail that comes back after a job application.

Covers two cases Cherry asked for on 2026-12-20:
1. Replies in the same thread as a sent application email
   (Gmail 'Job Applications' label).
2. New-thread mail from a company/portal Cherry applied to
   (e.g. an insiderOne employer message, which is not a thread reply).

Sign-in codes, OTPs, password resets and security alerts are never
starred. Prints JSON: {"starred": [message_ids newly starred]}
"""
import json, re, subprocess, sys
from pathlib import Path

CLI = "/opt/hatch/bin/hatch_gws_cli"
STATE = Path(__file__).resolve().parent / "data" / "starred_replies.json"
LABEL = "Label_1"  # Gmail 'Job Applications'
# Portals where applications are submitted on-site, not by email,
# so employer mail arrives as a brand-new thread.
PORTAL_DOMAINS = ["insiderone.in"]
PERSONAL_DOMAINS = {"gmail.com", "yahoo.com", "yahoo.in", "outlook.com",
                    "hotmail.com", "icloud.com", "proton.me"}
EXCLUDE_RE = re.compile(
    r"sign[- ]?in code|verification code|one[- ]time (code|password)|\botp\b|"
    r"password reset|security alert|verify your (email|account)|confirm your email",
    re.I)
# Automated senders only count when the mail is about the application.
APPLICATION_RE = re.compile(
    r"application|interview|shortlist|message|update|status|assessment|"
    r"offer|rejected|selected|next steps|hiring|recruit", re.I)
EMAIL_RE = re.compile(r"[\w.+-]+@([\w-]+\.[\w.-]+)")


def gmail(*args):
    out = subprocess.run([CLI, "gmail", *args], capture_output=True,
                         text=True, timeout=60)
    if out.returncode != 0:
        raise RuntimeError(out.stderr[:300])
    return json.loads(out.stdout)


def headers(message_id, names):
    msg = gmail("users", "messages", "get", "--params", json.dumps(
        {"userId": "me", "id": message_id, "format": "metadata",
         "metadataHeaders": names}))
    return {h["name"].lower(): h["value"]
            for h in msg.get("payload", {}).get("headers", [])}


def load_state():
    if STATE.exists():
        data = json.loads(STATE.read_text())
        if isinstance(data, list):  # earlier format: just seen ids
            return {"seen": data, "sent_domains": {}}
        return data
    return {"seen": [], "sent_domains": {}}


def main():
    state = load_state()
    seen = set(state.get("seen", []))
    sent_domains = state.get("sent_domains", {})

    # Company domains known from earlier polls (plus portals); newly
    # sent applications are learned below for the next poll.
    domains = set(PORTAL_DOMAINS)
    for ds in sent_domains.values():
        domains.update(ds)
    def list_msgs(params):
        return gmail("users", "messages", "list", "--params",
                     json.dumps(params)).get("messages", [])

    sent_msgs = list_msgs({"userId": "me", "labelIds": [LABEL],
                           "maxResults": 100})
    sent_ids = {m["id"] for m in sent_msgs}
    threads = {m["threadId"] for m in sent_msgs}

    # Learn recipient company domains from sent applications (cached,
    # so each sent mail is read once, not on every poll).
    for m in sent_msgs:
        if m["id"] not in sent_domains:
            h = headers(m["id"], ["To", "Cc"])
            found = {d.lower() for d in EMAIL_RE.findall(
                h.get("to", "") + " " + h.get("cc", ""))}
            sent_domains[m["id"]] = sorted(found - PERSONAL_DOMAINS)
            domains.update(sent_domains[m["id"]])
    query = "in:inbox newer_than:60d (" + " OR ".join(
        f"from:{d}" for d in sorted(domains)) + ")"

    candidates = {m["id"] for m in list_msgs(
        {"userId": "me", "labelIds": ["INBOX"], "maxResults": 50})
        if m["threadId"] in threads and m["id"] not in sent_ids}
    candidates.update(m["id"] for m in list_msgs(
        {"userId": "me", "q": query, "maxResults": 50})
        if m["id"] not in sent_ids)

    new = []
    for mid in sorted(candidates - seen):
        h = headers(mid, ["From", "Subject"])
        subject, sender = h.get("subject", ""), h.get("from", "")
        if EXCLUDE_RE.search(subject):
            seen.add(mid)  # never reconsider sign-in/security mail
            continue
        if re.search(r"no[- ]?reply|donotreply|notifications?@", sender, re.I) \
                and not APPLICATION_RE.search(subject):
            seen.add(mid)
            continue
        new.append(mid)

    if new:
        gmail("users", "messages", "batchModify", "--params",
              '{"userId":"me"}', "--json", json.dumps(
                  {"ids": new, "addLabelIds": ["STARRED", LABEL]}))
        seen.update(new)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(
        {"seen": sorted(seen), "sent_domains": sent_domains}))
    print(json.dumps({"starred": new}))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(json.dumps({"starred": [], "error": str(e)}))
        sys.exit(0)
