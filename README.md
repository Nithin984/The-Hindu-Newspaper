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
