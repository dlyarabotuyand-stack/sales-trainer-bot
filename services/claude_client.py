from openai import AsyncOpenAI

from config import OPENAI_API_KEY, OPENAI_MODEL

client = AsyncOpenAI(api_key=OPENAI_API_KEY)


def _dialog_to_text(messages: list[dict]) -> str:
    lines = []
    for message in messages[-20:]:
        role = "КЛИЕНТ" if message["role"] == "user" else "МЕНЕДЖЕР"
        lines.append(f"{role}: {message['content']}")
    return "\n".join(lines)


async def get_manager_response(system_prompt: str, messages: list[dict]) -> str:
    dialog_text = _dialog_to_text(messages)

    response = await client.responses.create(
        model=OPENAI_MODEL,
        instructions=system_prompt,
        input=(
            "Ниже история диалога между клиентом и менеджером.\n"
            "Продолжи разговор одной следующей репликой менеджера.\n"
            "Пиши только текст ответа менеджера, без префиксов и без пояснений.\n\n"
            f"{dialog_text}"
        ),
    )
    return response.output_text.strip()


async def analyze_session(scenario_name: str, scenario_description: str, dialog: list[dict]) -> str:
    dialog_text = "\n".join(
        f"{'КЛИЕНТ' if m['role'] == 'user' else 'МЕНЕДЖЕР (ИИ)'}: {m['content']}"
        for m in dialog
    )

    response = await client.responses.create(
        model=OPENAI_MODEL,
        input=f"""Ты — эксперт по продажам автомобилей и тренер менеджеров.
Проанализируй диалог, в котором ИИ играл роль идеального менеджера, а пользователь — роль клиента.

СЦЕНАРИЙ: {scenario_name}
ОПИСАНИЕ: {scenario_description}

ДИАЛОГ:
{dialog_text}

Дай структурированный разбор работы менеджера (ИИ) в этом диалоге:

**Техники, которые использовал менеджер:**
- [конкретные приёмы с цитатами из диалога]

**Ключевые моменты диалога:**
- [что менеджер сделал правильно и почему это работает]

**Чему можно научиться из этого диалога:**
- [2-3 конкретных приёма, которые стоит взять в работу]

**Лучшая фраза менеджера в этом диалоге:**
[Цитата + объяснение почему она эффективна]""",
    )
    return response.output_text.strip()
