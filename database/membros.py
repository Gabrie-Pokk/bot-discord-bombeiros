from __future__ import annotations

import json
from typing import Any

from database.conexao import Database
from utils.time import now_iso


async def get_member(db: Database, discord_id: int) -> dict[str, Any] | None:
    row = await db.fetchone("SELECT * FROM members WHERE discord_id = ?;", (discord_id,))
    return dict(row) if row else None


async def register_member(
    db: Database,
    *,
    discord_id: int,
    nome: str,
    passaporte: str,
    patente_tag: str,
    data_ingresso: str | None = None,
    recrutador_discord_id: int | None = None,
) -> None:
    await db.execute(
        """
        INSERT INTO members(discord_id, nome, passaporte, patente_tag, data_ingresso, recrutador_discord_id, status, total_salvamentos)
        VALUES(?, ?, ?, ?, ?, ?, 'ATIVO', 0);
        """,
        (discord_id, nome, passaporte, patente_tag, data_ingresso or now_iso(), recrutador_discord_id),
    )
    await add_history(
        db,
        member_discord_id=discord_id,
        event_type="registro",
        actor_discord_id=recrutador_discord_id or discord_id,
        details={"patente": patente_tag, "passaporte": passaporte},
    )


async def update_rank(db: Database, discord_id: int, patente_tag: str) -> None:
    await db.execute("UPDATE members SET patente_tag = ? WHERE discord_id = ?;", (patente_tag, discord_id))


async def update_status(db: Database, discord_id: int, status: str) -> None:
    await db.execute("UPDATE members SET status = ? WHERE discord_id = ?;", (status, discord_id))


async def increment_saves(db: Database, discord_id: int, delta: int) -> None:
    await db.execute(
        "UPDATE members SET total_salvamentos = total_salvamentos + ? WHERE discord_id = ?;",
        (delta, discord_id),
    )


async def add_history(
    db: Database,
    *,
    member_discord_id: int,
    event_type: str,
    actor_discord_id: int,
    details: dict[str, Any],
) -> None:
    await db.execute(
        "INSERT INTO member_history(member_discord_id, event_type, details_json, created_at, actor_discord_id) VALUES(?, ?, ?, ?, ?);",
        (member_discord_id, event_type, json.dumps(details, ensure_ascii=False), now_iso(), actor_discord_id),
    )


async def list_history(db: Database, member_discord_id: int, limit: int = 20) -> list[dict[str, Any]]:
    rows = await db.fetchall(
        "SELECT * FROM member_history WHERE member_discord_id = ? ORDER BY id DESC LIMIT ?;",
        (member_discord_id, limit),
    )
    out: list[dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        try:
            item["details"] = json.loads(item.pop("details_json"))
        except json.JSONDecodeError:
            item["details"] = {"raw": item.get("details_json")}
        out.append(item)
    return out


async def list_members(db: Database) -> list[dict[str, Any]]:
    rows = await db.fetchall("SELECT * FROM members ORDER BY patente_tag, nome;")
    return [dict(r) for r in rows]

