"""Follow the visible UI and optionally deliver an authorized downloaded PDF."""
import os
from pathlib import Path
import re
import time
import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
from test_website import SafeError, LISTING, TOKEN, CHAT_ID, telegram
from daily_bot import MAX_PDF, send_pdf

DATE = datetime.now(ZoneInfo("Asia/Kolkata")).date()
HOME = "https://www.indiags.com/"
DELIVER = os.environ.get("AUTHORIZED_DOWNLOAD_AND_DELIVERY", "").lower() == "true"
DELIVERED = "Telegram confirmed PDF delivery."

def verify_page(page):
    url = urllib.parse.urlsplit(page.url)
    if url.scheme != "https" or url.hostname not in ("www.indiags.com", "indiags.com"):
        raise SafeError("Unexpected site or protocol; stopped.")
    title = page.title().lower()
    if any(s in title for s in ("access denied", "just a moment", "verify you are human", "attention required")):
        raise SafeError("Site verification or access denial encountered; stopped without bypass.")

def close_interstitial(page):
    for frame in page.frames:
        try:
            close = frame.get_by_role("button", name="Close ad", exact=True)
            if close.count() == 1 and close.is_visible():
                close.click(timeout=3000)
                return True
        except PlaywrightTimeout:
            continue
    return False

def advance(page, control, expected):
    """Use the visible navigation control; never click ads or use hidden links."""
    for attempt in range(2):
        verify_page(page)
        try:
            control.scroll_into_view_if_needed(timeout=8000)
            control.click(timeout=10000)
        except PlaywrightTimeout:
            if not close_interstitial(page):
                raise SafeError("Navigation control was unavailable.")
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            verify_page(page)
            if expected(urllib.parse.urlsplit(page.url).path):
                return
            if close_interstitial(page):
                page.wait_for_timeout(1200)
                if expected(urllib.parse.urlsplit(page.url).path):
                    verify_page(page)
                    return
                break
            page.wait_for_timeout(750)
        if attempt == 0 and control.count() == 1 and control.is_visible():
            continue
        break
    raise SafeError("Expected next page did not open; stopped.")

def click_and_deliver(page, ready, on_delivered=None):
    """Click the public download control and accept only a completed PDF download."""
    verify_page(page)
    ready.scroll_into_view_if_needed(timeout=8000)
    clicked = False
    try:
        with page.expect_download(timeout=45000) as pending:
            ready.click(timeout=10000)
            clicked = True
        download = pending.value
    except PlaywrightTimeout:
        detail = "The Download PDF button was clicked, but no browser file download was detected." if clicked else "The Download PDF button could not be clicked."
        raise SafeError(detail + " No file was sent.") from None
    try:
        if download.failure():
            raise SafeError("The browser reported a download failure. No file was sent.")
        path = Path(download.path())
        if path.stat().st_size > MAX_PDF:
            raise SafeError("Downloaded PDF exceeds the configured Telegram file size limit.")
        with path.open("rb") as pdf:
            data = pdf.read(MAX_PDF + 1)
        if len(data) > MAX_PDF or not data.startswith(b"%PDF-") or b"%%EOF" not in data[-4096:]:
            raise SafeError("Downloaded file is not a complete PDF within the configured limit.")
        send_pdf(data)
        if on_delivered is not None:
            on_delivered()
    finally:
        try:
            download.delete()
        except Exception:
            pass
    return DELIVERED

def check(on_delivered=None):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(accept_downloads=DELIVER)
            page.goto(HOME, wait_until="domcontentloaded", timeout=30000)
            verify_page(page)
            close_interstitial(page)
            advance(page, page.get_by_role("link", name="ePaper PDF Download", exact=True), lambda path: path == "/epaper-pdf-download")
            title = page.get_by_text("The Hindu", exact=True)
            try:
                title.first.wait_for(state="visible", timeout=10000)
            except PlaywrightTimeout:
                return "The Hindu entry is missing. No further navigation attempted."
            if title.count() != 1:
                raise SafeError("The Hindu entry is ambiguous; stopped.")
            card = title.locator("xpath=ancestor::*[.//a[normalize-space(.)='Read Now']][1]")
            card_text = card.inner_text(timeout=8000)
            date_text = f"{DATE.day} {DATE.strftime('%b %Y')}"
            if not re.search(r"\b0?" + re.escape(date_text) + r"\b", card_text):
                return "Today's edition is absent or dated differently. No further navigation attempted."
            advance(page, card.get_by_role("link", name="Read Now", exact=True), lambda path: path.startswith("/epaper/books/"))
            advance(page, page.get_by_role("link", name=re.compile("Download Newspaper", re.I)), lambda path: path.startswith("/epaper/newsletter/"))
            advance(page, page.get_by_role("link", name=re.compile("Unlock via Quiz", re.I)), lambda path: path.startswith("/current-affairs-daily-quiz-english/"))
            deadline = time.monotonic() + 65
            while time.monotonic() < deadline:
                verify_page(page)
                close_interstitial(page)
                ready = page.get_by_role("link", name=re.compile("Download PDF", re.I))
                if ready.count() == 1 and ready.is_visible():
                    if DELIVER:
                        return click_and_deliver(page, ready, on_delivered)
                    return "Download PDF button is visible after the countdown. Delivery authorization was not selected; no file was retrieved."
                page.wait_for_timeout(1000)
            raise SafeError("Download PDF button did not become visible before timeout.")
        finally:
            browser.close()

def main():
    if not TOKEN or not re.fullmatch(r"-\d+", CHAT_ID):
        raise SafeError("Telegram secrets are missing or invalid.")
    try:
        result = check()
    except (SafeError, PlaywrightTimeout) as exc:
        result = f"Browser check stopped: {exc if isinstance(exc, SafeError) else 'Page timed out.'}"
    except Exception:
        result = "Browser check stopped because navigation failed."
    print(result)
    if result != DELIVERED:
        telegram("sendMessage", {"chat_id": CHAT_ID, "text": f"IndiaGS navigation test — {DATE.isoformat()} (IST)\n{result}\n{LISTING}", "disable_web_page_preview": True})
        if DELIVER:
            raise SystemExit(1)

if __name__ == "__main__":
    main()
