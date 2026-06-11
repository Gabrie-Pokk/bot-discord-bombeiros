from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

import config
from utils.embeds import error_embed, ok_embed
from utils.perms import get_authorized_role_ids, has_any_role, require_area
from utils.time import now_iso
from utils.transcript import build_transcript_file


def _ticket_categories() -> list[discord.SelectOption]:
    out: list[discord.SelectOption] = []
    for cat in config.TICKET_CATEGORIES:
        out.append(
            discord.SelectOption(
                label=str(cat["label"]),
                description=str(cat.get("description") or "")[:100],
                value=str(cat["key"]),
            )
        )
    return out[:25]


class TicketCategorySelect(discord.ui.Select):
    def __init__(self, bot: commands.Bot) -> None:
        super().__init__(placeholder="Selecione a categoria", options=_ticket_categories(), min_values=1, max_values=1, custom_id="tickets:category_select")
        self.bot = bot

    async def callback(self, interaction: discord.Interaction) -> None:
        if not isinstance(interaction.user, discord.Member) or not interaction.guild:
            return

        selected = self.values[0]
        category_cfg = next((c for c in config.TICKET_CATEGORIES if c["key"] == selected), None)
        if not category_cfg:
            await interaction.response.send_message(embed=error_embed("Inválido", "Categoria não configurada."), ephemeral=True)
            return

        category_id = int(category_cfg.get("category_channel_id", 0) or 0)
        category = interaction.guild.get_channel(category_id) if category_id else None
        if not isinstance(category, discord.CategoryChannel):
            await interaction.response.send_message(embed=error_embed("Configuração", "Categoria do ticket não configurada."), ephemeral=True)
            return

        authorized_role_ids = await get_authorized_role_ids(self.bot, "tickets")
        role_admin_id = int(await self.bot.db.get_setting("role_admin") or "0")
        support_roles = []
        for rid in set(authorized_role_ids + ([role_admin_id] if role_admin_id else [])):
            role = interaction.guild.get_role(rid)
            if role:
                support_roles.append(role)

        overwrites: dict[discord.abc.Snowflake, discord.PermissionOverwrite] = {
            interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True),
        }
        for r in support_roles:
            overwrites[r] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, manage_channels=True)

        channel_name = f"ticket-{interaction.user.name}".lower().replace(" ", "-")[:80]
        channel = await interaction.guild.create_text_channel(
            name=channel_name,
            category=category,
            overwrites=overwrites,
            topic=f"Ticket de {interaction.user} ({interaction.user.id}) | {selected}",
            reason="Abertura de ticket",
        )

        await self.bot.db.execute(
            "INSERT INTO tickets(channel_id, opener_discord_id, assignee_discord_id, status, created_at) VALUES(?, ?, NULL, 'OPEN', ?);",
            (channel.id, interaction.user.id, now_iso()),
        )
        row = await self.bot.db.fetchone("SELECT id FROM tickets WHERE channel_id = ?;", (channel.id,))
        ticket_id = int(row["id"]) if row else 0

        view = TicketManageView(self.bot, ticket_id=ticket_id)
        self.bot.add_view(view)

        embed = discord.Embed(title=f"🎫 Ticket #{ticket_id}", color=0x546E7A)
        embed.add_field(name="Solicitante", value=f"{interaction.user.mention} ({interaction.user.id})", inline=False)
        embed.add_field(name="Categoria", value=str(category_cfg["label"]), inline=False)
        embed.add_field(name="Status", value="Aberto", inline=False)
        await channel.send(content=interaction.user.mention, embed=embed, view=view)

        await interaction.response.send_message(embed=ok_embed("Ticket criado", f"Canal: {channel.mention}"), ephemeral=True)
        await self.bot.log_action("tickets", "abrir_ticket", actor_id=interaction.user.id, target_id=interaction.user.id, data={"ticket_id": ticket_id, "channel_id": channel.id, "categoria": selected})


class TicketOpenView(discord.ui.View):
    def __init__(self, bot: commands.Bot) -> None:
        super().__init__(timeout=180)
        self.bot = bot
        self.add_item(TicketCategorySelect(bot))


class TicketPanelView(discord.ui.View):
    def __init__(self, bot: commands.Bot) -> None:
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(label="Abrir Ticket", style=discord.ButtonStyle.primary, custom_id="tickets:open")
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_message(embed=ok_embed("Ticket", "Selecione a categoria do ticket."), view=TicketOpenView(self.bot), ephemeral=True)


