from __future__ import annotations

import json
import logging

import discord
from discord import app_commands
from discord.ext import commands

import config
from utils.embeds import ok_embed
from utils.perms import require_area


def _category_choices() -> list[app_commands.Choice[str]]:
    return [
        app_commands.Choice(name="Promoções", value="channel_logs_promocoes"),
        app_commands.Choice(name="Rebaixamentos", value="channel_logs_rebaixamentos"),
        app_commands.Choice(name="Demissões", value="channel_logs_demissoes"),
        app_commands.Choice(name="Cursos", value="channel_logs_cursos"),
        app_commands.Choice(name="Recrutamentos", value="channel_logs_recrutamentos"),
        app_commands.Choice(name="Metas", value="channel_logs_metas"),
        app_commands.Choice(name="Tickets", value="channel_logs_tickets"),
        app_commands.Choice(name="Advertências", value="channel_logs_advertencias"),
        app_commands.Choice(name="Administração", value="channel_logs_admin"),
        app_commands.Choice(name="Canal Promoções", value="channel_promocoes"),
        app_commands.Choice(name="Registro Cursos", value="channel_registro_cursos"),
        app_commands.Choice(name="Entradas", value="channel_entradas"),
        app_commands.Choice(name="Saídas", value="channel_saidas"),
        app_commands.Choice(name="Painel Metas", value="channel_painel_metas"),
        app_commands.Choice(name="Painel Tickets", value="channel_painel_tickets"),
    ]


def _area_choices() -> list[app_commands.Choice[str]]:
    return [
        app_commands.Choice(name="Membros", value="membros"),
        app_commands.Choice(name="Promoções", value="promocoes"),
        app_commands.Choice(name="Cursos", value="cursos"),
        app_commands.Choice(name="Recrutamentos", value="recrutamentos"),
        app_commands.Choice(name="Metas", value="metas"),
        app_commands.Choice(name="Tickets", value="tickets"),
        app_commands.Choice(name="Advertências", value="advertencias"),
        app_commands.Choice(name="Pagamentos", value="pagamentos"),
        app_commands.Choice(name="Administração", value="admin"),
    ]


class Admin(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.log = logging.getLogger("cogs.admin")

    admin = app_commands.Group(name="admin", description="Administração do bot")

    @admin.command(name="set_canal", description="Configura canais do bot (logs, painéis, etc.)")
    @app_commands.choices(categoria=_category_choices())
    @require_area("admin")
    async def set_canal(
        self,
        interaction: discord.Interaction,
        categoria: app_commands.Choice[str],
        canal: discord.TextChannel,
    ) -> None:
        await self.bot.db.set_setting(categoria.value, str(canal.id))
        await interaction.response.send_message(
            embed=ok_embed("Canal configurado", f"{categoria.name}: {canal.mention}"),
            ephemeral=True,
        )
        await self.bot.log_action("admin", "set_canal", actor_id=interaction.user.id, data={"key": categoria.value, "channel_id": canal.id})

    @admin.command(name="set_admin_role", description="Define o cargo mestre de administração do bot")
    @require_area("admin")
    async def set_admin_role(self, interaction: discord.Interaction, cargo: discord.Role) -> None:
        await self.bot.db.set_setting("role_admin", str(cargo.id))
        await interaction.response.send_message(embed=ok_embed("OK", f"Cargo admin: {cargo.mention}"), ephemeral=True)

    @admin.command(name="add_role_permissao", description="Autoriza um cargo a usar comandos de uma área")
    @app_commands.choices(area=_area_choices())
    @require_area("admin")
    async def add_role_permissao(
        self,
        interaction: discord.Interaction,
        area: app_commands.Choice[str],
        cargo: discord.Role,
    ) -> None:
        key = f"auth_roles_{area.value}"
        raw = await self.bot.db.get_setting(key) or "[]"
        try:
            data = json.loads(raw)
            if not isinstance(data, list):
                data = []
        except json.JSONDecodeError:
            data = []
        if cargo.id not in data:
            data.append(cargo.id)
        await self.bot.db.set_setting(key, json.dumps(data))
        await interaction.response.send_message(embed=ok_embed("OK", f"Cargo autorizado em {area.name}: {cargo.mention}"), ephemeral=True)
        await self.bot.log_action("admin", "add_role_permissao", actor_id=interaction.user.id, data={"area": area.value, "role_id": cargo.id})

    @admin.command(name="patente_add", description="Adiciona/atualiza uma patente")
    @require_area("admin")
    async def patente_add(
        self,
        interaction: discord.Interaction,
        ordem: int,
        nome: str,
        tag: str,
        cargo: discord.Role | None = None,
    ) -> None:
        await self.bot.db.execute(
            "INSERT INTO patentes(ordem, nome, tag, role_id) VALUES(?, ?, ?, ?) ON CONFLICT(ordem) DO UPDATE SET nome=excluded.nome, tag=excluded.tag, role_id=excluded.role_id;",
            (ordem, nome, tag, cargo.id if cargo else 0),
        )
        await interaction.response.send_message(embed=ok_embed("OK", f"Patente {tag} (ordem {ordem}) salva."), ephemeral=True)
        await self.bot.log_action("admin", "patente_add", actor_id=interaction.user.id, data={"ordem": ordem, "nome": nome, "tag": tag, "role_id": cargo.id if cargo else 0})

    @admin.command(name="patente_list", description="Lista patentes configuradas")
    @require_area("admin")
    async def patente_list(self, interaction: discord.Interaction) -> None:
        rows = await self.bot.db.fetchall("SELECT ordem, nome, tag, role_id FROM patentes ORDER BY ordem;")
        desc = "\n".join(f"{r['ordem']} - {r['tag']} ({r['nome']}) | role_id={r['role_id']}" for r in rows) or "Nenhuma patente."
        await interaction.response.send_message(embed=ok_embed("Patentes", desc), ephemeral=True)

    @admin.command(name="patente_remove", description="Remove uma patente pela ordem")
    @require_area("admin")
    async def patente_remove(self, interaction: discord.Interaction, ordem: int) -> None:
        await self.bot.db.execute("DELETE FROM patentes WHERE ordem = ?;", (ordem,))
        await interaction.response.send_message(embed=ok_embed("OK", f"Patente removida (ordem {ordem})."), ephemeral=True)
        await self.bot.log_action("admin", "patente_remove", actor_id=interaction.user.id, data={"ordem": ordem})

    @admin.command(name="reload", description="Recarrega uma cog")
    @require_area("admin")
    async def reload(self, interaction: discord.Interaction, extensao: str) -> None:
        try:
            await self.bot.reload_extension(extensao)
        except Exception as exc:
            await interaction.response.send_message(f"Falha ao recarregar: {exc}", ephemeral=True)
            return
        await interaction.response.send_message(embed=ok_embed("OK", f"Recarregado: {extensao}"), ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Admin(bot))
