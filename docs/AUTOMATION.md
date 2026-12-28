# Newspaper PDF Delivery Automation — Technical and Operations Manual

## Document control

| Field | Value |
| --- | --- |
| Document ID | HN-AUTO-OPS-001 |
| Revision | 1.3 |
| Date | 28 December 2026 (IST) |
| Repository | [Nithin984/The-Hindu-Newspaper](https://github.com/Nithin984/The-Hindu-Newspaper) |
| Production branch | `main` |
| Navigation implementation baseline | [08bab10](https://github.com/Nithin984/The-Hindu-Newspaper/commit/08bab10db80a34a7d49e22ea3d0c8a2ab6d0a214) |
| Intended audience | Repository owner, operator and future maintainer |

This manual is the project's operational reference. It describes the deployed automation, not an official publication or endorsement by The Hindu, IndiaGS, Telegram or GitHub. Obtain and maintain authorization to download and distribute the PDF to the configured recipients.

## 1. Purpose and scope

The project automatically checks the IndiaGS website for the current day's The Hindu edition, follows its visible download workflow, and delivers an authorized PDF as a document to the configured Telegram group. The automation is hosted by GitHub Actions and does not require the operator's personal phone or computer to remain switched on. It uses the existing Telegram bot and repository secrets; it does not require a new bot.

The production workflow includes a scheduled first attempt, two conditional retry attempts, state-based duplicate prevention, visible-control navigation, ad and promotional-overlay dismissal, and basic file validation. It does not attempt to bypass website verification or access restrictions.

## 2. Daily operating schedule

All dates and operating times use India Standard Time (Asia/Kolkata, UTC+05:30).

| Event | IST | UTC / cron | Behavior |
| --- | --- | --- | --- |
| Primary delivery | 07:37 every day | `7 2 * * *` | Run if today's delivery is not recorded. |
| First conditional retry | 08:07 every day | `37 2 * * *` | Recheck persisted state; skip if already sent, otherwise retry. |
| Final conditional retry | 08:37 every day | `7 3 * * *` | Recheck persisted state; skip if already sent, otherwise retry. |
| After unsuccessful final retry | After the retry finishes | Not a separate cron | Attempt one failure-status message to the group; no further automatic attempt. |
| Manual execution | Operator initiated | `workflow_dispatch` | Use the daily workflow and its same-date duplicate guard. |

Each scheduled trigger is independent; it does not depend on an earlier workflow marking a particular failure reason. After confirmed delivery, each later run checks state and skips browser installation, downloading, sending and state updates. A missing current edition, site error, browser failure, download failure, invalid file, Telegram error or other unconfirmed result leaves the delivery eligible for retry. GitHub documents that scheduled workflows can be delayed or dropped during high load, especially near the start of an hour. These triggers are staggered to off-hour minutes to reduce that risk, but they do not guarantee that GitHub will queue a run. The displayed times are nominal trigger times, not guaranteed receipt times. Production runs are serialized with the `daily-newspaper-delivery` concurrency group and are not intentionally canceled by the next run. The production job has a 12-minute timeout.

## 3. Architecture and processing flow

```mermaid
flowchart TD
    A["GitHub Actions trigger: 07:37 / 08:07 / 08:37 / manual"] --> B["Read daily delivery state (IST)"]
    B --> C{"Today's PDF already confirmed?"}
    C -- Yes --> D["Skip download and Telegram upload"]
    C -- No --> E["Launch headless Chromium using Playwright"]
    E --> F["Find today's newspaper via visible site controls"]
    F --> G{"Expected controls and today's edition found?"}
    G -- No --> K["Record or report unconfirmed delivery"]
    G -- Yes --> H["Download and validate temporary PDF"]
    H --> I{"Telegram confirms sendDocument?"}
    I -- No --> K
    I -- Yes --> J["Record sent=true; persist to main"]
    K --> L{"08:37 scheduled attempt?"}
    L -- No --> M["Wait for next scheduled retry"]
    L -- Yes --> N["Attempt final failure notice"]
```

The diagram summarizes normal application execution; infrastructure errors may prevent state persistence or notifications.

### 3.1 Main components

| Component | Responsibility |
| --- | --- |
| [`.github/workflows/daily-newspaper.yml`](../.github/workflows/daily-newspaper.yml) | Cron and manual triggers; checkout of main; skip guard; browser installation; delivery execution; Git state persistence. |
| [`scheduled_delivery.py`](../scheduled_delivery.py) | Production orchestration; checks delivery mode and secrets; handles failure outcomes; records delivery; attempts final retry notification. |
| [`pre_download_check.py`](../pre_download_check.py) | Headless browser navigation, visible controls, edition validation, overlay handling, bounded waits and temporary PDF retrieval. |
| [`daily_bot.py`](../daily_bot.py) | Shared state loading/saving and Telegram multipart document upload. Also contains a separate optional direct-source implementation; that is not the production browser workflow. |
| [`test_website.py`](../test_website.py) | Listing-only diagnostics, Telegram API utilities and shared configuration. |
| [`delivery-state.json`](../delivery-state.json) | Date-specific non-sensitive delivery bookkeeping, tracked on main. |
| [`tests/test_navigation_resilience.py`](../tests/test_navigation_resilience.py) | Offline browser regression fixture using synthetic PDF bytes and a mocked Telegram send. |
| [`tests/test_download_resilience.py`](../tests/test_download_resilience.py) | Offline regression tests for normal/new-tab downloads, missed-click retry, invalid PDF rejection and bounded failure. |

Production runs on Ubuntu-hosted GitHub Actions with Python and Playwright (`>=1.50,<2`), installing Chromium and its dependencies only when a delivery is needed. The built-in Telegram API method `sendDocument` is used over HTTPS.

## 4. Browser workflow

1. Open the IndiaGS home page over HTTPS.
2. Find the visible **ePaper PDF Download** control.
3. On the listing, locate the **The Hindu** entry. Match today's IST date within the same newspaper card, then select its **Read Now** or recognized equivalent.
4. On the edition page, find the **Download Newspaper** control.
5. Continue using the site's visible **Unlock via Quiz** control (or a recognized label variant).
6. Wait for the countdown-controlled **Download PDF** control to become visible, with a bounded wait of up to 65 seconds.
7. In authorized-delivery mode, click the visible download control and wait for a normal browser file-download event, including one from a newly opened tab. If no event appears within 60 seconds, recheck the original trusted page, dismiss recognized overlays, and retry the same visible control once. Stop if the original page has changed, controls are ambiguous, or the bounded retry produces no file. Stage logs identify the navigation and download steps.
8. Validate the completed file and upload it to the configured Telegram group. Only confirmed delivery is recorded as sent.

Navigation checks the expected page path and allowed HTTPS host. It stops on detected security verification, access denial, or unexpected navigation rather than attempting a bypass.

### 4.1 Resilience to website changes

The browser identifies visible, enabled links and buttons by accessible names instead of fixed screen positions, coordinates or button order. It scrolls controls into view and resolves them again when needed. Hidden responsive-layout duplicates are ignored. It accepts documented wording variants, such as Read Newspaper, View Edition, Download the Newspaper, Unlock with Quiz, and PDF Download, while requiring an unambiguous match.

Recognized advertisements and promotional overlays can be dismissed via their normal labeled close controls. Generic Close, Dismiss, No thanks and close-icon controls are used only within recognized overlay contexts. The browser looks for such controls in frames as well as the main page. It does not arbitrarily click unknown controls, ad links, or verification challenges.

The edition check rejects missing, stale or mixed dates, multiple matching newspaper cards, page-header dates that are not tied to the edition, and ambiguous Read Now controls. Major changes to page structure, unsupported wording or overlay markup may still require maintenance.

### 4.2 File validation and delivery confirmation

Before upload, the browser checks that the download completed without an error; the file is at most 49 MiB (51,380,224 bytes); the header begins with `%PDF-`; and an `%%EOF` marker occurs near the end of the file. These are basic completeness checks, not full PDF parsing, proof of page contents, malware scanning, or independent validation of the publisher's edition inside the PDF. The date check is performed on the website listing.

The uploaded filename is `The_Hindu_YYYY-MM-DD.pdf` and the date is IST. The browser treats a positive Telegram API response as confirmation and invokes the delivery-state callback. Temporary download data is cleaned up; PDF bytes are not committed to Git. A positive API response confirms Telegram accepted the document, not that every group member downloaded or read it.

## 5. Configuration and security

### 5.1 Prerequisites

- Repository access with GitHub Actions enabled and permission for the production workflow to write its state to main.
- The existing Telegram bot must be a member of the correct group or supergroup and have permission to send documents.
- Authorization for the intended PDF download and distribution.
- Network availability to the source website, GitHub Actions, and Telegram API.

### 5.2 Required GitHub Actions secrets

Navigate to repository **Settings → Secrets and variables → Actions**. Create or update repository secrets as needed. Do not include actual credential values in code, this manual, screenshots, commit messages, or logs.

| Secret | Purpose | Requirement |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | Existing bot authentication token | Preferred secret name. |
| `TELEGRAM_BOT_TOCKEN` | Legacy spelling of bot token | Supported as a fallback; use only if the preferred name is absent. |
| `TELEGRAM_CHAT_ID` | Destination group chat ID | Required for production; a negative numeric identifier. |

The production workflow sets `AUTHORIZED_DOWNLOAD_AND_DELIVERY=true` internally, reflecting the project's authorized delivery configuration. It passes the schedule expression through `SCHEDULE_CRON` to identify the final retry. No direct-PDF URL template or hard-coded bot credentials are needed for the production browser path.

If the token is exposed, revoke or regenerate it through the bot's official administration method, update the secret, and verify connectivity. Restrict repository write access: changes to the workflows and scripts can affect the bot and its destination. Do not alter authorization mode to access or redistribute material without permission.

## 6. State management and duplicate protection

The production workflow first checks `delivery-state.json`. The state records an IST date, a boolean sent flag, and a status; for example, this illustrative object shows a successful day:

```json
{
  "date": "2026-12-27",
  "sent": true,
  "last_notice": "sent"
}
```

- A matching date and true sent flag skip the browser setup, download and upload.
- A previous date or missing state is initialized for the current day. Unreadable or malformed state causes the workflow to stop rather than assume delivery is needed.
- Confirmed Telegram upload is recorded locally before the GitHub Actions persistence step. The workflow commits changed state to main, retrying state pushes up to three times with a rebase when required.
- A failed primary or first retry attempt records `attempt_failed`. The final retry attempts a Telegram failure notice and records `retry_failed` when that notice succeeds. These labels are not a substitute for checking Actions logs.
- An interrupted job, lost API response after Telegram accepted a document, or unsuccessful state commit can still cause an uncertain outcome or duplicate retry. The implementation is best-effort duplicate prevention, not an exactly-once transaction across GitHub and Telegram.

Do not casually edit or reset state to force a resend. Confirm the actual group history and execution logs first. If the state is malformed, an operator should reconcile the date and actual delivery before repairing it.

## 7. Operating guide and manual recovery

### 7.1 Normal daily operation

1. Open the [Actions dashboard](https://github.com/Nithin984/The-Hindu-Newspaper/actions).
2. Select **Daily newspaper PDF to Telegram** and inspect the latest scheduled run.
3. A successful delivery should show `Telegram confirmed PDF delivery.` and a corresponding PDF in the group. A subsequent skip is also a successful no-op and does not indicate a new PDF.
4. If the 07:37 attempt fails, the 08:07 check will retry if delivery is still unconfirmed. The 08:37 check is the final retry. If all three attempts fail, review the run logs and any failure message.

### 7.2 Manual actions

| Workflow | When to use | Effect |
| --- | --- | --- |
| **Daily newspaper PDF to Telegram** | Manual retry of an undelivered edition | Select Run workflow on main. Uses the production state guard; may send the PDF if not recorded as delivered. |
| **IndiaGS navigation and PDF delivery test** | Diagnose the browser flow | Leave the authorization input false to navigate and report readiness without downloading a PDF. It may send a Telegram status message. Selecting true can send a PDF and does not apply the production duplicate guard. |
| **Manual website and Telegram test** | Diagnose availability and bot permissions | Checks the listing and sends a Telegram status message; does not download a newspaper. |

For recovery after 08:37, first establish whether the PDF was actually accepted by Telegram. Fix any confirmed configuration, availability, or navigation problem and use the daily workflow for a manual retry if delivery remains unconfirmed. Do not run the separate authorized diagnostic to force a duplicate without an explicit decision.

### 7.3 Troubleshooting matrix

| Symptom | Likely issue and recommended action |
| --- | --- |
| Today's edition missing, dated differently or ambiguous | Check the edition listing and publication date. Do not select an older edition. The scheduled retry will recheck; if still missing, wait until a current edition is available. |
| Missing or ambiguous button | Inspect the visible page and compare accessible labels and expected routes with the current implementation. Update matching rules on a test branch and run the offline and navigation-only checks before deploying. |
| New advertisement or promotional overlay | Verify that there is a normal dismissal control. Add a narrow, recognizable overlay scope or label if required; do not click unrelated generic Close buttons. |
| Verification / access denial / unexpected protocol or site | Stop and resolve access through the site's permitted methods or an authorized source. Do not bypass the screen. |
| PDF missing or invalid | Check the site's normal download and the 49 MiB limit; no invalid file is uploaded. |
| Telegram HTTP error or unverified acceptance | Verify token and group permissions, network and actual Telegram group history before attempting delivery again. Never reveal the token. |
| Workflow fails installing browser or during setup | Inspect Actions logs. The separately scheduled second trigger remains eligible if today's state is not sent. If needed, repair the runner/dependency issue and manually retry. |
| State persistence fails | Check repository write permissions, branch protection and concurrent changes. Reconcile delivered documents before repairing state or rerunning. |
| No scheduled run appears | Confirm workflow is active, Actions is enabled, and the branch/schedule remain configured. GitHub may delay or drop scheduled events during high load. Inspect Actions and use a controlled manual run only if needed. |

## 8. Verification and maintenance

### 8.1 Deployment evidence

The original end-to-end PDF delivery was manually tested on 26 December 2026, and the repository owner reported receiving the PDF in Telegram. The subsequent navigation-resilience update was tested on 27 December 2026. The [successful GitHub Actions test run 52042198770](https://github.com/Nithin984/The-Hindu-Newspaper/actions/runs/52042198770) passed both the offline fixture and navigation-only live check. The production code was deployed in the implementation baseline identified in the document control table. The daily workflow was confirmed active following the navigation update. Revision 1.1 changes the schedule to three daily triggers from 28 December 2026; the prior navigation test results concern the browser implementation, not scheduled execution.

| Check | Result and scope |
| --- | --- |
| Rearranged links/buttons and altered wording | Passed on offline fixture. |
| Recognized advertisements and promotional overlays | Passed on offline fixture. |
| Synthetic PDF download and mocked send callback | Passed on offline fixture; no real Telegram upload in this test. |
| Ambiguous controls; stale, missing and mixed edition dates | Passed on offline fixture. |
| Verification-page stop | Passed on offline fixture. |
| Live website navigation to Download PDF | Passed without downloading or sending the real PDF. |
| Original Telegram delivery | Receipt confirmed by operator on 26 December 2026, before the resilience update. |

[Download resilience regression run 52090600167](https://github.com/Nithin984/The-Hindu-Newspaper/actions/runs/52090600167) also passed both offline test suites (version 1.2). Earlier on 27 December, the catch-up delivery received Telegram confirmation at 08:56 IST; a later scheduled run skipped the already-delivered date. The latest regression test deliberately did not perform another real PDF upload. These results establish the tested behavior at the time of verification; they do not guarantee future website availability, scheduled start time, Telegram delivery, or immunity to every redesign.

### 8.2 Regression test procedure

Use a disposable development environment or test branch, not an unreviewed production rewrite:

```sh
python3 -m pip install 'playwright>=1.50,<2'
python3 -m playwright install --with-deps chromium
python3 tests/test_navigation_resilience.py
python3 tests/test_download_resilience.py
```

The fixture intercepts test website requests locally and mocks the send callback. It does not use a real newspaper file or real Telegram credentials. For a separate live readiness check that sends neither a PDF nor a Telegram message, call the checker directly with delivery disabled:

```sh
AUTHORIZED_DOWNLOAD_AND_DELIVERY=false python3 -c 'from pre_download_check import check; print(check())'
```

A readiness result stating that the Download PDF button is visible is the success condition for this live check. If today's edition is not yet available, readiness may be inconclusive. The command does not need the site's protected resources or Telegram secrets.

Before each production change, test supported cases plus failure paths; verify the daily cron and state guard remain intact; review the diff; and deploy only tested code. Do not use the real Telegram group for unnecessary regression uploads. Keep this manual current with changes to the workflow and configuration.

### 8.3 Rollback

Identify the last known-good implementation revision in Git history. Review the proposed revert or targeted file restoration to avoid undoing newer state changes, security settings, or unrelated work. Apply the reviewed code change on main, verify the workflow configuration, and rerun the offline and navigation-only tests. Never roll the entire branch back by force or restore an older delivery-state file merely to revert browser code.

## 9. Known limitations

- The source website, its edition publishing time and the Telegram service are external dependencies.
- Scheduled actions are not a real-time scheduler. The job can be delayed, canceled, disabled or fail before the application runs.
- The automation handles recognized overlays and labels; a substantially changed layout or a newly introduced access requirement can cause it to stop safely.
- The state is a best-effort delivery record, with an unavoidable uncertainty window between Telegram acceptance and state persistence.
- The three scheduled attempts are the only automatic attempts each day. Later recovery is manual.
- Distribution must remain authorized by the relevant rights holder or other valid permission.

## 10. Revision history

| Revision | Date (IST) | Description |
| --- | --- | --- |
| 1.0 | 27 December 2026 | Initial operations manual for the deployed scheduled delivery and tested navigation-resilience implementation. |
| 1.1 | 27 December 2026 | Added a 07:30 IST primary trigger, retained 08:00 and 08:30 conditional retries, and clarified that later scheduled runs skip all delivery work after confirmed success. Effective 28 December 2026. |
| 1.2 | 27 December 2026 | Improved browser download event handling and bounded same-control retries; added stage logs and offline download regression tests. |
| 1.3 | 28 December 2026 | Staggered cron triggers away from the top of the hour to reduce exposure to GitHub schedule congestion. |
