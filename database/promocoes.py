from __future__ import annotations

from database.conexao import Database
from database.membros import add_history


async def register_promotion(
    db: Database,
    *,
    member_discord_id: int,
    old_patente: str,
    new_patente: str,
    motivo: str,
    actor_discord_id: int,
) -> None:
    await add_history(
        db,
        member_discord_id=member_discord_id,
        event_type="promocao",
        actor_discord_id=actor_discord_id,
        details={"de": old_patente, "para": new_patente, "motivo": motivo},
    )


async def register_demotion(
    db: Database,
    *,
    member_discord_id: int,
    old_patente: str,
    new_patente: str,
    motivo: str,
    actor_discord_id: int,
) -> None:
    await add_history(
        db,
        member_discord_id=member_discord_id,
        event_type="rebaixamento",
        actor_discord_id=actor_discord_id,
        details={"de": old_patente, "para": new_patente, "motivo": motivo},
    )

