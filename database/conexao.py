from __future__ import annotations

import json
from typing import Any

import aiosqlite


class Database:
    def __init__(self, path: str) -> None:
        self.path = path
        self._conn: aiosqlite.Connection | None = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if not self._conn:
            raise RuntimeError("Banco de dados não conectado.")
        return self._conn

    async def connect(self) -> None:
        if self._conn:
            return
        self._conn = await aiosqlite.connect(self.path)
        await self._conn.execute("PRAGMA foreign_keys = ON;")
        self._conn.row_factory = aiosqlite.Row
        await self.init_schema()

    async def close(self) -> None:
        if not self._conn:
            return
        await self._conn.close()
        self._conn = None

    async def init_schema(self) -> None:
        await self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS patentes (
                ordem INTEGER NOT NULL,
                nome TEXT NOT NULL,
                tag TEXT NOT NULL,
                role_id INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (ordem)
            );

            CREATE TABLE IF NOT EXISTS members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                discord_id INTEGER NOT NULL UNIQUE,
                nome TEXT NOT NULL,
                passaporte TEXT NOT NULL,
                patente_tag TEXT NOT NULL,
                data_ingresso TEXT NOT NULL,
                recrutador_discord_id INTEGER,
                status TEXT NOT NULL,
                total_salvamentos INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS member_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                member_discord_id INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                details_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                actor_discord_id INTEGER NOT NULL,
                FOREIGN KEY (member_discord_id) REFERENCES members(discord_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS warnings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                member_discord_id INTEGER NOT NULL,
                motivo TEXT NOT NULL,
                actor_discord_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                FOREIGN KEY (member_discord_id) REFERENCES members(discord_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS recruitments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recruiter_discord_id INTEGER NOT NULL,
                member_discord_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (member_discord_id) REFERENCES members(discord_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS course_instances (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_discord_id INTEGER NOT NULL,
                instructor_discord_id INTEGER NOT NULL,
                course_name TEXT NOT NULL,
                status TEXT NOT NULL,
                started_at TEXT NOT NULL,
                finished_at TEXT,
                FOREIGN KEY (student_discord_id) REFERENCES members(discord_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS metas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                member_discord_id INTEGER NOT NULL,
                nome TEXT NOT NULL,
                passaporte TEXT NOT NULL,
                quantidade_salvamentos INTEGER NOT NULL,
                data_meta TEXT NOT NULL,
                imagem_url TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (member_discord_id) REFERENCES members(discord_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                member_discord_id INTEGER NOT NULL,
                mes TEXT NOT NULL,
                metas_valor INTEGER NOT NULL,
                cursos_valor INTEGER NOT NULL,
                recrutamentos_valor INTEGER NOT NULL,
                bonus_valor INTEGER NOT NULL,
                total_valor INTEGER NOT NULL,
                calculated_at TEXT NOT NULL,
                actor_discord_id INTEGER NOT NULL,
                FOREIGN KEY (member_discord_id) REFERENCES members(discord_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_id INTEGER NOT NULL UNIQUE,
                opener_discord_id INTEGER NOT NULL,
                assignee_discord_id INTEGER,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                closed_at TEXT
            );

            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                action TEXT NOT NULL,
                actor_discord_id INTEGER NOT NULL,
                target_discord_id INTEGER,
                data_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        await self.conn.commit()

    async def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        await self.conn.execute(sql, params)
        await self.conn.commit()

    async def fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> aiosqlite.Row | None:
        async with self.conn.execute(sql, params) as cursor:
            return await cursor.fetchone()

    async def fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[aiosqlite.Row]:
        async with self.conn.execute(sql, params) as cursor:
            rows = await cursor.fetchall()
            return list(rows)

    async def get_setting(self, key: str) -> str | None:
        row = await self.fetchone("SELECT value FROM settings WHERE key = ?;", (key,))
        return row["value"] if row else None

    async def set_setting(self, key: str, value: str) -> None:
        await self.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value;",
            (key, value),
        )

    async def insert_log(
        self,
        category: str,
        action: str,
        *,
        actor_id: int,
        target_id: int | None,
        data: dict[str, Any],
    ) -> None:
        await self.execute(
            "INSERT INTO logs(category, action, actor_discord_id, target_discord_id, data_json, created_at) VALUES(?, ?, ?, ?, ?, ?);",
            (
                category,
                action,
                actor_id,
                target_id,
                json.dumps(data, ensure_ascii=False),
                data.get("created_at"),
            ),
        )

