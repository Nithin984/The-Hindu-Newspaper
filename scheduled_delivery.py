"""Run the verified browser delivery with persistent daily retry state."""
import os
import re
from daily_bot import load_state, save_state
from pre_download_check import DELIVER, DELIVERED, check
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from test_website import DATE, TOKEN, CHAT_ID, SafeError, telegram

def main():
    if not DELIVER or not TOKEN or not re.fullmatch(r"-\d+", CHAT_ID):
        raise SafeError("Authorized delivery mode or Telegram secrets are missing.")
    state = load_state()
    if state.get("sent"):
        print("Today's PDF already delivered; skipping this run.")
        return 0

    def record_delivery():
        updated = {**state, "sent": True, "last_notice": "sent"}
        save_state(updated)
        state.update(updated)

    try:
        result = check(on_delivered=record_delivery)
    except SafeError as exc:
        result = str(exc)
    except PlaywrightTimeout:
        result = "Browser navigation timed out."
    except Exception:
        result = "Browser navigation or delivery failed."

    if state.get("sent"):
        print(DELIVERED)
        return 0

    # Every non-delivery is a failure, even when the site simply lacks today's PDF.
    print(f"No confirmed delivery: {result}")
    schedule = os.environ.get("SCHEDULE_CRON", "") if os.environ.get("GITHUB_EVENT_NAME") == "schedule" else ""
    if schedule == "7 2 * * *":
        attempt = "7:37 AM IST primary attempt"
        next_action = "Next scheduled retry: 8:07 AM IST if delivery remains unconfirmed."
    elif schedule == "37 2 * * *":
        attempt = "8:07 AM IST retry"
        next_action = "Next scheduled retry: 8:37 AM IST if delivery remains unconfirmed."
    elif schedule == "7 3 * * *":
        attempt = "8:37 AM IST final retry"
        next_action = "No further automatic attempts today. Check the workflow or retry manually."
    else:
        attempt = "Manual delivery attempt"
        next_action = "Check the next scheduled attempt or retry manually."

    print(next_action)
    state["last_notice"] = "attempt_failed"
    try:
        telegram("sendMessage", {
            "chat_id": CHAT_ID,
            "text": (
                f"The Hindu — {DATE.isoformat()} (IST)\n"
                f"FAILED: {attempt}\n"
                f"Reason: {result}\n"
                f"{next_action}"
            ),
            "disable_web_page_preview": True,
        })
    except SafeError as exc:
        print(f"Could not send failure status: {exc}")
    else:
        print("Telegram confirmed failure notification.")
        if schedule == "7 3 * * *":
            state["last_notice"] = "retry_failed"
    save_state(state)
    return 1

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SafeError as exc:
        print(f"Workflow stopped: {exc}")
        raise SystemExit(1)
