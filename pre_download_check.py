"""Follow the visible UI and optionally deliver an authorized downloaded PDF."""
import os
from pathlib import Path
import re
import time
import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout, Error as PlaywrightError
from test_website import SafeError, LISTING, TOKEN, CHAT_ID, telegram
from daily_bot import MAX_PDF, send_pdf

DATE = datetime.now(ZoneInfo("Asia/Kolkata")).date()
HOME = "https://www.indiags.com/"
DELIVER = os.environ.get("AUTHORIZED_DOWNLOAD_AND_DELIVERY", "").lower() == "true"
DELIVERED = "Telegram confirmed PDF delivery."
DOWNLOAD_WAIT_SECONDS = 60
DOWNLOAD_ATTEMPTS = 2

# Match semantic labels, not fixed positions, classes, or button order.
LABELS = {
    "listing": re.compile(r"^\s*(?:e\s*paper\s+pdf\s+download|e\s*paper\s+downloads?|download\s+e\s*paper)\s*$", re.I),
    "read": re.compile(r"^\s*(?:read\s+now|read\s+newspaper|view\s+edition)\s*$", re.I),
    "newspaper": re.compile(r"\b(?:download\s+(?:the\s+)?newspaper|newspaper\s+download)\b", re.I),
    "quiz": re.compile(r"\b(?:unlock\s+(?:via|with|through)\s+(?:the\s+)?quiz|unlock\s+by\s+(?:taking\s+)?(?:the\s+)?quiz)\b", re.I),
    "pdf": re.compile(r"\b(?:download\s+(?:the\s+)?pdf|pdf\s+download)\b", re.I),
}
AD_CLOSE = re.compile(r"^\s*(?:(?:close|dismiss|skip)\s+(?:(?:this|the)\s+)?(?:ad|advertisement)|(?:ad|advertisement)\s+close)\s*$", re.I)
OVERLAY_CLOSE = re.compile(r"^\s*(?:close|dismiss|not\s+now|no\s+thanks|×|✕|✖|x)\s*$", re.I)
AD_SCOPES = (
    '[aria-label="Advertisement" i], [aria-label="Ad" i], [data-ad-overlay], '
    '[id*="ad-overlay" i], [class*="ad-overlay" i], '
    '[id*="ad-interstitial" i], [class*="ad-interstitial" i], '
    '[id*="ad-popup" i], [class*="ad-popup" i], '
    '[role="dialog"][aria-label*="advertisement" i], '
    '[role="dialog"][aria-label*="newsletter" i], '
    '[role="dialog"][aria-label*="promotion" i]'
)
BLOCKED = re.compile(r"^\s*(?:verify (?:that )?you are human|checking your browser|access denied|security verification|captcha)\s*[.!]?\s*$", re.I)

def visible_controls(scope, label):
    """Return visible, enabled links/buttons; ignore hidden responsive duplicates."""
    found = []
    for role in ("button", "link"):
        matches = scope.get_by_role(role, name=label)
        for item in matches.all():
            try:
                if item.is_visible() and item.is_enabled(timeout=1000):
                    found.append(item)
            except PlaywrightError:
                continue
    return found

def one_control(scope, label):
    controls = visible_controls(scope, label)
    return controls[0] if len(controls) == 1 else None

def verify_page(page):
    url = urllib.parse.urlsplit(page.url)
    if url.scheme != "https" or url.hostname not in ("www.indiags.com", "indiags.com"):
        raise SafeError("Unexpected site or protocol; stopped.")
    title = page.title().lower()
    if any(s in title for s in ("access denied", "just a moment", "verify you are human", "attention required")):
        raise SafeError("Site verification or access denial encountered; stopped without bypass.")
    if any(x.is_visible() for x in page.get_by_role("heading", name=BLOCKED).all()):
        raise SafeError("Site verification or access denial encountered; stopped without bypass.")

