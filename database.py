import aiosqlite
from config import DATABASE_PATH


async def init_db():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id          INTEGER PRIMARY KEY,
                username    TEXT,
                full_name   TEXT,
                created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id         INTEGER NOT NULL REFERENCES users(id),
                scenario_id     TEXT NOT NULL,
                status          TEXT DEFAULT 'active',
                exchanges_count INTEGER DEFAULT 0,
                ai_score        INTEGER,
                ai_feedback     TEXT,
                started_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                finished_at     TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS messages (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id  INTEGER NOT NULL REFERENCES sessions(id),
                role        TEXT NOT NULL,
                content     TEXT NOT NULL,
                created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS user_stats (
                user_id             INTEGER PRIMARY KEY REFERENCES users(id),
                total_sessions      INTEGER DEFAULT 0,
                completed_sessions  INTEGER DEFAULT 0,
                avg_score           REAL DEFAULT 0,
                last_session_at     TIMESTAMP,
                favorite_scenario   TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);
            CREATE INDEX IF NOT EXISTS idx_messages_session_id ON messages(session_id);
        """)
        await db.commit()


async def upsert_user(user_id: int, username: str, full_name: str):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            INSERT INTO users (id, username, full_name)
            VALUES (?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                username = excluded.username,
                full_name = excluded.full_name,
                last_active = CURRENT_TIMESTAMP
        """, (user_id, username, full_name))
        await db.execute("""
            INSERT OR IGNORE INTO user_stats (user_id) VALUES (?)
        """, (user_id,))
        await db.commit()


async def create_session(user_id: int, scenario_id: str) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute("""
            INSERT INTO sessions (user_id, scenario_id) VALUES (?, ?)
        """, (user_id, scenario_id))
        await db.commit()
        return cursor.lastrowid


async def save_message(session_id: int, role: str, content: str):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            INSERT INTO messages (session_id, role, content) VALUES (?, ?, ?)
        """, (session_id, role, content))
        await db.commit()


async def increment_exchanges(session_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            UPDATE sessions SET exchanges_count = exchanges_count + 1 WHERE id = ?
        """, (session_id,))
        await db.commit()


async def complete_session(session_id: int, feedback: str):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            UPDATE sessions
            SET status = 'completed', ai_feedback = ?, finished_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (feedback, session_id))
        await db.commit()


async def abandon_session(session_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            UPDATE sessions
            SET status = 'abandoned', finished_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (session_id,))
        await db.commit()


async def get_session_messages(session_id: int) -> list[dict]:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT role, content FROM messages WHERE session_id = ? ORDER BY created_at
        """, (session_id,))
        rows = await cursor.fetchall()
        return [{"role": row["role"], "content": row["content"]} for row in rows]


async def update_user_stats(user_id: int, scenario_id: str, score: int | None = None):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        if score is not None:
            await db.execute("""
                UPDATE user_stats SET
                    total_sessions = total_sessions + 1,
                    completed_sessions = completed_sessions + 1,
                    avg_score = (avg_score * completed_sessions + ?) / (completed_sessions + 1),
                    last_session_at = CURRENT_TIMESTAMP
                WHERE user_id = ?
            """, (score, user_id))
        else:
            await db.execute("""
                UPDATE user_stats SET
                    total_sessions = total_sessions + 1,
                    last_session_at = CURRENT_TIMESTAMP
                WHERE user_id = ?
            """, (user_id,))
        await db.commit()


async def get_user_stats(user_id: int) -> dict | None:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT * FROM user_stats WHERE user_id = ?
        """, (user_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None


async def get_recent_sessions(user_id: int, limit: int = 5) -> list[dict]:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT scenario_id, status, exchanges_count, ai_score, started_at
            FROM sessions
            WHERE user_id = ?
            ORDER BY started_at DESC
            LIMIT ?
        """, (user_id, limit))
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]
