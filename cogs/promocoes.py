from __future__ import annotations

import discord
from discord.ext import commands

from utils.time import now_iso


class Promocoes(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def announce(
        self,
        *,
        membro: discord.Member,
        nova_patente: str,
        actor: discord.Member,
        motivo: str,
    ) -> None:
        channel_id_raw = await self.bot.db.get_setting("channel_promocoes") or "0"
        if not channel_id_raw.isdigit():
            return
        channel_id = int(channel_id_raw)
        if not channel_id:
            return
        channel = self.bot.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel):
            return

        embed = discord.Embed(title="🚒 PROMOÇÃO", color=0xD32F2F)
        embed.add_field(name="Membro", value=f"{membro.mention} ({membro.id})", inline=False)
        embed.add_field(name="Nova patente", value=nova_patente, inline=True)
        embed.add_field(name="Promovido por", value=f"{actor.mention} ({actor.id})", inline=True)
        embed.add_field(name="Motivo", value=motivo, inline=False)
        embed.add_field(name="Data", value=now_iso(), inline=False)
        await channel.send(embed=embed)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Promocoes(bot))

