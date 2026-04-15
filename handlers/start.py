from telegram import Update
from telegram.ext import ContextTypes
from database import upsert_user


HELP_TEXT = """*Команды бота:*

/train — начать тренировку
/stop — завершить текущую тренировку
/reference — справочник фраз и принципов
/stats — моя статистика
/help — эта подсказка

*Как работает тренировка:*
1. Выбираешь сценарий (тип клиента)
2. ИИ играет роль менеджера — показывает идеальные ответы
3. Ты играешь роль клиента — пишешь возражения и вопросы
4. После 8 обменов — разбор: какие техники использовал менеджер

*Совет:* используй /reference во время тренировки — там готовые фразы!"""


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    await upsert_user(
        user.id,
        user.username or "",
        user.full_name or ""
    )

    text = f"""Привет, {user.first_name}! 👋

Это тренажёр для изучения работы с клиентами в чате.

ИИ играет роль идеального менеджера — ты наблюдаешь и учишься, играя роль клиента.

{HELP_TEXT}"""

    await update.message.reply_text(text, parse_mode="Markdown")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(HELP_TEXT, parse_mode="Markdown")
