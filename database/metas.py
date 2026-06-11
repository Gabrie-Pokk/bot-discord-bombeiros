from __future__ import annotations

from database.conexao import Database
from utils.time import now_iso


async def add_meta(
    db: Database,
    *,
    member_discord_id: int,
    nome: str,
    passaporte: str,
    quantidade_salvamentos: int,
    data_meta: str,
    imagem_url: str,
) -> int:
    await db.execute(
        """
        INSERT INTO metas(member_discord_id, nome, passaporte, quantidade_salvamentos, data_meta, imagem_url, created_at)
        VALUES(?, ?, ?, ?, ?, ?, ?);
        """,
        (member_discord_id, nome, passaporte, quantidade_salvamentos, data_meta, imagem_url, now_iso()),
    )
    row = await db.fetchone("SELECT last_insert_rowid() AS id;")
    return int(row["id"]) if row else 0


async def list_metas(db: Database, member_discord_id: int, *, month_prefix: str | None = None) -> list[dict]:
    if month_prefix:
        rows = await db.fetchall(
            "SELECT * FROM metas WHERE member_discord_id = ? AND data_meta LIKE ? ORDER BY id DESC;",
            (member_discord_id, f"{month_prefix}%"),
        )
    else:
        rows = await db.fetchall("SELECT * FROM metas WHERE member_discord_id = ? ORDER BY id DESC;", (member_discord_id,))
    return [dict(r) for r in rows]


async def ranking_metas(db: Database, *, month_prefix: str | None = None) -> list[dict]:
    if month_prefix:
        rows = await db.fetchall(
            """
            SELECT member_discord_id AS member_id, SUM(quantidade_salvamentos) AS total_salvamentos
            FROM metas
            WHERE data_meta LIKE ?
            GROUP BY member_discord_id
            ORDER BY total_salvamentos DESC;
            """,
            (f"{month_prefix}%",),
        )
    else:
        rows = await db.fetchall(
            """
            SELECT member_discord_id AS member_id, SUM(quantidade_salvamentos) AS total_salvamentos
            FROM metas
            GROUP BY member_discord_id
            ORDER BY total_salvamentos DESC;
            """
        )
    return [dict(r) for r in rows]

