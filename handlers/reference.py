from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from data.reference_phrases import REFERENCE


def _reference_keyboard():
    buttons = []
    for key, value in REFERENCE.items():
        buttons.append([InlineKeyboardButton(
            f"{value['emoji']} {value['name']}",
            callback_data=f"ref_{key}"
        )])
    return InlineKeyboardMarkup(buttons)


async def reference(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📚 *Справочник фраз*\n\nВыберите категорию:",
        reply_markup=_reference_keyboard(),
        parse_mode="Markdown"
    )


async def reference_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    key = query.data.replace("ref_", "")
    item = REFERENCE.get(key)

    if not item:
        await query.edit_message_text("Раздел не найден.")
        return

    back_button = InlineKeyboardMarkup([[
        InlineKeyboardButton("← Назад", callback_data="ref_back")
    ]])

    await query.edit_message_text(
        item["content"],
        parse_mode="Markdown",
        reply_markup=back_button
    )


async def reference_back_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    await query.edit_message_text(
        "📚 *Справочник фраз*\n\nВыберите категорию:",
        reply_markup=_reference_keyboard(),
        parse_mode="Markdown"
    )
