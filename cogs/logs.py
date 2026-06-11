from __future__ import annotations

import logging

import discord
from discord.ext import commands

from utils.time import now_iso


class Logs(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.log = logging.getLogger("cogs.logs")

    async def _send_simple(self, setting_key: str, embed: discord.Embed) -> None:
        channel_id_raw = await self.bot.db.get_setting(setting_key) or "0"
        if not channel_id_raw.isdigit():
            return
        channel_id = int(channel_id_raw)
        if not channel_id:
            return
        channel = self.bot.get_channel(channel_id)
        if isinstance(channel, discord.TextChannel):
            await channel.send(embed=embed)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        embed = discord.Embed(title="Entrada no servidor", color=0x2E7D32)
        embed.add_field(name="Usuário", value=f"{member} ({member.id})", inline=False)
        embed.add_field(name="Data/Hora", value=now_iso(), inline=False)
        await self._send_simple("channel_entradas", embed)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        embed = discord.Embed(title="Saída do servidor", color=0xC62828)
        embed.add_field(name="Usuário", value=f"{member} ({member.id})", inline=False)
        embed.add_field(name="Data/Hora", value=now_iso(), inline=False)
        await self._send_simple("channel_saidas", embed)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Logs(bot))

