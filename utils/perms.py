from __future__ import annotations

import json
from collections.abc import Callable
from typing import TypeVar

import discord
from discord import app_commands

import config
from utils.embeds import error_embed

T = TypeVar("T")


async def get_authorized_role_ids(bot: discord.Client, area: str) -> list[int]:
    role_ids: list[int] = list(config.AUTHORIZED_ROLES.get(area, []))
    db = getattr(bot, "db", None)
    if not db:
        return role_ids

    raw = await db.get_setting(f"auth_roles_{area}")
    if not raw:
        return role_ids

    try:
        data = json.loads(raw)
        if isinstance(data, list):
            for item in data:
                if isinstance(item, int) and item not in role_ids:
                    role_ids.append(item)
    except json.JSONDecodeError:
        for part in raw.split(","):
            part = part.strip()
            if part.isdigit():
                value = int(part)
                if value not in role_ids:
                    role_ids.append(value)
    return role_ids


def has_any_role(member: discord.Member, role_ids: list[int]) -> bool:
    if not role_ids:
        return False
    member_roles = {r.id for r in member.roles}
    return any(rid in member_roles for rid in role_ids)


def is_higher_than(actor: discord.Member, target: discord.Member) -> bool:
    if actor.guild.owner_id == actor.id:
        return True
    if actor.top_role >= target.top_role:
        return True
    return False


def require_area(area: str) -> Callable[[T], T]:
    def decorator(func: T) -> T:
        async def predicate(interaction: discord.Interaction) -> bool:
            if not isinstance(interaction.user, discord.Member):
                return False

            member: discord.Member = interaction.user
            role_ids = await get_authorized_role_ids(interaction.client, area)
            admin_role_id = int(await interaction.client.db.get_setting("role_admin") or "0")
            is_admin = admin_role_id and any(r.id == admin_role_id for r in member.roles)

            if member.guild_permissions.administrator:
                return True

            if is_admin or has_any_role(member, role_ids):
                return True

            try:
                await interaction.response.send_message(
                    embed=error_embed("Sem permissão", "Você não possui permissão para usar este comando."),
                    ephemeral=True,
                )
            except discord.InteractionResponded:
                await interaction.followup.send(
                    embed=error_embed("Sem permissão", "Você não possui permissão para usar este comando."),
                    ephemeral=True,
                )

            logger = getattr(interaction.client, "log_action", None)
            if logger:
                await interaction.client.log_action(
                    "admin",
                    "tentativa_sem_permissao",
                    actor_id=member.id,
                    data={"area": area, "command": interaction.command.name if interaction.command else None},
                )
            return False

        wrapped = app_commands.check(predicate)(func)  # type: ignore[arg-type]
        return wrapped

    return decorator


async def ensure_hierarchy(
    interaction: discord.Interaction, *, actor: discord.Member, target: discord.Member
) -> bool:
    if actor.id == target.id:
        return True
    if is_higher_than(actor, target):
        return True
    await interaction.response.send_message(
        embed=error_embed(
            "Ação bloqueada",
            "Você não pode executar esta ação em um membro com cargo igual/superior ao seu.",
        ),
        ephemeral=True,
    )
    return False
