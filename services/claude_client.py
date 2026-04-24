import httpx

from config import OPENAI_API_KEY, OPENAI_MODEL

API_URL = "https://api.openai.com/v1/responses"
HEADERS = {
    "Authorization": f"Bearer {OPENAI_API_KEY}",
    "Content-Type": "application/json",
}


def _dialog_to_text(messages: list[dict]) -> str:
    lines = []
    for message in messages[-20:]:
        role = "КЛИЕНТ" if message["role"] == "user" else "МЕНЕДЖЕР"
        lines.append(f"{role}: {message['content']}")
    return "\n".join(lines)


def _extract_output_text(payload: dict) -> str:
    text = payload.get("output_text", "")
    if isinstance(text, str):
        text = text.strip()
    if text:
        return text

    chunks = []
    for item in payload.get("output", []):
        if item.get("type") == "message":
            contents = item.get("content", [])
        else:
            contents = [item]
        for content in contents:
            content_type = content.get("type")
            value = content.get("text", "")

            if isinstance(value, dict):
                value = value.get("value", "")

            if not isinstance(value, str):
                value = str(value or "")

            value = value.strip()

            if content_type in {"output_text", "text"} and value:
                chunks.append(value)

    result = "\n".join(chunks).strip()
    if not result:
        raise ValueError("OpenAI response did not contain output text.")
    return result


async def _create_response(
    input_text: str,
    instructions: str | None = None,
    timeout_seconds: int = 60,
) -> str:
    payload = {
        "model": OPENAI_MODEL,
        "input": input_text,
    }
    if instructions:
        payload["instructions"] = instructions

    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
        response = await client.post(API_URL, headers=HEADERS, json=payload)
        response.raise_for_status()
        return _extract_output_text(response.json())


async def get_manager_response(system_prompt: str, messages: list[dict]) -> str:
    dialog_text = _dialog_to_text(messages)
    input_text = (
        "Ниже история диалога между клиентом и менеджером.\n"
        "Продолжи разговор одной следующей репликой менеджера.\n"
        "Пиши только текст ответа менеджера, без префиксов и без пояснений.\n\n"
        f"{dialog_text}"
    )
    return await _create_response(input_text=input_text, instructions=system_prompt)


async def analyze_session(scenario_name: str, scenario_description: str, dialog: list[dict]) -> str:
    dialog_text = "\n".join(
        f"{'КЛИЕНТ' if m['role'] == 'user' else 'МЕНЕДЖЕР (ИИ)'}: {m['content']}"
        for m in dialog
    )

    input_text = f"""Ты — эксперт по продажам автомобилей и тренер менеджеров.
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
[Цитата + объяснение почему она эффективна]"""

    # Разбор всегда тяжелее обычной реплики менеджера, поэтому даём ему больше времени.
    return await _create_response(input_text=input_text, timeout_seconds=180)
