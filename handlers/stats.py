from telegram import Update
from telegram.ext import ContextTypes
from services.stats_service import format_stats


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = await format_stats(user_id)
    await update.message.reply_text(text, parse_mode="Markdown")
