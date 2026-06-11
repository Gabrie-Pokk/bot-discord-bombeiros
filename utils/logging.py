from __future__ import annotations

import json
from typing import Any

import discord

from utils.time import now_iso


LOG_CHANNEL_SETTING_BY_CATEGORY: dict[str, str] = {
    "promocoes": "channel_logs_promocoes",
    "rebaixamentos": "channel_logs_rebaixamentos",
    "demissoes": "channel_logs_demissoes",
    "cursos": "channel_logs_cursos",
    "recrutamentos": "channel_logs_recrutamentos",
    "metas": "channel_logs_metas",
    "tickets": "channel_logs_tickets",
    "advertencias": "channel_logs_advertencias",
    "admin": "channel_logs_admin",
}


async def log_action(
    bot: discord.Client,
    category: str,
    action: str,
    *,
    actor_id: int,
    target_id: int | None = None,
    data: dict[str, Any] | None = None,
    embed: discord.Embed | None = None,
) -> None:
    payload = data or {}
    payload["action"] = action
    payload["created_at"] = now_iso()

    db = getattr(bot, "db", None)
    if db:
        await db.insert_log(category, action, actor_id=actor_id, target_id=target_id, data=payload)

    setting_key = LOG_CHANNEL_SETTING_BY_CATEGORY.get(category)
    if not setting_key:
        return

    channel_id_raw = "0"
    if db:
        channel_id_raw = await db.get_setting(setting_key) or "0"
    channel_id = int(channel_id_raw) if channel_id_raw.isdigit() else 0
    if not channel_id:
        return

    channel = bot.get_channel(channel_id)
    if not isinstance(channel, discord.TextChannel):
        return

    if embed is None:
        embed = discord.Embed(title=f"Log: {category}", color=0x546E7A)
        embed.add_field(name="Ação", value=action, inline=False)
        embed.add_field(name="Responsável", value=f"<@{actor_id}> ({actor_id})", inline=False)
        if target_id:
            embed.add_field(name="Alvo", value=f"<@{target_id}> ({target_id})", inline=False)
        embed.add_field(name="Dados", value=f"```json\n{json.dumps(payload, ensure_ascii=False)[:1800]}\n```", inline=False)

    await channel.send(embed=embed)