def close_interstitial(page):
    """Dismiss explicit ad close controls, or generic close controls inside known overlays only."""
    for frame in page.frames:
        try:
            close = one_control(frame, AD_CLOSE)
            if close is not None:
                close.click(timeout=2500)
                print("Dismissed an advertisement using its labeled close control.")
                return True
            for overlay in frame.locator(AD_SCOPES).all():
                if not overlay.is_visible():
                    continue
                close = one_control(overlay, OVERLAY_CLOSE)
                if close is not None:
                    close.click(timeout=2500)
                    print("Dismissed a recognized overlay.")
                    return True
        except PlaywrightError:
            continue
    return False

def dismiss_overlays(page):
    for _ in range(3):
        verify_page(page)
        if not close_interstitial(page):
            break
        page.wait_for_timeout(250)

def wait_for_control(page, resolve, timeout=15):
    """Re-resolve after layout changes and overlays instead of caching an element."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        verify_page(page)
        dismiss_overlays(page)
        control = resolve()
        if control is not None:
            return control
        page.wait_for_timeout(500)
    return None

def advance(page, resolve, expected, label):
    for _ in range(3):
        verify_page(page)
        if expected(urllib.parse.urlsplit(page.url).path.rstrip("/")):
            return
        control = wait_for_control(page, resolve)
        if control is None:
            raise SafeError(f"{label} was missing, ambiguous or unavailable.")
        try:
            control.scroll_into_view_if_needed(timeout=8000)
            control.click(timeout=10000)
        except PlaywrightTimeout:
            dismiss_overlays(page)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            verify_page(page)
            if expected(urllib.parse.urlsplit(page.url).path.rstrip("/")):
                return
            if close_interstitial(page):
                page.wait_for_timeout(500)
                if expected(urllib.parse.urlsplit(page.url).path.rstrip("/")):
                    verify_page(page)
                    return
            page.wait_for_timeout(600)
    raise SafeError(f"{label} did not open the expected page.")

def edition_control(page):
    """Find today's Read Now control within the closest matching newspaper card."""
    title_pattern = re.compile(r"^\s*The\s+Hindu\s*$", re.I)
    month = re.escape(DATE.strftime("%b"))
    month_full = re.escape(DATE.strftime("%B"))
    date_pattern = re.compile(
        rf"(?:0?{DATE.day}\s+(?:{month}|{month_full})\s+{DATE.year}"
        rf"|0?{DATE.day}[/.-]0?{DATE.month}[/.-]{DATE.year}|{DATE.isoformat()})", re.I
    )
    # Adjacent inline HTML elements can concatenate "2026Read Now".
    # Match whole numeric dates without requiring whitespace after the year.
    any_date = re.compile(r"(?<!\d)(?:\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|\d{1,2}[/.-]\d{1,2}[/.-]\d{4})(?!\d)")
    candidates = []
    for title in page.get_by_text(title_pattern).all():
        if not title.is_visible():
            continue
        card = title
        for _ in range(7):
            card = card.locator("xpath=..")
            try:
                tag = card.evaluate("(node) => node.tagName.toLowerCase()", timeout=1500)
                if tag in ("html", "body", "main", "header", "footer", "nav"):
                    break  # A page-level date does not identify a newspaper edition.
                controls = visible_controls(card, LABELS["read"])
                if len(controls) > 1:
                    break
                if len(controls) == 1:
                    card_text = card.inner_text(timeout=1500)
                    if len(card_text) > 800:
                        break
                    dates = any_date.findall(card_text)
                    if dates:
                        if all(date_pattern.fullmatch(date) for date in dates):
                            candidates.append(controls[0])
                        break  # Reject stale/mixed dates; never borrow a different date.
                    if tag in ("article", "li", "tr") or card.get_attribute("role") == "article":
                        break
            except PlaywrightError:
                break
    return candidates[0] if len(candidates) == 1 else None

