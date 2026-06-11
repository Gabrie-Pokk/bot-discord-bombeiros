from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True)
class BotConfig:
    token: str
    guild_id: int | None
    database_path: str


def load_config() -> BotConfig:
    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "DISCORD_TOKEN não definido. Defina a variável de ambiente DISCORD_TOKEN com o token do bot."
        )

    guild_id_raw = os.getenv("GUILD_ID", "").strip()
    guild_id = int(guild_id_raw) if guild_id_raw else None

    return BotConfig(
        token=token,
        guild_id=guild_id,
        database_path=os.getenv("DATABASE_PATH", "database.db"),
    )


COGS: Final[list[str]] = [
    "cogs.admin",
    "cogs.logs",
    "cogs.membros",
    "cogs.promocoes",
    "cogs.advertencias",
    "cogs.recrutamentos",
    "cogs.cursos",
    "cogs.metas",
    "cogs.pagamentos",
    "cogs.tickets",
]


DEFAULT_SETTINGS: Final[dict[str, str]] = {
    "channel_logs_promocoes": "0",
    "channel_logs_rebaixamentos": "0",
    "channel_logs_demissoes": "0",
    "channel_logs_cursos": "0",
    "channel_logs_recrutamentos": "0",
    "channel_logs_metas": "0",
    "channel_logs_tickets": "0",
    "channel_logs_advertencias": "0",
    "channel_logs_admin": "0",
    "channel_promocoes": "0",
    "channel_registro_cursos": "0",
    "channel_entradas": "0",
    "channel_saidas": "0",
    "channel_painel_metas": "0",
    "channel_painel_tickets": "0",
    "role_cb": "0",
    "role_curso_msc": "0",
    "role_admin": "0",
}


AUTHORIZED_ROLES: Final[dict[str, list[int]]] = {
    "membros": [],
    "promocoes": [],
    "cursos": [],
    "recrutamentos": [],
    "metas": [],
    "tickets": [],
    "advertencias": [],
    "pagamentos": [],
    "admin": [],
}


DEFAULT_PATENTES: Final[list[dict[str, object]]] = [
    {"ordem": 10, "nome": "CAD", "tag": "CAD", "role_id": 0},
    {"ordem": 20, "nome": "CB", "tag": "CB", "role_id": 0},
    {"ordem": 30, "nome": "SGB", "tag": "SGB", "role_id": 0},
    {"ordem": 40, "nome": "TEN", "tag": "TEN", "role_id": 0},
    {"ordem": 50, "nome": "CAP", "tag": "CAP", "role_id": 0},
    {"ordem": 60, "nome": "MAJ", "tag": "MAJ", "role_id": 0},
    {"ordem": 70, "nome": "CEL", "tag": "CEL", "role_id": 0},
]


COURSES: Final[dict[str, dict[str, object]]] = {
    "M.S.C": {"target_rank": "CAD", "cert_role_id": 0, "completion_role_id": 0},
    "APH": {"target_rank": "CB", "cert_role_id": 0, "completion_role_id": 0},
    "Resgate Veicular": {"target_rank": "SGB", "cert_role_id": 0, "completion_role_id": 0},
}


PAYMENT_RULES: Final[dict[str, int]] = {
    "valor_por_salvamento": 100,
    "valor_por_curso_aprovado": 250,
    "valor_por_recrutamento": 200,
}


TICKET_CATEGORIES: Final[list[dict[str, object]]] = [
    {
        "key": "duvidas",
        "label": "Dúvidas",
        "description": "Suporte geral e dúvidas administrativas.",
        "category_channel_id": 0,
    },
    {
        "key": "recursos",
        "label": "Recursos",
        "description": "Revisão de decisões/advertências.",
        "category_channel_id": 0,
    },
]

