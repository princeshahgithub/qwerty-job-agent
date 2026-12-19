"""Sends emails via Gmail SMTP using an App Password (not your real password).
Kept deliberately simple + rate-limited to protect your account's sending reputation.
"""

import smtplib
import uuid
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr

from config import GMAIL_ADDRESS, GMAIL_APP_PASSWORD, SENDER_NAME, GLOBAL_DAILY_EMAIL_CAP, REVIEW_ONLY, ALLOW_GUESSED_EMAILS
from tracker import emails_sent_today, record_email_sent


def send_email(to_email, subject, body, job_id, domain, confidence="from_posting", approved=False):
    if REVIEW_ONLY and not approved:
        print("[email_sender] REVIEW_ONLY: refusing to send without explicit approval."); return None
    if confidence == "guessed" and not ALLOW_GUESSED_EMAILS:
        print("[email_sender] Refusing to send to a guessed address."); return None
    domain_id = domain["id"]
    domain_cap = domain.get("daily_email_cap", 5)

    if emails_sent_today() >= GLOBAL_DAILY_EMAIL_CAP:
        print(f"[email_sender] GLOBAL daily cap ({GLOBAL_DAILY_EMAIL_CAP}) reached — skipping send.")
        return None
    if emails_sent_today(domain_id) >= domain_cap:
        print(f"[email_sender] [{domain_id}] domain cap ({domain_cap}) reached — skipping send.")
        return None

    if not GMAIL_APP_PASSWORD:
        print("[email_sender] No GMAIL_APP_PASSWORD set — DRY RUN only, not sending.")
        print(f"  To: {to_email}\n  Subject: {subject}\n  Body:\n{body}\n")
        return None

    msg = MIMEMultipart()
    msg["From"] = formataddr((SENDER_NAME, GMAIL_ADDRESS))
    msg["To"] = to_email
    msg["Subject"] = subject
    message_id = f"<{uuid.uuid4()}@job-agent>"
    msg["Message-ID"] = message_id
    msg.attach(MIMEText(body, "plain"))

    # TODO: attach tailored resume file here once resume generation (docx) is wired up
    # from email.mime.application import MIMEApplication
    # with open(resume_pdf_path, "rb") as f:
    #     part = MIMEApplication(f.read(), Name="resume.pdf")
    #     part['Content-Disposition'] = 'attachment; filename="resume.pdf"'
    #     msg.attach(part)

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
            server.sendmail(GMAIL_ADDRESS, to_email, msg.as_string())
    except smtplib.SMTPException as e:
        print(f"[email_sender] Failed to send to {to_email}: {e}")
        return None

    record_email_sent(job_id, domain_id, to_email, subject, message_id)
    print(f"[email_sender] [{domain_id}] Sent to {to_email} — {subject}")
    return message_id
