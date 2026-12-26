# Newspaper availability → Telegram

This first stage is a **manual test only**. It checks the real public IndiaGS newspaper listing for today's edition of The Hindu, then sends the group a status message with the public listing link. No newspaper PDF is retrieved or redistributed. No schedule is enabled yet.

## Setup

1. Add your BotFather bot to the intended Telegram group and send `/start@YourBotUsername` in that group.
2. Open **Settings → Secrets and variables → Actions → New repository secret** in this repository.
3. Create `TELEGRAM_BOT_TOKEN` with the token from BotFather. Never place it in source code or chat.
4. Optionally create `TELEGRAM_CHAT_ID` with the intended group ID. Without it, the program finds exactly one recent group /start command; if none or more than one group matches, it stops without sending.
5. Open **Actions → Manual website and Telegram test → Run workflow**.
6. Check the group for a dated result and public listing link. The message includes the group ID so you can save it in the `TELEGRAM_CHAT_ID` secret for future tests.

The program uses Asia/Kolkata dates, recognizes an old edition as not yet available, and reports site or delivery errors. It makes one public listing request per run and does not attempt to defeat site controls. If Telegram is unavailable or the bot cannot post in the group, the failure appears only in the GitHub Actions log.

Actual newspaper retrieval and group redistribution must be authorized and separately verified before file delivery can be enabled. No tokens, chat IDs or newspaper files are stored in this public repository.

## Daily workflow (prepared, not activated)

The **Daily newspaper availability and authorized PDF** workflow is configured to check every 30 minutes, starting after 6 AM IST. It only accepts today's listing, reports changed failure reasons to the group without repeating identical notices all day, and records confirmed PDF delivery to avoid duplicates. GitHub schedules can be delayed and public repository schedules may be disabled after 60 days of inactivity. A failed state commit after successful delivery could cause a duplicate on retry.

To activate:

- Create an Actions secret `TELEGRAM_CHAT_ID` containing the group ID from the manual test message. The existing token secret works with either spelling, `TELEGRAM_BOT_TOKEN` or `TELEGRAM_BOT_TOCKEN`.
- If you have permission to redistribute the file, configure `AUTHORIZED_PDF_URL_TEMPLATE` as a direct HTTPS PDF source from an independently authorized provider, with `{date}` replaced by the edition date in ISO format. The provider must reliably supply the correct dated edition. IndiaGS's blocked download path and redirects are not used. Without this configured, the daily workflow can only send availability and failure/status messages.
- Create an Actions repository **variable** `ENABLE_DAILY_AUTOMATION` with value `true` to enable scheduled checks. Manual runs remain possible without this variable.

The only persistent delivery state committed to this public repository is today's date, sent flag, and non-sensitive status code. No PDF contents or chat credentials are committed. The source and PDF delivery path have not been live-tested.

## Manual browser download and delivery test

Open **Actions → IndiaGS navigation and PDF delivery test → Run workflow**. The default unchecked option tests navigation and stops at the final Download PDF button. If you have permission to download and share the newspaper with the configured Telegram group, select `authorized_download_and_delivery` to click the visible button, wait for an actual browser download, validate that the file is a complete PDF under the configured size limit, and upload it using the existing Telegram bot. The downloaded file is deleted from the runner and never committed to the repo. Site verification or unexpected navigation is not bypassed. If the button opens a viewer or a separate page instead of a browser download, the test reports that no download was detected; no hidden direct links are used. This manual test does not activate or change the existing scheduled authorized-source workflow. Repeated successful manual tests can deliver duplicate files. Live site behavior and Telegram file delivery still require testing.
