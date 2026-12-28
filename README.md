# The Hindu newspaper → Telegram

**Project documentation:** [Technical and Operations Manual (v1.3)](docs/AUTOMATION.md) — architecture, schedule, configuration, recovery, test evidence and limitations.

The daily GitHub Actions workflow is scheduled at 7:37 AM India Standard Time (02:07 UTC), then 8:07 AM IST (02:37 UTC) and 8:37 AM IST (03:07 UTC) for conditional retries. The cron minutes are staggered away from the top of the hour to reduce schedule congestion. GitHub Actions does not guarantee scheduled start times. The workflow uses the same visible browser navigation and Telegram upload flow that was successfully tested on 2026-12-26.

## Daily automation

- At 7:37 AM IST, open the IndiaGS listing, verify today's edition, follow the visible newspaper links and countdown, click Download PDF, validate the downloaded file, and send it to the configured Telegram group.
- At 8:07 AM and 8:37 AM IST, check the saved delivery date and result. If an earlier run succeeded, skip browser installation, downloading and Telegram sending. If delivery is still unconfirmed for any reason (including today's edition missing, a download failure, invalid PDF, bot error, or workflow failure), attempt delivery again. GitHub creates the scheduled runs independently; a skipped run performs only the checkout and state check.
- If the 8:37 AM final retry cannot deliver, it attempts to send a short failure status to Telegram. There are no further automatic attempts that day.
- GitHub Actions schedules can be delayed or dropped during periods of high load. Off-hour cron minutes reduce, but cannot eliminate, that platform risk. The workflow is serialized, and the state is persisted on the main branch. A network interruption after Telegram accepts a file, or a failure to commit delivery state after acceptance, can still cause a duplicate on retry.
- Only the date, sent flag, and non-sensitive status are stored in the repository. The PDF is temporary and is not committed. The browser stops on site verification errors rather than bypassing them.

## Navigation resilience

The browser searches for visible, enabled links and buttons by their accessible labels rather than fixed positions or CSS classes. It rechecks controls after recognized advertisements or promotional overlays are dismissed through their normal close controls. It validates the edition date, refuses ambiguous controls, and stops safely if the site changes beyond the supported labels or encounters an access/verification screen. The offline browser regression fixture, `python3 tests/test_navigation_resilience.py`, uses a synthetic PDF and a mocked Telegram send. The final download step observes normal browser download events across new tabs and retries the original visible control once if no download is detected. Run `python3 tests/test_download_resilience.py` for the additional offline cases.

## Setup

The existing repository Actions secrets `TELEGRAM_BOT_TOKEN` (or the legacy spelling `TELEGRAM_BOT_TOCKEN`) and `TELEGRAM_CHAT_ID` are used. No secrets belong in the public source code.

The daily schedule is enabled directly on main. You can also run **Daily newspaper PDF to Telegram** manually; a successful earlier delivery that day is skipped. This automation is intended only for files authorized for download and sharing with the configured group.

## Manual tests

- **Manual website and Telegram test**: availability and Telegram status only.
- **IndiaGS navigation and PDF delivery test**: checks navigation up to the final button by default; selecting the authorization option downloads, validates, and sends a PDF. This manual diagnostic does not use daily duplicate protection, so repeating it can resend a file.
