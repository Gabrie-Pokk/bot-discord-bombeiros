from __future__ import annotations

import asyncio

import discord
from discord import app_commands
from discord.ext import commands

from database import membros as membros_db
from database import metas as metas_db
from utils.embeds import error_embed, ok_embed
from utils.perms import require_area


class MetaModal(discord.ui.Modal, title="Registrar Meta"):
    nome = discord.ui.TextInput(label="Nome", max_length=64)
    passaporte = discord.ui.TextInput(label="Passaporte", max_length=32)
    salvamentos = discord.ui.TextInput(label="Quantidade de salvamentos", max_length=6)
    data_meta = discord.ui.TextInput(label="Data (YYYY-MM-DD)", max_length=10)

    def __init__(self, bot: commands.Bot) -> None:
        super().__init__(timeout=300)
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if not interaction.channel or not isinstance(interaction.user, discord.Member):
            return

        try:
            qtd = int(str(self.salvamentos.value).strip())
        except ValueError:
            await interaction.response.send_message(embed=error_embed("Inválido", "Quantidade de salvamentos deve ser um número."), ephemeral=True)
            return
        if qtd <= 0:
            await interaction.response.send_message(embed=error_embed("Inválido", "Quantidade deve ser maior que zero."), ephemeral=True)
            return

        ficha = await membros_db.get_member(self.bot.db, interaction.user.id)
        if not ficha or ficha["status"] != "ATIVO":
            await interaction.response.send_message(embed=error_embed("Sem ficha ativa", "Registre-se antes de enviar metas."), ephemeral=True)
            return

        await interaction.response.send_message(embed=ok_embed("Anexo obrigatório", "Envie o print (imagem) neste canal em até 2 minutos."), ephemeral=True)

        def check(msg: discord.Message) -> bool:
            return msg.author.id == interaction.user.id and msg.channel.id == interaction.channel.id and bool(msg.attachments)

        try:
            msg = await self.bot.wait_for("message", check=check, timeout=120)
        except asyncio.TimeoutError:
            await interaction.followup.send(embed=error_embed("Tempo esgotado", "Nenhum anexo recebido."), ephemeral=True)
            return

        attachment = msg.attachments[0]
        if not attachment.content_type or not attachment.content_type.startswith("image/"):
            await interaction.followup.send(embed=error_embed("Inválido", "O anexo deve ser uma imagem."), ephemeral=True)
            return

        meta_id = await metas_db.add_meta(
            self.bot.db,
            member_discord_id=interaction.user.id,
            nome=str(self.nome.value).strip(),
            passaporte=str(self.passaporte.value).strip(),
            quantidade_salvamentos=qtd,
            data_meta=str(self.data_meta.value).strip(),
            imagem_url=attachment.url,
        )
        await membros_db.increment_saves(self.bot.db, interaction.user.id, qtd)
        await membros_db.add_history(
            self.bot.db,
            member_discord_id=interaction.user.id,
            event_type="meta",
            actor_discord_id=interaction.user.id,
            details={"id": meta_id, "salvamentos": qtd, "data": str(self.data_meta.value).strip()},
        )

        await interaction.followup.send(embed=ok_embed("Meta registrada", f"ID: {meta_id} | +{qtd} salvamentos"), ephemeral=True)
        await self.bot.log_action("metas", "registrar_meta", actor_id=interaction.user.id, target_id=interaction.user.id, data={"meta_id": meta_id, "salvamentos": qtd, "data": str(self.data_meta.value).strip()})


class MetaPanelView(discord.ui.View):
    def __init__(self, bot: commands.Bot) -> None:
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(label="Registrar Meta", style=discord.ButtonStyle.danger, custom_id="metas:registrar")
    async def registrar(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_modal(MetaModal(self.bot))


class Metas(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        bot.add_view(MetaPanelView(bot))

    meta = app_commands.Group(name="meta", description="Sistema de metas")

    @meta.command(name="painel", description="Envia o painel de metas no canal configurado")
    @require_area("metas")
    async def painel(self, interaction: discord.Interaction) -> None:
        channel_id_raw = await self.bot.db.get_setting("channel_painel_metas") or "0"
        channel_id = int(channel_id_raw) if channel_id_raw.isdigit() else 0
        channel = self.bot.get_channel(channel_id) if channel_id else None
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message(embed=error_embed("Configuração", "Defina o canal do painel de metas em /admin set_canal."), ephemeral=True)
            return
        embed = discord.Embed(title="🎯 Metas - Salvamentos", description="Clique no botão para registrar sua meta.", color=0xD32F2F)
        await channel.send(embed=embed, view=MetaPanelView(self.bot))
        await interaction.response.send_message(embed=ok_embed("OK", f"Painel enviado em {channel.mention}"), ephemeral=True)

    @meta.command(name="ficha", description="Mostra metas registradas de um membro")
    @require_area("metas")
    async def ficha(self, interaction: discord.Interaction, membro: discord.Member, mes: str | None = None) -> None:
        rows = await metas_db.list_metas(self.bot.db, membro.id, month_prefix=mes)
        total = sum(int(r["quantidade_salvamentos"]) for r in rows)
        lines = [f"#{r['id']} | {r['data_meta']} | +{r['quantidade_salvamentos']} | {r['imagem_url']}" for r in rows[:10]]
        await interaction.response.send_message(embed=ok_embed(f"Metas de {membro.display_name}", f"Total: {total}\n\n" + ("\n".join(lines) or "Nenhuma.")), ephemeral=True)

    @meta.command(name="ranking", description="Ranking de salvamentos por metas")
    @require_area("metas")
    async def ranking(self, interaction: discord.Interaction, mes: str | None = None) -> None:
        rows = await metas_db.ranking_metas(self.bot.db, month_prefix=mes)
        out = []
        for i, r in enumerate(rows[:10], start=1):
            out.append(f"{i}. <@{r['member_id']}> — {r['total_salvamentos']}")
        await interaction.response.send_message(embed=ok_embed("Ranking de metas", "\n".join(out) or "Sem dados."), ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Metas(bot))

