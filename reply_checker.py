"""Polls your Gmail inbox for replies to threads this tool started, and fires
an alert (Telegram by default) when a genuine reply (not an auto-responder)
arrives. Run this daily too, separately from or after the main search+send job.
"""

import imaplib
import email as email_lib
import re

import requests

from config import (
    GMAIL_ADDRESS, GMAIL_APP_PASSWORD,
    ALERT_METHOD, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID,
)
from tracker import get_unreplied_threads, mark_replied

AUTO_RESPONDER_PATTERNS = re.compile(
    r"(out of office|auto[- ]?reply|automatic reply|do not reply|no-reply)",
    re.IGNORECASE,
)


def send_telegram_alert(text: str):
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        print(f"[alert] (Telegram not configured) {text}")
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": text}, timeout=10)
    except requests.RequestException as e:
        print(f"[alert] Telegram send failed: {e}")


def fire_alert(text: str):
    if ALERT_METHOD == "telegram":
        send_telegram_alert(text)
    else:
        print(f"[alert] {text}")


def check_replies():
    if not GMAIL_APP_PASSWORD:
        print("[reply_checker] No GMAIL_APP_PASSWORD set — skipping.")
        return

    threads = get_unreplied_threads()
    if not threads:
        print("[reply_checker] No pending threads to check.")
        return

    imap = imaplib.IMAP4_SSL("imap.gmail.com")
    imap.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
    imap.select("inbox")

    for row_id, domain, job_id, to_email, subject, message_id in threads:
        # Search for replies referencing our original Message-ID
        status, data = imap.search(None, f'(HEADER REFERENCES "{message_id}")')
        if status != "OK" or not data or not data[0]:
            continue

        msg_nums = data[0].split()
        for num in msg_nums:
            status, msg_data = imap.fetch(num, "(RFC822)")
            if status != "OK":
                continue
            msg = email_lib.message_from_bytes(msg_data[0][1])
            body_snippet = ""
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        body_snippet = part.get_payload(decode=True).decode(errors="ignore")[:200]
                        break
            else:
                body_snippet = msg.get_payload(decode=True).decode(errors="ignore")[:200]

            if AUTO_RESPONDER_PATTERNS.search(subject) or AUTO_RESPONDER_PATTERNS.search(body_snippet):
                continue  # skip auto-responders, don't count as a real reply

            mark_replied(row_id)
            fire_alert(
                f"📬 Reply received! [{domain}]\nFrom: {to_email}\nRe: {subject}\n\n"
                f"{body_snippet.strip()}..."
            )
            break

    imap.logout()
