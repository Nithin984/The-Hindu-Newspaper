"""Offline final-download tests, with synthetic PDFs and a mocked Telegram send."""
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["AUTHORIZED_DOWNLOAD_AND_DELIVERY"] = "true"
import pre_download_check as app

PDF = b"%PDF-1.4\n%%EOF"
app.DOWNLOAD_WAIT_SECONDS = 3
sent = []
recorded = []
app.send_pdf = sent.append

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    ctx = browser.new_context(accept_downloads=True)
    def route(r):
        url = r.request.url
        if url.endswith("/test-paper.pdf"):
            r.fulfill(status=200, headers={"content-type":"application/pdf", "content-disposition":"attachment; filename=test.pdf"}, body=PDF)
        elif url.endswith("/invalid.pdf"):
            r.fulfill(status=200, headers={"content-type":"application/pdf", "content-disposition":"attachment; filename=invalid.pdf"}, body=b"not a PDF")
        elif url.endswith("/popup"):
            r.fulfill(status=200, content_type="text/html", body='<script>setTimeout(() => location.href="/test-paper.pdf", 200)</script>')
        else:
            r.fulfill(status=200, content_type="text/html", body="<title>Fixture</title>")
    ctx.route("https://www.indiags.com/**", route)
    page = ctx.new_page()
    page.goto("https://www.indiags.com/current-affairs-daily-quiz-english/test")
    def exercise(markup):
        sent.clear()
        recorded.clear()
        page.set_content(markup)
        control = app.one_control(page, app.LABELS["pdf"])
        assert control is not None
        result = app.click_and_deliver(page, control, lambda: recorded.append(True))
        assert result == app.DELIVERED
        assert sent == [PDF] and recorded == [True]
    exercise('<a href="/test-paper.pdf">Download PDF</a>')
    exercise('<button onclick="window.open(\'/popup\', \'_blank\')">Download PDF</button>')
    for tab in ctx.pages:
        if tab != page:
            tab.close()
    # First normal click is ignored; the second uses the same visible control.
    exercise('<button onclick="window.count=(window.count||0)+1; if(window.count===2) location.href=\'/test-paper.pdf\'">Download PDF</button>')
    assert page.evaluate("window.count") == 2
    sent.clear()
    recorded.clear()
    page.set_content('<a href="/invalid.pdf">Download PDF</a>')
    try:
        app.click_and_deliver(page, app.one_control(page, app.LABELS["pdf"]), lambda: recorded.append(True))
    except app.SafeError as e:
        assert "not a complete PDF" in str(e)
    else:
        raise AssertionError("Invalid file accepted")
    assert not sent and not recorded
    page.set_content('<button>Download PDF</button>')
    try:
        app.click_and_deliver(page, app.one_control(page, app.LABELS["pdf"]))
    except app.SafeError as e:
        assert "did not produce a browser file download" in str(e)
    else:
        raise AssertionError("Missing download accepted")
    assert not sent and not recorded
    browser.close()
print("PASS: same-tab and new-tab downloads, delayed retry, invalid PDF rejection and bounded failure.")
