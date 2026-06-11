from __future__ import annotations

from database.conexao import Database
from utils.time import now_iso


async def add_recruitment(db: Database, *, recruiter_discord_id: int, member_discord_id: int) -> int:
    await db.execute(
        "INSERT INTO recruitments(recruiter_discord_id, member_discord_id, created_at) VALUES(?, ?, ?);",
        (recruiter_discord_id, member_discord_id, now_iso()),
    )
    row = await db.fetchone("SELECT last_insert_rowid() AS id;")
    return int(row["id"]) if row else 0


async def list_recruitments_by_recruiter(db: Database, recruiter_discord_id: int) -> list[dict]:
    rows = await db.fetchall(
        "SELECT * FROM recruitments WHERE recruiter_discord_id = ? ORDER BY id DESC;",
        (recruiter_discord_id,),
    )
    return [dict(r) for r in rows]


async def ranking_recruiters(db: Database, *, month_prefix: str | None = None) -> list[dict]:
    if month_prefix:
        rows = await db.fetchall(
            """
            SELECT recruiter_discord_id AS recruiter_id, COUNT(*) AS total
            FROM recruitments
            WHERE created_at LIKE ?
            GROUP BY recruiter_discord_id
            ORDER BY total DESC;
            """,
            (f"{month_prefix}%",),
        )
    else:
        rows = await db.fetchall(
            """
            SELECT recruiter_discord_id AS recruiter_id, COUNT(*) AS total
            FROM recruitments
            GROUP BY recruiter_discord_id
            ORDER BY total DESC;
            """
        )
    return [dict(r) for r in rows]

