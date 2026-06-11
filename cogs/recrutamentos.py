from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from database import membros as membros_db
from database import recrutamentos as recr_db
from utils.embeds import error_embed, ok_embed
from utils.perms import ensure_hierarchy, require_area


class Recrutamentos(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    recrutamento = app_commands.Group(name="recrutamento", description="Sistema de recrutamentos")

    @recrutamento.command(name="registrar", description="Registra um recrutamento e cria ficha automaticamente")
    @require_area("recrutamentos")
    async def registrar(
        self,
        interaction: discord.Interaction,
        novo_membro: discord.Member,
        nome: str,
        passaporte: str,
    ) -> None:
        if not isinstance(interaction.user, discord.Member):
            return
        recruiter: discord.Member = interaction.user
        if not await ensure_hierarchy(interaction, actor=recruiter, target=novo_membro):
            return

        existing = await membros_db.get_member(self.bot.db, novo_membro.id)
        if existing:
            await interaction.response.send_message(embed=error_embed("Já registrado", "Este membro já possui ficha."), ephemeral=True)
            return

        membros_cog = self.bot.get_cog("Membros")
        if not membros_cog:
            await interaction.response.send_message(embed=error_embed("Erro", "Cog de membros não carregada."), ephemeral=True)
            return

        patente_inicial = await membros_cog._get_default_patente()
        await membros_db.register_member(
            self.bot.db,
            discord_id=novo_membro.id,
            nome=nome,
            passaporte=passaporte,
            patente_tag=str(patente_inicial["tag"]),
            recrutador_discord_id=recruiter.id,
        )
        await recr_db.add_recruitment(self.bot.db, recruiter_discord_id=recruiter.id, member_discord_id=novo_membro.id)
        await membros_cog._set_roles_and_nick(
            novo_membro,
            patente_tag=str(patente_inicial["tag"]),
            nome=nome,
            passaporte=passaporte,
        )

        await interaction.response.send_message(embed=ok_embed("Recrutamento registrado", f"{novo_membro.mention} foi registrado."), ephemeral=True)
        await self.bot.log_action(
            "recrutamentos",
            "registrar",
            actor_id=recruiter.id,
            target_id=novo_membro.id,
            data={"passaporte": passaporte},
        )

    @recrutamento.command(name="historico", description="Mostra o histórico de recrutamentos de um recrutador")
    @require_area("recrutamentos")
    async def historico(self, interaction: discord.Interaction, recrutador: discord.Member | None = None) -> None:
        recruiter = recrutador or interaction.user
        rows = await recr_db.list_recruitments_by_recruiter(self.bot.db, recruiter.id)
        lines = [f"#{r['id']} | membro={r['member_discord_id']} | {r['created_at']}" for r in rows[:20]]
        await interaction.response.send_message(embed=ok_embed("Histórico de recrutamentos", "\n".join(lines) or "Nenhum."), ephemeral=True)

    @recrutamento.command(name="ranking", description="Ranking de recrutadores")
    @require_area("recrutamentos")
    async def ranking(self, interaction: discord.Interaction, mes: str | None = None) -> None:
        rows = await recr_db.ranking_recruiters(self.bot.db, month_prefix=mes)
        out = []
        for i, r in enumerate(rows[:10], start=1):
            out.append(f"{i}. <@{r['recruiter_id']}> — {r['total']}")
        await interaction.response.send_message(embed=ok_embed("Ranking de recrutamentos", "\n".join(out) or "Sem dados."), ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Recrutamentos(bot))