def click_and_deliver(page, ready, on_delivered=None):
    """Observe the visible download action across its browser tabs and retry safely."""
    context = page.context
    source_url = page.url
    downloads = []
    watched = []

    def on_download(download):
        downloads.append(download)
        print("Browser reported a file download.")

    def watch(tab):
        watched.append(tab)
        tab.on("download", on_download)

    # Register before the click. A normal download may originate in a new tab.
    watch(page)
    context.on("page", watch)
    try:
        for attempt in range(1, DOWNLOAD_ATTEMPTS + 1):
            if downloads:
                break
            if page.is_closed() or page.url != source_url:
                raise SafeError("The download page changed without producing a file. No file was sent.")
            verify_page(page)
            dismiss_overlays(page)
            ready = wait_for_control(page, lambda: one_control(page, LABELS["pdf"]), timeout=8)
            if downloads:
                break
            if ready is None:
                raise SafeError("The Download PDF button was missing or ambiguous. No file was sent.")
            try:
                ready.scroll_into_view_if_needed(timeout=8000)
                print(f"Clicking the visible Download PDF control (attempt {attempt}/{DOWNLOAD_ATTEMPTS}).")
                ready.click(timeout=10000)
            except PlaywrightTimeout:
                # The click might already have initiated a download; wait for the event.
                print("The click timed out; checking whether a browser download started.")
            deadline = time.monotonic() + DOWNLOAD_WAIT_SECONDS
            while not downloads and time.monotonic() < deadline:
                open_tabs = [tab for tab in context.pages if not tab.is_closed()]
                if not open_tabs:
                    raise SafeError("The browser closed before a file download was detected.")
                try:
                    (page if not page.is_closed() else open_tabs[0]).wait_for_timeout(250)
                except PlaywrightError:
                    # A popup may close or a navigation may move the active tab.
                    continue
            if downloads:
                break
            if attempt < DOWNLOAD_ATTEMPTS:
                print("No download event detected; rechecking the original visible control and recognized overlays before retrying.")
        if not downloads:
            raise SafeError("The visible Download PDF control did not produce a browser file download after the bounded retry. No file was sent.")
        if len(downloads) != 1:
            raise SafeError("Multiple file downloads were detected; delivery is ambiguous. No file was sent.")
        download = downloads[0]
        if download.failure():
            raise SafeError("The browser reported a download failure. No file was sent.")
        path = Path(download.path())
        if path.stat().st_size > MAX_PDF:
            raise SafeError("Downloaded PDF exceeds the configured Telegram file size limit.")
        with path.open("rb") as pdf:
            data = pdf.read(MAX_PDF + 1)
        if len(data) > MAX_PDF or not data.startswith(b"%PDF-") or b"%%EOF" not in data[-4096:]:
            raise SafeError("Downloaded file is not a complete PDF within the configured limit.")
        print("Completed PDF passed file validation; uploading to Telegram.")
        send_pdf(data)
        if on_delivered is not None:
            on_delivered()
        return DELIVERED
    finally:
        context.remove_listener("page", watch)
        for tab in watched:
            try:
                tab.remove_listener("download", on_download)
            except PlaywrightError:
                pass
        for download in downloads:
            try:
                download.delete()
            except Exception:
                pass

def check(on_delivered=None):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(accept_downloads=DELIVER)
            print("Opening the source website.")
            page.goto(HOME, wait_until="domcontentloaded", timeout=30000)
            verify_page(page)
            dismiss_overlays(page)
            advance(page, lambda: one_control(page, LABELS["listing"]), lambda path: path == "/epaper-pdf-download", "ePaper PDF Download")
            print("Newspaper listing opened; checking today’s edition.")
            if wait_for_control(page, lambda: edition_control(page), timeout=15) is None:
                return "Today's The Hindu edition was missing, dated differently, or ambiguous. No download attempted."
            advance(page, lambda: edition_control(page), lambda path: path.startswith("/epaper/books/"), "Read Now")
            print("Today’s edition opened; locating Download Newspaper.")
            advance(page, lambda: one_control(page, LABELS["newspaper"]), lambda path: path.startswith("/epaper/newsletter/"), "Download Newspaper")
            print("Newspaper download page opened; locating the normal quiz link.")
            advance(page, lambda: one_control(page, LABELS["quiz"]), lambda path: path.startswith("/current-affairs-daily-quiz-english/"), "Unlock via Quiz")
            print("Quiz page opened; waiting for the visible Download PDF control.")
            ready = wait_for_control(page, lambda: one_control(page, LABELS["pdf"]), timeout=65)
            if ready is not None:
                if DELIVER:
                    return click_and_deliver(page, ready, on_delivered)
                return "Download PDF button is visible after the countdown. Delivery authorization was not selected; no file was retrieved."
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
