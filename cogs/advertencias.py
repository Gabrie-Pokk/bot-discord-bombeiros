from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from database import advertencias as adv_db
from database import membros as membros_db
from utils.embeds import error_embed, ok_embed
from utils.perms import ensure_hierarchy, require_area


class Advertencias(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="advertir", description="Aplica uma advertência a um membro")
    @require_area("advertencias")
    async def advertir(self, interaction: discord.Interaction, membro: discord.Member, motivo: str) -> None:
        if not isinstance(interaction.user, discord.Member):
            return
        actor: discord.Member = interaction.user
        if not await ensure_hierarchy(interaction, actor=actor, target=membro):
            return

        ficha = await membros_db.get_member(self.bot.db, membro.id)
        if not ficha:
            await interaction.response.send_message(embed=error_embed("Sem ficha", "O membro ainda não está registrado."), ephemeral=True)
            return

        warning_id = await adv_db.add_warning(self.bot.db, member_discord_id=membro.id, motivo=motivo, actor_discord_id=actor.id)
        await membros_db.add_history(
            self.bot.db,
            member_discord_id=membro.id,
            event_type="advertencia",
            actor_discord_id=actor.id,
            details={"id": warning_id, "motivo": motivo},
        )

        await interaction.response.send_message(embed=ok_embed("Advertência aplicada", f"ID: {warning_id}"), ephemeral=True)
        await self.bot.log_action("advertencias", "advertir", actor_id=actor.id, target_id=membro.id, data={"id": warning_id, "motivo": motivo})

    @app_commands.command(name="remover_advertencia", description="Remove (desativa) uma advertência pelo ID")
    @require_area("advertencias")
    async def remover_advertencia(self, interaction: discord.Interaction, membro: discord.Member, advertencia_id: int, motivo: str | None = None) -> None:
        if not isinstance(interaction.user, discord.Member):
            return
        actor: discord.Member = interaction.user
        if not await ensure_hierarchy(interaction, actor=actor, target=membro):
            return

        await adv_db.deactivate_warning(self.bot.db, advertencia_id)
        await membros_db.add_history(
            self.bot.db,
            member_discord_id=membro.id,
            event_type="remover_advertencia",
            actor_discord_id=actor.id,
            details={"id": advertencia_id, "motivo": motivo},
        )
        await interaction.response.send_message(embed=ok_embed("OK", f"Advertência {advertencia_id} removida."), ephemeral=True)
        await self.bot.log_action("advertencias", "remover_advertencia", actor_id=actor.id, target_id=membro.id, data={"id": advertencia_id, "motivo": motivo})


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Advertencias(bot))

