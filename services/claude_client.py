import re
import httpx
from config import YANDEX_API_KEY, YANDEX_FOLDER_ID, YANDEX_MODEL

API_URL = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"
HEADERS = {
    "Authorization": f"Api-Key {YANDEX_API_KEY}",
    "x-folder-id": YANDEX_FOLDER_ID,
    "Content-Type": "application/json"
}


def _convert_messages(system_prompt: str, messages: list[dict]) -> list[dict]:
    result = [{"role": "system", "text": system_prompt}]
    for m in messages[-20:]:
        result.append({"role": m["role"], "text": m["content"]})
    return result


async def get_manager_response(system_prompt: str, messages: list[dict]) -> str:
    payload = {
        "modelUri": f"gpt://{YANDEX_FOLDER_ID}/{YANDEX_MODEL}/latest",
        "completionOptions": {"stream": False, "temperature": 0.7, "maxTokens": 300},
        "messages": _convert_messages(system_prompt, messages)
    }
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(API_URL, headers=HEADERS, json=payload)
        response.raise_for_status()
        return response.json()["result"]["alternatives"][0]["message"]["text"]


async def analyze_session(scenario_name: str, scenario_description: str, dialog: list[dict]) -> str:
    dialog_text = "\n".join(
        f"{'КЛИЕНТ' if m['role'] == 'user' else 'МЕНЕДЖЕР (ИИ)'}: {m['content']}"
        for m in dialog
    )

    prompt = f"""Ты — эксперт по продажам автомобилей и тренер менеджеров.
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

    payload = {
        "modelUri": f"gpt://{YANDEX_FOLDER_ID}/{YANDEX_MODEL}/latest",
        "completionOptions": {"stream": False, "temperature": 0.5, "maxTokens": 1000},
        "messages": [{"role": "user", "text": prompt}]
    }

    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(API_URL, headers=HEADERS, json=payload)
        response.raise_for_status()
        return response.json()["result"]["alternatives"][0]["message"]["text"]
