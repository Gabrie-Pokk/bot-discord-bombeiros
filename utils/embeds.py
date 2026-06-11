from __future__ import annotations

import discord


def base_embed(title: str, description: str | None = None, *, color: int = 0xD32F2F) -> discord.Embed:
    embed = discord.Embed(title=title, description=description, color=color)
    return embed


def ok_embed(title: str, description: str | None = None) -> discord.Embed:
    return base_embed(title, description, color=0x2E7D32)


def error_embed(title: str, description: str | None = None) -> discord.Embed:
    return base_embed(title, description, color=0xC62828)

