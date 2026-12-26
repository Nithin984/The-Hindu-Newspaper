# Daily newspaper Telegram bot — delivery test

This first stage is a **manual test only**. It sends a small, original sample PDF to the Telegram group, so Telegram document delivery can be verified without retrieving or distributing a newspaper. No scheduled workflow is enabled.

## Setup

1. Create the bot with Telegram's BotFather, add it to the intended group, and send `/start@YourBotUsername` in that group.
2. In this repository, go to **Settings → Secrets and variables → Actions → New repository secret**.
3. Create `TELEGRAM_BOT_TOKEN` using the token from BotFather. Do not place the token in source code or chat messages.
4. Optionally set `TELEGRAM_CHAT_ID` to your intended group ID. If it is not set, the test will look for a recent `/start` command in exactly one group; if none or multiple groups are found it will stop without sending.
5. Open **Actions → Telegram PDF delivery test → Run workflow**, then run it manually.
6. The bot should send a clearly labelled sample PDF. Its caption will also show the group's chat ID, which you can save as the `TELEGRAM_CHAT_ID` secret for subsequent tests.

If a test fails, the workflow logs will show a concise reason without logging the bot token or group ID. In case the bot cannot reach the group, it cannot notify the group of that delivery failure.

The actual newspaper retrieval and redistribution must be authorized and separately verified before enabling scheduled file delivery. No newspaper files, tokens, or group IDs are committed to this public repository.
