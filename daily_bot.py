"""Daily newspaper availability, authorized PDF delivery, and deduplicated alerts."""
import json
import os
import re
import sys
import uuid
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from test_website import LISTING, DATE, TOKEN, SafeError, edition_date, fetch_listing, telegram

STATE = Path("delivery-state.json")
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
PDF_TEMPLATE = os.environ.get("AUTHORIZED_PDF_URL_TEMPLATE", "").strip()
MAX_PDF = 49 * 1024 * 1024

def load_state():
    try:
        state = json.loads(STATE.read_text())
    except FileNotFoundError:
        state = {}
    except (ValueError, OSError):
        raise SafeError("Delivery state cannot be read; stopping to avoid duplicates.")
    if state.get("date") != DATE.isoformat():
        return {"date": DATE.isoformat(), "sent": False, "last_notice": ""}
    return state

def save_state(state):
    temp = STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(state, indent=2) + "\n")
    temp.replace(STATE)

def notify(state, key, message):
    if state.get("last_notice") == key:
        print("Same status already reported today; no duplicate message.")
        return
    telegram("sendMessage", {"chat_id": CHAT, "text": message, "disable_web_page_preview": True})
    state["last_notice"] = key
    save_state(state)
    print("Telegram status accepted.")

def allowed_source(url):
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host or parts.username or parts.password:
        raise SafeError("The authorized PDF source must be a direct HTTPS URL.")
    if host == "indiags.com" or host.endswith(".indiags.com"):
        raise SafeError("The IndiaGS download is not configured as an authorized direct file source.")
    return url

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise SafeError("The PDF source redirected; supply its authorized direct HTTPS URL.")

def get_pdf():
    if "{date}" not in PDF_TEMPLATE:
        raise SafeError("Authorized PDF URL template is missing or does not contain {date}.")
    url = allowed_source(PDF_TEMPLATE.replace("{date}", DATE.isoformat()))
    req = urllib.request.Request(url, headers={"Accept": "application/pdf", "User-Agent": "AuthorizedNewspaperDelivery/1.0"})
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=35) as response:
            if response.getheader("Content-Type", "").split(";")[0].lower() != "application/pdf":
                raise SafeError("The authorized source did not return a PDF.")
            body = response.read(MAX_PDF + 1)
    except urllib.error.HTTPError as exc:
        raise SafeError(f"Authorized PDF source returned HTTP {exc.code}.") from None
    except (urllib.error.URLError, TimeoutError):
        raise SafeError("Could not reach the authorized PDF source.") from None
    if len(body) > MAX_PDF:
        raise SafeError("PDF exceeds the configured Telegram file size limit.")
    if not body.startswith(b"%PDF-"):
        raise SafeError("The received file is not a valid PDF header.")
    return body

def send_pdf(data):
    boundary = "----" + uuid.uuid4().hex
    def field(name, value):
        return (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n").encode()
    title = f"The Hindu {DATE.isoformat()} (authorized source)"
    payload = field("chat_id", CHAT) + field("caption", title)
    payload += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"The_Hindu_{DATE.isoformat()}.pdf\"\r\nContent-Type: application/pdf\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request("https://api.telegram.org/bot" + TOKEN + "/sendDocument", data=payload, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            result = json.load(response)
    except urllib.error.HTTPError as exc:
        raise SafeError(f"Telegram PDF delivery returned HTTP {exc.code}.") from None
    except (urllib.error.URLError, TimeoutError, ValueError):
        raise SafeError("Telegram PDF delivery could not be verified.") from None
    if not result.get("ok"):
        raise SafeError("Telegram did not confirm PDF delivery.")

def main():
    if not TOKEN or not re.fullmatch(r"-\d+", CHAT):
        raise SafeError("Set TELEGRAM_BOT_TOKEN (or existing TOCKEN spelling) and TELEGRAM_CHAT_ID secrets before enabling this workflow.")
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and now.hour < 6:
        print("Waiting until 6 AM IST.")
        return
    state = load_state()
    if state.get("sent"):
        print("Today's PDF was already recorded as sent.")
        return
    heading = f"The Hindu — {DATE.isoformat()} (IST)"
    try:
        edition = edition_date(fetch_listing())
    except SafeError as exc:
        notify(state, "listing_error", f"{heading}\nListing check failed: {exc}\nWill retry in around 30 minutes. {LISTING}")
        return
    if edition != DATE:
        reason = f"Latest listed edition: {edition.isoformat()}." if edition else "Today's edition could not be found."
        notify(state, "not_today:" + str(edition), f"{heading}\n{reason}\nWill retry in around 30 minutes. {LISTING}")
        return
    if not PDF_TEMPLATE:
        notify(state, "source_missing", f"{heading}\nToday's edition is listed, but no authorized direct PDF source is configured. No PDF was downloaded.\n{LISTING}")
        return
    try:
        data = get_pdf()
    except SafeError as exc:
        notify(state, "pdf_error:" + str(exc), f"{heading}\nPDF retrieval failed: {exc}\nWill retry in around 30 minutes.")
        return
    try:
        send_pdf(data)
    except SafeError as exc:
        notify(state, "delivery_error:" + str(exc), f"{heading}\nPDF delivery failed: {exc}\nWill retry in around 30 minutes.")
        return
    state["sent"] = True
    state["last_notice"] = "sent"
    save_state(state)
    print("Telegram confirmed PDF delivery.")

if __name__ == "__main__":
    try:
        main()
    except SafeError as exc:
        print(f"Workflow stopped: {exc}", file=sys.stderr)
        sys.exit(1)
