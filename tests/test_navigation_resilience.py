"""Offline browser regression fixture; no real site access or Telegram send."""
import contextlib
import os
import sys
import types
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["AUTHORIZED_DOWNLOAD_AND_DELIVERY"] = "true"
import pre_download_check as app

pdf = b"%PDF-1.4\n%%EOF"
sent = []
accepted = []
app.send_pdf = sent.append
date = app.DATE.strftime("%d %B %Y")

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(accept_downloads=True)
    def route(request):
        path = request.request.url.split("www.indiags.com", 1)[1]
        if path == "/test-paper.pdf":
            request.fulfill(status=200, headers={"content-type": "application/pdf", "content-disposition": "attachment; filename=test.pdf"}, body=pdf)
            return
        if path == "/":
            body = """<header><a href="/epaper-pdf-download" style="display:none">ePaper PDF Download</a></header><section style="margin-top:600px"><button onclick="location.href='/epaper-pdf-download'">ePaper PDF Download</button></section><div class="ad-overlay" style="position:fixed;inset:0;background:white"><button onclick="this.parentElement.remove()">×</button><a href="/ad">Buy now</a></div>"""
        elif path == "/epaper-pdf-download":
            body = f"""<article><h3>Other Newspaper</h3><p>{date}</p><button>Read Now</button></article><article><h3>The Hindu</h3><span>{date}</span><div><button onclick="location.href='/epaper/books/hindu'">Read Newspaper</button></div></article><div style="position:fixed;inset:0;background:white"><button onclick="this.parentElement.remove()">Dismiss advertisement</button></div>"""
        elif path == "/epaper/books/hindu":
            body = """<main><div><button onclick="location.href='/epaper/newsletter/hindu'">⬇ Download the Newspaper (Today)</button></div></main>"""
        elif path == "/epaper/newsletter/hindu":
            body = """<main><button onclick="location.href='/current-affairs-daily-quiz-english/test'">Unlock with Quiz — Continue</button></main>"""
        elif path == "/current-affairs-daily-quiz-english/test":
            body = """<main><a href="/test-paper.pdf">PDF Download Now ↓</a></main><div role="dialog" aria-label="Promotion" style="position:fixed;inset:0;background:white"><button onclick="this.parentElement.remove()">No thanks</button></div>"""
        else:
            raise RuntimeError(path)
        request.fulfill(status=200, content_type="text/html; charset=utf-8", body="<html><head><meta charset=utf-8><title>Fixture</title></head><body>" + body + "</body></html>")
    page.route("https://www.indiags.com/**", route)
    class BrowserProxy:
        def new_page(self, **kw): return page
        def close(self): pass
    class ChromiumProxy:
        def launch(self, **kw): return BrowserProxy()
    @contextlib.contextmanager
    def fixture():
        yield types.SimpleNamespace(chromium=ChromiumProxy())
    app.sync_playwright = fixture
    assert app.check(on_delivered=lambda: accepted.append(True)) == app.DELIVERED
    assert sent == [pdf] and accepted == [True]
    page.set_content('<div class="ad-overlay"><button onclick="this.parentElement.remove()">Close</button></div><button>Close</button>')
    assert app.close_interstitial(page)
    assert page.get_by_role("button", name="Close").count() == 1
    page.set_content('<button>Download PDF</button><a href="/ad">Download PDF</a>')
    assert app.one_control(page, app.LABELS["pdf"]) is None
    page.set_content('<header>' + date + '</header><article><h3>The Hindu</h3><span>25 Dec 2020</span><a href="/epaper/books/old">Read Now</a></article>')
    assert app.edition_control(page) is None
    page.set_content('<header>' + date + '</header><article><h3>The Hindu</h3><a href="/epaper/books/old">Read Now</a></article>')
    assert app.edition_control(page) is None
    page.set_content('<article><h3>The Hindu</h3><span>25 Dec 2020</span><span>' + date + '</span><a href="/epaper/books/old">Read Now</a></article>')
    assert app.edition_control(page) is None
    page.set_content('<article><h3>The Hindu</h3><span>' + date + '</span><a href="/epaper/books/today">Read Now</a></article>')
    assert app.edition_control(page) is not None
    page.set_content('<h1>Verify you are human</h1>')
    try:
        app.verify_page(page)
    except app.SafeError:
        pass
    else:
        raise AssertionError("verification page accepted")
    browser.close()
print("PASS: rearranged controls, ad and promotional popup dismissal, PDF upload callback, ambiguous buttons and stale dates, and verification stop.")
