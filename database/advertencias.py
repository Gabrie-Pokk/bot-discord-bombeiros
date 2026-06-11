from __future__ import annotations

from database.conexao import Database
from utils.time import now_iso


async def add_warning(db: Database, *, member_discord_id: int, motivo: str, actor_discord_id: int) -> int:
    await db.execute(
        "INSERT INTO warnings(member_discord_id, motivo, actor_discord_id, created_at, active) VALUES(?, ?, ?, ?, 1);",
        (member_discord_id, motivo, actor_discord_id, now_iso()),
    )
    row = await db.fetchone("SELECT last_insert_rowid() AS id;")
    return int(row["id"]) if row else 0


async def deactivate_warning(db: Database, warning_id: int) -> None:
    await db.execute("UPDATE warnings SET active = 0 WHERE id = ?;", (warning_id,))


async def list_warnings(db: Database, member_discord_id: int, *, active_only: bool = True) -> list[dict]:
    if active_only:
        rows = await db.fetchall(
            "SELECT * FROM warnings WHERE member_discord_id = ? AND active = 1 ORDER BY id DESC;",
            (member_discord_id,),
        )
    else:
        rows = await db.fetchall(
            "SELECT * FROM warnings WHERE member_discord_id = ? ORDER BY id DESC;",
            (member_discord_id,),
        )
    return [dict(r) for r in rows]

