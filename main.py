import asyncio
import io
import logging
import os
import re

from dotenv import load_dotenv
from pyrogram import Client, filters, idle
from pyrogram.enums import MessageEntityType, ParseMode
from pyrogram.handlers import MessageHandler
from pyrogram.raw import functions, types
from pyrogram.types import MessageEntity

load_dotenv()
logging.basicConfig(level=logging.INFO)

API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
OWNER_ID = int(os.getenv("OWNER_ID") or 0)

PACK_RE = re.compile(r"t\.me/(?:addemoji|addstickers)/([A-Za-z0-9_]+)")
ROWS_PER_MESSAGE = 45  # 2 entities per row, Telegram allows 100 entities per message

WELCOME = (
    "👋 **Premium Emoji ID Finder**\n\n"
    "Send me an emoji pack link like `https://t.me/addemoji/PackName` "
    "and I'll list **every emoji in the pack with its ID**, like:\n"
    "🎀 - 6772827\n\n"
    "You can also send a message that contains premium emoji, and I'll "
    "reply with the ID of each one."
)


def u16(text):
    """Length of text in UTF-16 code units (what Telegram uses for offsets)."""
    return len(text.encode("utf-16-le")) // 2


def build(rows, premium=True):
    """Builds lines like '🎀 - 6772827'. The emoji is shown as the real premium
    emoji (custom_emoji entity) and the ID is monospace so one tap copies it."""
    text = ""
    entities = []
    offset = 0
    for alt, eid in rows:
        alt_len = u16(alt)
        sep = " - "
        id_str = str(eid)
        if premium:
            entities.append(
                MessageEntity(
                    type=MessageEntityType.CUSTOM_EMOJI,
                    offset=offset,
                    length=alt_len,
                    custom_emoji_id=int(eid),
                )
            )
        entities.append(
            MessageEntity(
                type=MessageEntityType.CODE,
                offset=offset + alt_len + u16(sep),
                length=len(id_str),
            )
        )
        line = f"{alt}{sep}{id_str}\n"
        text += line
        offset += u16(line)
    return text.rstrip("\n"), entities


async def send_rows(m, rows):
    """Sends the list with premium emoji; falls back to normal emoji if Telegram
    refuses custom emoji (for example if the bot owner does not have Premium)."""
    text, entities = build(rows, premium=True)
    try:
        await m.reply_text(text, entities=entities, parse_mode=ParseMode.DISABLED)
    except Exception as e:
        logging.warning("Premium render failed, sending plain emoji: %s", e)
        text, entities = build(rows, premium=False)
        await m.reply_text(text, entities=entities, parse_mode=ParseMode.DISABLED)


def allowed(m):
    return not OWNER_ID or (m.from_user and m.from_user.id == OWNER_ID)


async def start_cmd(client, m):
    if allowed(m):
        await m.reply_text(WELCOME)


async def pack_link(client, m):
    if not allowed(m):
        return
    name = PACK_RE.search(m.text).group(1)
    status = await m.reply_text("🔎 Reading the pack...")
    try:
        res = await client.invoke(
            functions.messages.GetStickerSet(
                stickerset=types.InputStickerSetShortName(short_name=name), hash=0
            )
        )
    except Exception as e:
        return await status.edit_text(f"❌ I couldn't read that pack: {e}")

    rows = []
    for doc in res.documents:
        alt = "❔"
        for attr in doc.attributes:
            if isinstance(
                attr, (types.DocumentAttributeCustomEmoji, types.DocumentAttributeSticker)
            ):
                alt = attr.alt or alt
                break
        rows.append((alt, doc.id))

    kind = "emoji pack" if res.set.emojis else "sticker pack (not a custom emoji pack)"
    await status.edit_text(
        f"✅ **{res.set.title}**\n{len(rows)} items in this {kind}.\n\n"
        "Tap an ID to copy it."
    )

    for i in range(0, len(rows), ROWS_PER_MESSAGE):
        await send_rows(m, rows[i : i + ROWS_PER_MESSAGE])
        await asyncio.sleep(0.5)

    # Same data as a text file, easy to forward or keep.
    body = "\n".join(f"{alt} {eid}" for alt, eid in rows)
    bio = io.BytesIO(body.encode("utf-8"))
    bio.name = f"{name}_emoji_ids.txt"
    await m.reply_document(bio, caption=f"All IDs of {res.set.title}")


async def premium_emoji(client, m):
    if not allowed(m):
        return
    text = m.text or m.caption or ""
    entities = m.entities or m.caption_entities or []
    raw = text.encode("utf-16-le")
    rows = []
    for e in entities:
        if e.type == MessageEntityType.CUSTOM_EMOJI:
            alt = raw[e.offset * 2 : (e.offset + e.length) * 2].decode("utf-16-le")
            rows.append((alt, int(e.custom_emoji_id)))
    if rows:
        await send_rows(m, rows)


async def _has_pack_link(_, __, m):
    return bool(m.text and PACK_RE.search(m.text))


async def _has_custom_emoji(_, __, m):
    ents = m.entities or m.caption_entities or []
    return any(e.type == MessageEntityType.CUSTOM_EMOJI for e in ents)


async def main():
    app = Client(
        "emoji_id_bot",
        api_id=API_ID,
        api_hash=API_HASH,
        bot_token=BOT_TOKEN,
        in_memory=True,
    )
    priv = filters.private
    app.add_handler(MessageHandler(start_cmd, filters.command("start") & priv))
    app.add_handler(MessageHandler(pack_link, priv & filters.create(_has_pack_link)))
    app.add_handler(
        MessageHandler(premium_emoji, priv & filters.create(_has_custom_emoji)), group=1
    )
    await app.start()
    logging.info("Emoji ID bot is running.")
    await idle()
    await app.stop()


if __name__ == "__main__":
    asyncio.run(main())
