"""Bot Telegram: inoltra i messaggi all'API (/api/chat) e rimanda le risposte.

Avvio: TELEGRAM_BOT_TOKEN=... python -m backend.app.telegram_bot
(Il token si crea in 1 minuto con @BotFather.)"""
from __future__ import annotations

import httpx
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from .config import TELEGRAM_BOT_TOKEN, env

API = env("API_URL", "http://localhost:8000")


async def start(update: Update, _: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Ciao! Riordino per te quello che compri spesso, sempre con la tua conferma.\n"
        "Prova: \"comprami il caffe' come l'ultima volta\"")


async def on_text(update: Update, _: ContextTypes.DEFAULT_TYPE):
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(f"{API}/api/chat", json={"chat_id": f"tg-{update.effective_chat.id}",
                                                  "text": update.message.text, "channel": "telegram"})
    for reply in r.json()["replies"]:
        await update.message.reply_text(reply)


def main():
    if not TELEGRAM_BOT_TOKEN:
        raise SystemExit("Manca TELEGRAM_BOT_TOKEN nel .env")
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.run_polling()


if __name__ == "__main__":
    main()
