import asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from telegram.constants import ChatAction

from config import MAX_EXCHANGES, WARN_AT_EXCHANGE
from data.scenarios import SCENARIOS, SCENARIO_LIST
from database import (
    create_session, save_message, increment_exchanges,
    complete_session, abandon_session, get_session_messages, update_user_stats
)
from services.claude_client import get_manager_response, analyze_session
from services.session_manager import session_manager


def _scenario_keyboard():
    buttons = []
    for key in SCENARIO_LIST:
        s = SCENARIOS[key]
        buttons.append([InlineKeyboardButton(
            f"{s['emoji']} {s['name']}",
            callback_data=f"scenario_{key}"
        )])
    buttons.append([InlineKeyboardButton("🎲 Случайный сценарий", callback_data="scenario_random")])
    return InlineKeyboardMarkup(buttons)


async def train(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if session_manager.has_active(user_id):
        await update.message.reply_text(
            "У вас уже идёт тренировка. Завершите её командой /stop или продолжайте играть роль клиента."
        )
        return

    await update.message.reply_text(
        "Выберите сценарий для тренировки:",
        reply_markup=_scenario_keyboard()
    )


async def scenario_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    data = query.data  # "scenario_wants_autocheck" или "scenario_random"

    if session_manager.has_active(user_id):
        await query.edit_message_text("У вас уже идёт тренировка. Завершите её командой /stop")
        return

    scenario_key = data.replace("scenario_", "")
    if scenario_key == "random":
        import random
        scenario_key = random.choice(SCENARIO_LIST)

    scenario = SCENARIOS[scenario_key]

    # Создаём сессию в БД
    session_id = await create_session(user_id, scenario_key)

    # Первая реплика клиента (открывающая) — сохраняем как сообщение от пользователя
    opening = scenario["opening"]
    await save_message(session_id, "user", opening)

    # Создаём сессию в памяти с открывающей репликой клиента
    session_manager.create(user_id, session_id, scenario_key, opening)

    await update_user_stats(user_id, scenario_key)

    await query.edit_message_text(
        f"*Сценарий:* {scenario['emoji']} {scenario['name']}\n"
        f"_{scenario['description']}_\n\n"
        f"*Ваша роль:* клиент\n"
        f"*Роль ИИ:* менеджер\n\n"
        f"Тренировка началась! Обменов: 0/{MAX_EXCHANGES}\n"
        f"Чтобы завершить досрочно — /stop",
        parse_mode="Markdown"
    )

    # Показываем открывающую реплику клиента (то, что написал бы клиент)
    await query.message.reply_text(f"👤 *Клиент:*\n{opening}", parse_mode="Markdown")

    # Получаем первый ответ менеджера (ИИ)
    await context.bot.send_chat_action(chat_id=query.message.chat_id, action=ChatAction.TYPING)

    try:
        manager_response = await get_manager_response(
            system_prompt=scenario["manager_system_prompt"],
            messages=session_manager.get(user_id).messages
        )
    except Exception:
        await query.message.reply_text("Ошибка связи с ИИ. Попробуйте ещё раз или выберите /train заново.")
        session_manager.remove(user_id)
        await abandon_session(session_id)
        return

    # Сохраняем ответ менеджера
    session_manager.add_message(user_id, "assistant", manager_response)
    await save_message(session_id, "assistant", manager_response)

    await query.message.reply_text(f"💼 *Менеджер (ИИ):*\n{manager_response}", parse_mode="Markdown")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    session = session_manager.get(user_id)

    if not session:
        await update.message.reply_text(
            "Нет активной тренировки. Начните с /train"
        )
        return

    client_text = update.message.text

    # Сохраняем реплику клиента (пользователя)
    session_manager.add_message(user_id, "user", client_text)
    await save_message(session.session_id, "user", client_text)
    await increment_exchanges(session.session_id)

    # Показываем что бот печатает
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.TYPING)

    scenario = SCENARIOS[session.scenario_id]

    # Предупреждение перед последними репликами
    if session.exchanges_count == WARN_AT_EXCHANGE:
        await update.message.reply_text(
            f"⚠️ Осталось {MAX_EXCHANGES - WARN_AT_EXCHANGE} обменов до завершения тренировки"
        )

    # Получаем ответ менеджера от ИИ
    try:
        manager_response = await get_manager_response(
            system_prompt=scenario["manager_system_prompt"],
            messages=session.messages
        )
    except Exception as e:
        await update.message.reply_text("Ошибка связи с ИИ. Попробуйте ещё раз.")
        return

    # Сохраняем ответ менеджера
    session_manager.add_message(user_id, "assistant", manager_response)
    await save_message(session.session_id, "assistant", manager_response)

    await update.message.reply_text(f"💼 *Менеджер (ИИ):*\n{manager_response}", parse_mode="Markdown")

    # Проверяем достигли ли лимита обменов
    if session.exchanges_count >= MAX_EXCHANGES:
        await _finish_session(update, context, user_id, session, scenario)


async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    session = session_manager.get(user_id)

    if not session:
        await update.message.reply_text("Нет активной тренировки.")
        return

    if session.exchanges_count < 2:
        await abandon_session(session.session_id)
        session_manager.remove(user_id)
        await update.message.reply_text(
            "Тренировка отменена. Слишком мало обменов для разбора.\n\nНачните заново: /train"
        )
        return

    scenario = SCENARIOS[session.scenario_id]
    await update.message.reply_text("Завершаю тренировку и готовлю разбор...")
    await _finish_session(update, context, user_id, session, scenario, early=True)


async def _finish_session(update, context, user_id: int, session, scenario: dict, early: bool = False):
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.TYPING)

    if not early:
        await update.message.reply_text(
            f"✅ Тренировка завершена! ({MAX_EXCHANGES} обменов)\n\nГотовлю разбор..."
        )

    # Получаем полный диалог из БД для разбора
    try:
        dialog = await get_session_messages(session.session_id)
        feedback = await analyze_session(
            scenario_name=scenario["name"],
            scenario_description=scenario["description"],
            dialog=dialog
        )
    except Exception:
        feedback = "Не удалось получить разбор. Попробуйте следующую тренировку."

    # Завершаем сессию в БД
    await complete_session(session.session_id, feedback)
    await update_user_stats(user_id, session.scenario_id)

    session_manager.remove(user_id)

    await update.message.reply_text(
        f"📝 *Разбор тренировки*\n\n{feedback}",
        parse_mode="Markdown"
    )
    await update.message.reply_text(
        "Начать новую тренировку: /train\nПосмотреть статистику: /stats"
    )