class TicketManageView(discord.ui.View):
    def __init__(self, bot: commands.Bot, *, ticket_id: int) -> None:
        super().__init__(timeout=None)
        self.bot = bot
        self.ticket_id = ticket_id

        self.assumir.custom_id = f"tickets:assumir:{ticket_id}"
        self.fechar.custom_id = f"tickets:fechar:{ticket_id}"

    @discord.ui.button(label="Assumir Ticket", style=discord.ButtonStyle.success, custom_id="tickets:assumir:0")
    async def assumir(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not isinstance(interaction.user, discord.Member) or not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
            return

        authorized_role_ids = await get_authorized_role_ids(self.bot, "tickets")
        role_admin_id = int(await self.bot.db.get_setting("role_admin") or "0")
        is_admin = role_admin_id and any(r.id == role_admin_id for r in interaction.user.roles)
        if not (is_admin or has_any_role(interaction.user, authorized_role_ids)):
            await interaction.response.send_message(embed=error_embed("Sem permissão", "Você não pode assumir tickets."), ephemeral=True)
            return

        row = await self.bot.db.fetchone("SELECT assignee_discord_id, status FROM tickets WHERE id = ?;", (self.ticket_id,))
        if not row:
            await interaction.response.send_message(embed=error_embed("Erro", "Ticket não encontrado."), ephemeral=True)
            return
        if row["status"] != "OPEN":
            await interaction.response.send_message(embed=error_embed("Fechado", "Este ticket já foi fechado."), ephemeral=True)
            return
        if row["assignee_discord_id"]:
            await interaction.response.send_message(embed=error_embed("Já assumido", "Este ticket já possui responsável."), ephemeral=True)
            return

        await self.bot.db.execute(
            "UPDATE tickets SET assignee_discord_id = ? WHERE id = ? AND assignee_discord_id IS NULL;",
            (interaction.user.id, self.ticket_id),
        )
        await interaction.response.send_message(embed=ok_embed("Assumido", f"Responsável: {interaction.user.mention}"), ephemeral=False)
        await self.bot.log_action("tickets", "assumir_ticket", actor_id=interaction.user.id, data={"ticket_id": self.ticket_id})

    @discord.ui.button(label="Fechar Ticket", style=discord.ButtonStyle.danger, custom_id="tickets:fechar:0")
    async def fechar(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not isinstance(interaction.user, discord.Member) or not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
            return

        row = await self.bot.db.fetchone("SELECT opener_discord_id, assignee_discord_id, status FROM tickets WHERE id = ?;", (self.ticket_id,))
        if not row:
            await interaction.response.send_message(embed=error_embed("Erro", "Ticket não encontrado."), ephemeral=True)
            return
        if row["status"] != "OPEN":
            await interaction.response.send_message(embed=error_embed("Já fechado", "Este ticket já foi fechado."), ephemeral=True)
            return

        opener_id = int(row["opener_discord_id"])
        assignee_id = int(row["assignee_discord_id"] or 0)

        authorized_role_ids = await get_authorized_role_ids(self.bot, "tickets")
        role_admin_id = int(await self.bot.db.get_setting("role_admin") or "0")
        is_admin = role_admin_id and any(r.id == role_admin_id for r in interaction.user.roles)
        is_support = has_any_role(interaction.user, authorized_role_ids)

        if interaction.user.id not in {opener_id, assignee_id} and not (is_admin or is_support):
            await interaction.response.send_message(embed=error_embed("Sem permissão", "Você não pode fechar este ticket."), ephemeral=True)
            return

        await self.bot.db.execute("UPDATE tickets SET status='CLOSED', closed_at=? WHERE id=?;", (now_iso(), self.ticket_id))

        transcript = await build_transcript_file(interaction.channel)

        embed = discord.Embed(title=f"Ticket #{self.ticket_id} fechado", color=0xC62828)
        embed.add_field(name="Canal", value=f"{interaction.channel.name} ({interaction.channel.id})", inline=False)
        embed.add_field(name="Solicitante", value=f"<@{opener_id}> ({opener_id})", inline=False)
        embed.add_field(name="Responsável", value=f"<@{assignee_id}> ({assignee_id})" if assignee_id else "-", inline=False)
        embed.add_field(name="Fechado por", value=f"{interaction.user.mention} ({interaction.user.id})", inline=False)
        embed.add_field(name="Data", value=now_iso(), inline=False)

        channel_id_raw = await self.bot.db.get_setting("channel_logs_tickets") or "0"
        channel_id = int(channel_id_raw) if channel_id_raw.isdigit() else 0
        log_channel = self.bot.get_channel(channel_id) if channel_id else None
        if isinstance(log_channel, discord.TextChannel):
            await log_channel.send(embed=embed, file=transcript)

        await interaction.response.send_message(embed=ok_embed("Fechado", "Transcript gerado e enviado aos logs."), ephemeral=True)
        await self.bot.log_action("tickets", "fechar_ticket", actor_id=interaction.user.id, data={"ticket_id": self.ticket_id})

        try:
            await interaction.channel.edit(locked=True, reason="Ticket fechado")
        except discord.Forbidden:
            pass


class Tickets(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        bot.add_view(TicketPanelView(bot))

    async def cog_load(self) -> None:
        rows = await self.bot.db.fetchall("SELECT id FROM tickets WHERE status = 'OPEN';")
        for r in rows:
            self.bot.add_view(TicketManageView(self.bot, ticket_id=int(r["id"])))

    ticket = app_commands.Group(name="ticket", description="Sistema de tickets")

    @ticket.command(name="painel", description="Envia o painel de tickets no canal configurado")
    @require_area("tickets")
    async def painel(self, interaction: discord.Interaction) -> None:
        channel_id_raw = await self.bot.db.get_setting("channel_painel_tickets") or "0"
        channel_id = int(channel_id_raw) if channel_id_raw.isdigit() else 0
        channel = self.bot.get_channel(channel_id) if channel_id else None
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message(embed=error_embed("Configuração", "Defina o canal do painel de tickets em /admin set_canal."), ephemeral=True)
            return

        embed = discord.Embed(title="🎫 Tickets - Suporte", description="Clique em Abrir Ticket e selecione a categoria.", color=0x546E7A)
        await channel.send(embed=embed, view=TicketPanelView(self.bot))
        await interaction.response.send_message(embed=ok_embed("OK", f"Painel enviado em {channel.mention}"), ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Tickets(bot))
