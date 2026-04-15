from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class ActiveSession:
    session_id: int
    scenario_id: str
    messages: list[dict] = field(default_factory=list)
    exchanges_count: int = 0
    started_at: datetime = field(default_factory=datetime.now)


class SessionManager:
    def __init__(self):
        self._sessions: dict[int, ActiveSession] = {}

    def create(self, user_id: int, session_id: int, scenario_id: str, opening_message: str) -> ActiveSession:
        session = ActiveSession(
            session_id=session_id,
            scenario_id=scenario_id,
            messages=[{"role": "assistant", "content": opening_message}]
        )
        self._sessions[user_id] = session
        return session

    def get(self, user_id: int) -> ActiveSession | None:
        return self._sessions.get(user_id)

    def has_active(self, user_id: int) -> bool:
        return user_id in self._sessions

    def add_message(self, user_id: int, role: str, content: str):
        session = self._sessions.get(user_id)
        if session:
            session.messages.append({"role": role, "content": content})
            if role == "user":
                session.exchanges_count += 1

    def remove(self, user_id: int):
        self._sessions.pop(user_id, None)


session_manager = SessionManager()
