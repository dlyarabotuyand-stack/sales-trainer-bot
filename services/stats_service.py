from database import get_user_stats, get_recent_sessions
from data.scenarios import SCENARIOS


async def format_stats(user_id: int) -> str:
    stats = await get_user_stats(user_id)
    recent = await get_recent_sessions(user_id, limit=5)

    if not stats or stats["total_sessions"] == 0:
        return "У вас пока нет тренировок. Начните с /train"

    lines = ["📊 *Ваша статистика*\n"]
    lines.append(f"Всего тренировок: *{stats['total_sessions']}*")
    lines.append(f"Завершено: *{stats['completed_sessions']}*")

    if stats["completed_sessions"] > 0 and stats["avg_score"]:
        lines.append(f"Средняя оценка: *{stats['avg_score']:.1f}/10*")

    if recent:
        lines.append("\n*Последние тренировки:*")
        status_map = {"completed": "✅", "abandoned": "⏹", "active": "🔄"}
        for s in recent:
            scenario = SCENARIOS.get(s["scenario_id"], {})
            emoji = scenario.get("emoji", "•")
            name = scenario.get("name", s["scenario_id"])
            status = status_map.get(s["status"], "•")
            score_str = f" — {s['ai_score']}/10" if s["ai_score"] else ""
            lines.append(f"{status} {emoji} {name}{score_str}")

    return "\n".join(lines)
