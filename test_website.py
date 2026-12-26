"""Manual availability + Telegram test. No newspaper downloads."""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

LISTING = "https://www.indiags.com/epaper-pdf-download"
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
DATE = datetime.now(ZoneInfo("Asia/Kolkata")).date()

class SafeError(Exception):
    pass

class Node:
    def __init__(self, tag, parent=None):
        self.tag = tag
        self.parent = parent
        self.parts = []

    def text(self):
        return " ".join(part.text() if isinstance(part, Node) else part for part in self.parts)

class Tree(HTMLParser):
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.current = self.root
        self.nodes = []

    def handle_starttag(self, tag, attrs):
        node = Node(tag, self.current)
        self.current.parts.append(node)
        self.nodes.append(node)
        if tag not in self.VOID:
            self.current = node

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        node = self.current
        while node.parent:
            if node.tag == tag:
                self.current = node.parent
                return
            node = node.parent

    def handle_data(self, data):
        if self.current.tag not in ("script", "style"):
            self.current.parts.append(data)

def normalize(text):
    return " ".join(text.split())

def edition_date(html):
    tree = Tree()
    tree.feed(html)
    found = set()
    for node in tree.nodes:
        if normalize(node.text()).casefold() != "the hindu":
            continue
        node = node.parent
        for _ in range(6):
            if not node:
                break
            text = normalize(node.text())
            if len(text) <= 600 and re.search(r"\bRead\s+Now\b", text, re.I):
                dates = set(re.findall(r"\b\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}\b", text))
                if len(dates) == 1:
                    for fmt in ("%d %b %Y", "%d %B %Y"):
                        try:
                            found.add(datetime.strptime(next(iter(dates)), fmt).date())
                            break
                        except ValueError:
                            pass
                    break
            node = node.parent
    if len(found) > 1:
        raise SafeError("Multiple editions matched; manual review required.")
    return next(iter(found), None)

def fetch_listing():
    req = urllib.request.Request(LISTING, headers={"User-Agent": "NewspaperAvailabilityCheck/1.0", "Accept": "text/html"})
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            if not response.getheader("Content-Type", "").lower().startswith("text/html"):
                raise SafeError("IndiaGS returned an unexpected content type.")
            body = response.read(3_000_001)
            if len(body) > 3_000_000:
                raise SafeError("IndiaGS response exceeded the size limit.")
            return body.decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise SafeError(f"IndiaGS returned HTTP {exc.code}.") from None
    except (urllib.error.URLError, TimeoutError):
        raise SafeError("Could not reach IndiaGS.") from None

def telegram(method, payload=None):
    if not TOKEN:
        raise SafeError("TELEGRAM_BOT_TOKEN secret is missing.")
    url = "https://api.telegram.org/bot" + TOKEN + "/" + method
    request = urllib.request.Request(url, data=json.dumps(payload or {}).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            result = json.load(response)
    except urllib.error.HTTPError as exc:
        raise SafeError(f"Telegram {method} returned HTTP {exc.code}; check the bot and group permissions.") from None
    except (urllib.error.URLError, TimeoutError, ValueError):
        raise SafeError(f"Telegram {method} failed; check the bot and connection.") from None
    if not result.get("ok"):
        raise SafeError(f"Telegram {method} did not succeed.")
    return result["result"]

def group_id():
    if CHAT_ID:
        if not re.fullmatch(r"-\d+", CHAT_ID):
            raise SafeError("TELEGRAM_CHAT_ID must be a numeric group chat ID.")
        return CHAT_ID
    username = telegram("getMe")["username"].casefold()
    groups = set()
    for update in telegram("getUpdates", {"limit": 100, "timeout": 0, "allowed_updates": ["message"]}):
        message = update.get("message", {})
        chat = message.get("chat", {})
        if chat.get("type") not in ("group", "supergroup"):
            continue
        command = message.get("text", "").strip().split(maxsplit=1)
        if command and command[0].casefold() in ("/start", "/start@" + username):
            groups.add(str(chat["id"]))
    if len(groups) != 1:
        raise SafeError("Could not uniquely identify the intended group. Send /start@YourBotUsername in that group or configure TELEGRAM_CHAT_ID.")
    return groups.pop()

def main():
    chat = group_id()
    try:
        edition = edition_date(fetch_listing())
        if edition == DATE:
            status = "Today’s The Hindu edition is listed."
        elif edition:
            status = f"Today’s edition is not listed yet. Latest matched date: {edition.isoformat()}."
        else:
            status = "Today’s edition could not be found in the public listing; it may not be uploaded or the layout may have changed."
    except SafeError as exc:
        status = f"Availability check failed: {exc}"
    text = f"Manual test — {DATE.isoformat()} (IST)\n{status}\n{LISTING}\nNo newspaper PDF was downloaded. Group chat ID: {chat}"
    telegram("sendMessage", {"chat_id": chat, "text": text, "disable_web_page_preview": True})
    print("Telegram accepted the manual status message.")

if __name__ == "__main__":
    try:
        main()
    except SafeError as exc:
        print(f"Test failed: {exc}", file=sys.stderr)
        sys.exit(1)
