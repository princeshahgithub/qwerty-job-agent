import re
import smtplib
import uuid
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr

from config import (
    ALLOW_GUESSED_EMAILS,
    DOMAINS,
    GMAIL_ADDRESS,
    GMAIL_APP_PASSWORD,
    GLOBAL_DAILY_EMAIL_CAP,
    SENDER_NAME,
)
from tracker import emails_sent_today, get_job_draft, record_email_sent

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def validate_recipient(address):
    if not address or "\r" in address or "\n" in address or not EMAIL_RE.match(address):
        raise ValueError(f"Invalid recipient address: {address!r}")
    return address


def validate_subject(subject):
    if not subject or "\r" in subject or "\n" in subject:
        raise ValueError("Subject must be one non-empty line")
    if len(subject) > 200:
        raise ValueError("Subject is too long")
    return subject.strip()


def send_approved(job_id, domain_id, smtp_factory=None):
    row = get_job_draft(job_id, domain_id)
    if row is None:
        raise ValueError(f"Unknown job {job_id} in domain {domain_id}")
    if row["status"] != "approved":
        print("[email_sender] Refusing to send: draft is not approved in the tracker.")
        return None
    if row["contact_confidence"] == "guessed" and not ALLOW_GUESSED_EMAILS:
        print("[email_sender] Refusing to send to a guessed address.")
        return None
    if row["contact_confidence"] != "from_posting":
        print("[email_sender] Refusing to send: contact is not a verified posting address.")
        return None
    to_email = validate_recipient(row["contact_email"])
    subject = validate_subject(row["subject"])
    body = row["body"] or ""
    domain = next((item for item in DOMAINS if item["id"] == domain_id), {})
    domain_cap = domain.get("daily_email_cap", 5)
    if emails_sent_today() >= GLOBAL_DAILY_EMAIL_CAP:
        print(f"[email_sender] GLOBAL daily cap ({GLOBAL_DAILY_EMAIL_CAP}) reached - skipping send.")
        return None
    if emails_sent_today(domain_id) >= domain_cap:
        print(f"[email_sender] [{domain_id}] domain cap ({domain_cap}) reached - skipping send.")
        return None
    if not GMAIL_APP_PASSWORD or not GMAIL_ADDRESS:
        print("[email_sender] Gmail credentials not set - DRY RUN only, not sending.")
        print(f"  To: {to_email}\n  Subject: {subject}\n  Body:\n{body}\n")
        return None
    message = MIMEMultipart()
    message["From"] = formataddr((SENDER_NAME, GMAIL_ADDRESS))
    message["To"] = to_email
    message["Subject"] = subject
    message_id = f"<{uuid.uuid4()}@qwerty-job-agent>"
    message["Message-ID"] = message_id
    message.attach(MIMEText(body, "plain"))
    factory = smtp_factory or (lambda: smtplib.SMTP_SSL("smtp.gmail.com", 465))
    try:
        with factory() as server:
            server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
            server.sendmail(GMAIL_ADDRESS, to_email, message.as_string())
    except (smtplib.SMTPException, OSError) as error:
        print(f"[email_sender] Failed to send to {to_email}: {error}")
        return None
    record_email_sent(job_id, domain_id, to_email, subject, message_id)
    print(f"[email_sender] [{domain_id}] Sent to {to_email} - {subject}")
    return message_id
