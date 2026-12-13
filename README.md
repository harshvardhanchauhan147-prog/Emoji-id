# Premium Emoji ID Bot

Send an emoji pack link (`https://t.me/addemoji/PackName`) and the bot replies with
every emoji in the pack and its custom emoji ID. It also reads IDs from any message
that contains premium emoji.

## Setup
1. Get `API_ID` and `API_HASH` from my.telegram.org and create a bot with @BotFather.
2. Copy `.env.example` to `.env` (or add the same values as Railway Variables).
3. Run `python main.py`. On Railway the start command is `python main.py` (worker).
4. Optional: set `OWNER_ID` so only you can use the bot.
