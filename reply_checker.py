import email as email_lib
import imaplib
import re
from email.header import decode_header

import requests

from config import ALERT_METHOD, GMAIL_ADDRESS, GMAIL_APP_PASSWORD, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
from tracker import get_unreplied_threads, mark_replied

AUTO_RESPONDER_PATTERNS = re.compile(
    r"(out of office|auto[- ]?reply|automatic reply|do not reply|no-reply)",
    re.IGNORECASE,
)


def send_telegram_alert(text):
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        print(f"[alert] (Telegram not configured) {text}")
        return True
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        response = requests.post(
            url, data={"chat_id": TELEGRAM_CHAT_ID, "text": text}, timeout=10
        )
        response.raise_for_status()
        return True
    except requests.RequestException as error:
        print(f"[alert] Telegram send failed: {error}")
        return False


def fire_alert(text):
    if ALERT_METHOD == "telegram":
        return send_telegram_alert(text)
    print(f"[alert] {text}")
    return True


def _decode(value):
    if not value:
        return ""
    parts = []
    for chunk, charset in decode_header(value):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(charset or "utf-8", errors="ignore"))
        else:
            parts.append(chunk)
    return "".join(parts)


def _body_snippet(message):
    if message.is_multipart():
        for part in message.walk():
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True)
                if payload:
                    return payload.decode(errors="ignore")[:200]
        return ""
    payload = message.get_payload(decode=True)
    return payload.decode(errors="ignore")[:200] if payload else ""


def check_replies(imap_factory=None):
    if not GMAIL_APP_PASSWORD or not GMAIL_ADDRESS:
        print("[reply_checker] Gmail credentials not set - skipping.")
        return 0
    threads = get_unreplied_threads()
    if not threads:
        print("[reply_checker] No pending threads to check.")
        return 0
    factory = imap_factory or (lambda: imaplib.IMAP4_SSL("imap.gmail.com"))
    imap = None
    found = 0
    try:
        imap = factory()
        imap.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
        imap.select("inbox")
        for row_id, domain, job_id, to_email, subject, message_id in threads:
            try:
                status, data = imap.search(None, f'(HEADER REFERENCES "{message_id}")')
                if status != "OK" or not data or not data[0]:
                    continue
                for number in data[0].split():
                    status, message_data = imap.fetch(number, "(RFC822)")
                    if status != "OK" or not message_data or not message_data[0]:
                        continue
                    message = email_lib.message_from_bytes(message_data[0][1])
                    reply_subject = _decode(message.get("Subject", ""))
                    snippet = _body_snippet(message)
                    if AUTO_RESPONDER_PATTERNS.search(reply_subject):
                        continue
                    if AUTO_RESPONDER_PATTERNS.search(snippet):
                        continue
                    alert = (
                        f"Reply received! [{domain}]\nFrom: {to_email}\n"
                        f"Re: {subject}\n\n{snippet.strip()}..."
                    )
                    if fire_alert(alert):
                        mark_replied(row_id)
                        found += 1
                    break
            except (imaplib.IMAP4.error, OSError) as error:
                print(f"[reply_checker] Thread check failed for {job_id}: {error}")
    except (imaplib.IMAP4.error, OSError) as error:
        print(f"[reply_checker] IMAP check failed: {error}")
    finally:
        if imap is not None:
            try:
                imap.logout()
            except (imaplib.IMAP4.error, OSError):
                pass
    return found


if __name__ == "__main__":
    check_replies()
