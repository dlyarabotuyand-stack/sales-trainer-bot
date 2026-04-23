import asyncio
import logging
import random
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from telegram.constants import ChatAction

from config import MAX_EXCHANGES, WARN_AT_EXCHANGE
from data.scenarios import CHANNELS, SCENARIOS, SCENARIOS_BY_CHANNEL
from database import (
    create_session, save_message, increment_exchanges,
    complete_session, abandon_session, get_session_messages, update_user_stats
)
from services.claude_client import get_manager_response, analyze_session
from services.session_manager import session_manager

logger = logging.getLogger(__name__)


def _channel_keyboard():
    buttons = []
    for key, channel in CHANNELS.items():
        buttons.append([InlineKeyboardButton(
            f"{channel['emoji']} {channel['name']}",
            callback_data=f"channel_{key}"
        )])
    return InlineKeyboardMarkup(buttons)


def _scenario_keyboard(channel_key: str):
    buttons = []
    for scenario_key in SCENARIOS_BY_CHANNEL.get(channel_key, []):
        scenario = SCENARIOS[scenario_key]
        buttons.append([InlineKeyboardButton(
            f"{scenario['emoji']} {scenario['name']}",
            callback_data=f"scenario_{scenario_key}"
        )])

    if buttons:
        buttons.append([InlineKeyboardButton(
            "🎲 Случайный сценарий",
            callback_data=f"scenario_random_{channel_key}"
        )])

    buttons.append([InlineKeyboardButton("← Назад к форматам", callback_data="channel_back")])
    return InlineKeyboardMarkup(buttons)


async def train(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if session_manager.has_active(user_id):
        await update.message.reply_text(
            "У вас уже идёт тренировка. Завершите её командой /stop или продолжайте играть роль клиента."
        )
        return

    await update.message.reply_text(
        "Выберите формат тренировки:",
        reply_markup=_channel_keyboard()
    )


async def channel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    channel_key = query.data.replace("channel_", "")

    if channel_key == "back":
        await query.edit_message_text(
            "Выберите формат тренировки:",
            reply_markup=_channel_keyboard()
        )
        return

    channel = CHANNELS.get(channel_key)
    if not channel:
        await query.edit_message_text("Не удалось определить формат. Попробуйте /train заново.")
        return

    scenario_keys = SCENARIOS_BY_CHANNEL.get(channel_key, [])
    if not scenario_keys:
        await query.edit_message_text(
            f"{channel['emoji']} *{channel['name']}*\n\n"
            "Эта ветка пока готовится. Сначала заполним сценарии, и она появится здесь.",
            parse_mode="Markdown",
            reply_markup=_scenario_keyboard(channel_key)
        )
        return

    await query.edit_message_text(
        f"Выберите сценарий для формата {channel['emoji']} *{channel['name']}*:",
        parse_mode="Markdown",
        reply_markup=_scenario_keyboard(channel_key)
    )


async def scenario_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    data = query.data

    if session_manager.has_active(user_id):
        await query.edit_message_text("У вас уже идёт тренировка. Завершите её командой /stop")
        return

    scenario_key = data.replace("scenario_", "")
    if scenario_key.startswith("random_"):
        channel_key = scenario_key.replace("random_", "")
        channel_scenarios = SCENARIOS_BY_CHANNEL.get(channel_key, [])
        if not channel_scenarios:
            await query.edit_message_text(
                "В этой ветке пока нет сценариев. Вернитесь назад и выберите другой формат.",
                reply_markup=_scenario_keyboard(channel_key)
            )
            return
        scenario_key = random.choice(channel_scenarios)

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
        logger.exception("Failed to get initial manager response")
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
    except Exception:
        logger.exception("Failed to get follow-up manager response")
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
        logger.exception("Failed to analyze session feedback")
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
