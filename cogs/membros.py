from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

import aiosqlite
import discord
from discord import app_commands
from discord.ext import commands

from database import membros as membros_db
from database import promocoes as promocoes_db
from utils.embeds import error_embed, ok_embed
from utils.nickname import build_nickname
from utils.perms import ensure_hierarchy, require_area
from utils.time import now_iso


class Membros(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.log = logging.getLogger("cogs.membros")

    async def _get_patentes(self) -> list[dict[str, Any]]:
        rows = await self.bot.db.fetchall("SELECT ordem, nome, tag, role_id FROM patentes ORDER BY ordem;")
        return [dict(r) for r in rows]

    async def _get_patente(self, tag: str) -> dict[str, Any] | None:
        row = await self.bot.db.fetchone("SELECT ordem, nome, tag, role_id FROM patentes WHERE tag = ?;", (tag,))
        return dict(row) if row else None

    async def _get_default_patente(self) -> dict[str, Any]:
        row = await self.bot.db.fetchone("SELECT ordem, nome, tag, role_id FROM patentes ORDER BY ordem LIMIT 1;")
        if not row:
            return {"ordem": 0, "nome": "CAD", "tag": "CAD", "role_id": 0}
        return dict(row)

    async def _rank_order(self, tag: str) -> int:
        row = await self.bot.db.fetchone("SELECT ordem FROM patentes WHERE tag = ?;", (tag,))
        return int(row["ordem"]) if row else 0

    async def _set_roles_and_nick(self, member: discord.Member, *, patente_tag: str, nome: str, passaporte: str) -> None:
        patentes = await self._get_patentes()
        patente = await self._get_patente(patente_tag)

        to_remove = [member.guild.get_role(int(p["role_id"])) for p in patentes if int(p.get("role_id", 0) or 0)]
        to_remove = [r for r in to_remove if r and r in member.roles]
        if to_remove:
            await member.remove_roles(*to_remove, reason="Sincronização de patente")

        if patente and int(patente.get("role_id", 0) or 0):
            role = member.guild.get_role(int(patente["role_id"]))
            if role and role not in member.roles:
                await member.add_roles(role, reason="Atualização de patente")

        role_cb = int(await self.bot.db.get_setting("role_cb") or "0")
        role_msc = int(await self.bot.db.get_setting("role_curso_msc") or "0")
        if role_cb:
            r = member.guild.get_role(role_cb)
            if r and r not in member.roles:
                await member.add_roles(r, reason="Cargo padrão CB")
        if role_msc:
            r = member.guild.get_role(role_msc)
            if r and r not in member.roles:
                await member.add_roles(r, reason="Cargo padrão M.S.C")

        try:
            await member.edit(nick=build_nickname(patente_tag, nome, passaporte), reason="Atualização de ficha")
        except discord.Forbidden:
            self.log.warning("Sem permissão para editar apelido de %s", member.id)

    async def patente_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        rows = await self.bot.db.fetchall(
            "SELECT tag, nome FROM patentes WHERE tag LIKE ? OR nome LIKE ? ORDER BY ordem LIMIT 25;",
            (f"%{current}%", f"%{current}%"),
        )
        return [app_commands.Choice(name=f"{r['tag']} - {r['nome']}", value=str(r["tag"])) for r in rows]

    @app_commands.command(name="registrar", description="Registra um membro no Corpo de Bombeiros (cria ficha + cargos + apelido)")
    @require_area("membros")
    async def registrar(
        self,
        interaction: discord.Interaction,
        membro: discord.Member,
        nome: str,
        passaporte: str,
        recrutador: discord.Member | None = None,
    ) -> None:
        if not isinstance(interaction.user, discord.Member):
            return
        actor: discord.Member = interaction.user
        if not await ensure_hierarchy(interaction, actor=actor, target=membro):
            return

        existing = await membros_db.get_member(self.bot.db, membro.id)
        if existing:
            await interaction.response.send_message(embed=error_embed("Já registrado", "Este membro já possui ficha."), ephemeral=True)
            return

        patente_inicial = await self._get_default_patente()
        try:
            await membros_db.register_member(
                self.bot.db,
                discord_id=membro.id,
                nome=nome,
                passaporte=passaporte,
                patente_tag=str(patente_inicial["tag"]),
                recrutador_discord_id=recrutador.id if recrutador else actor.id,
            )
        except aiosqlite.IntegrityError:
            await interaction.response.send_message(
                embed=error_embed("Erro", "Falha ao registrar (passaporte/Discord ID já existe)."),
                ephemeral=True,
            )
            return

        try:
            await self._set_roles_and_nick(membro, patente_tag=str(patente_inicial["tag"]), nome=nome, passaporte=passaporte)
        except discord.Forbidden:
            await interaction.response.send_message(
                embed=ok_embed("Registrado", "Ficha criada, porém não consegui aplicar cargos/apelido (permissões insuficientes)."),
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(embed=ok_embed("Registrado", f"Ficha criada para {membro.mention}."), ephemeral=True)

        await self.bot.log_action(
            "admin",
            "registrar",
            actor_id=actor.id,
            target_id=membro.id,
            data={"passaporte": passaporte, "patente": patente_inicial["tag"], "recrutador": recrutador.id if recrutador else actor.id},
        )

    @app_commands.command(name="ficha", description="Mostra a ficha completa de um membro")
    @require_area("membros")
    async def ficha(self, interaction: discord.Interaction, membro: discord.Member) -> None:
        info = await membros_db.get_member(self.bot.db, membro.id)
        if not info:
            await interaction.response.send_message(embed=error_embed("Sem ficha", "Este membro não possui ficha cadastrada."), ephemeral=True)
            return

        from database.advertencias import list_warnings

        warnings = await list_warnings(self.bot.db, membro.id, active_only=True)
        history = await membros_db.list_history(self.bot.db, membro.id, limit=10)

        embed = discord.Embed(title="🚒 Ficha do Bombeiro", color=0xD32F2F)
        embed.add_field(name="Nome", value=info["nome"], inline=True)
        embed.add_field(name="Passaporte", value=info["passaporte"], inline=True)
        embed.add_field(name="Discord ID", value=str(info["discord_id"]), inline=True)
        embed.add_field(name="Patente", value=info["patente_tag"], inline=True)
        embed.add_field(name="Data de ingresso", value=info["data_ingresso"], inline=True)
        embed.add_field(name="Recrutador", value=str(info["recrutador_discord_id"] or "-"), inline=True)
        embed.add_field(name="Status", value=info["status"], inline=True)
        embed.add_field(name="Total de salvamentos", value=str(info["total_salvamentos"]), inline=True)
        embed.add_field(name="Advertências ativas", value=str(len(warnings)), inline=True)

        hist_lines = []
        for h in history:
            hist_lines.append(f"{h['created_at']} | {h['event_type']} | por {h['actor_discord_id']}")
        embed.add_field(name="Histórico (últimos 10)", value="\n".join(hist_lines) or "-", inline=False)

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="promover", description="Promove um membro para uma nova patente")
    @app_commands.autocomplete(nova_patente=patente_autocomplete)
    @require_area("promocoes")
    async def promover(self, interaction: discord.Interaction, membro: discord.Member, nova_patente: str, motivo: str) -> None:
        await self._alterar_patente(interaction, membro=membro, patente_destino=nova_patente, motivo=motivo, modo="promocao")

    @app_commands.command(name="rebaixar", description="Rebaixa um membro para uma nova patente")
    @app_commands.autocomplete(nova_patente=patente_autocomplete)
    @require_area("promocoes")
    async def rebaixar(self, interaction: discord.Interaction, membro: discord.Member, nova_patente: str, motivo: str) -> None:
        await self._alterar_patente(interaction, membro=membro, patente_destino=nova_patente, motivo=motivo, modo="rebaixamento")

    @app_commands.command(name="alterar_patente", description="Detecta automaticamente se é promoção ou rebaixamento")
    @app_commands.autocomplete(patente=patente_autocomplete)
    @require_area("promocoes")
    async def alterar_patente(self, interaction: discord.Interaction, membro: discord.Member, patente: str, motivo: str) -> None:
        await self._alterar_patente(interaction, membro=membro, patente_destino=patente, motivo=motivo, modo="auto")

    async def _alterar_patente(
        self,
        interaction: discord.Interaction,
        *,
        membro: discord.Member,
        patente_destino: str,
        motivo: str,
        modo: str,
    ) -> None:
        if not isinstance(interaction.user, discord.Member):
            return
        actor: discord.Member = interaction.user
        if not await ensure_hierarchy(interaction, actor=actor, target=membro):
            return

        ficha = await membros_db.get_member(self.bot.db, membro.id)
        if not ficha:
            await interaction.response.send_message(embed=error_embed("Sem ficha", "O membro ainda não está registrado."), ephemeral=True)
            return

        old_tag = str(ficha["patente_tag"])
        old_order = await self._rank_order(old_tag)
        new_order = await self._rank_order(patente_destino)
        if new_order == 0:
            await interaction.response.send_message(embed=error_embed("Patente inválida", "Patente não encontrada."), ephemeral=True)
            return
        if new_order == old_order:
            await interaction.response.send_message(embed=error_embed("Sem mudança", "O membro já está nessa patente."), ephemeral=True)
            return

        if modo == "promocao" and new_order < old_order:
            await interaction.response.send_message(embed=error_embed("Inválido", "Use /rebaixar para reduzir patente."), ephemeral=True)
            return
        if modo == "rebaixamento" and new_order > old_order:
            await interaction.response.send_message(embed=error_embed("Inválido", "Use /promover para aumentar patente."), ephemeral=True)
            return

        await membros_db.update_rank(self.bot.db, membro.id, patente_destino)
        await membros_db.add_history(
            self.bot.db,
            member_discord_id=membro.id,
            event_type="alterar_patente",
            actor_discord_id=actor.id,
            details={"de": old_tag, "para": patente_destino, "motivo": motivo, "modo": modo},
        )

        if new_order > old_order:
            await promocoes_db.register_promotion(
                self.bot.db,
                member_discord_id=membro.id,
                old_patente=old_tag,
                new_patente=patente_destino,
                motivo=motivo,
                actor_discord_id=actor.id,
            )
            category = "promocoes"
            action = "promocao"
        else:
            await promocoes_db.register_demotion(
                self.bot.db,
                member_discord_id=membro.id,
                old_patente=old_tag,
                new_patente=patente_destino,
                motivo=motivo,
                actor_discord_id=actor.id,
            )
            category = "rebaixamentos"
            action = "rebaixamento"

        await self._set_roles_and_nick(membro, patente_tag=patente_destino, nome=str(ficha["nome"]), passaporte=str(ficha["passaporte"]))

        await interaction.response.send_message(embed=ok_embed("OK", f"{membro.mention}: {old_tag} → {patente_destino}"), ephemeral=True)

        await self.bot.log_action(
            category,
            action,
            actor_id=actor.id,
            target_id=membro.id,
            data={"de": old_tag, "para": patente_destino, "motivo": motivo, "data": now_iso()},
        )

        promocoes_cog = self.bot.get_cog("Promocoes")
        if promocoes_cog and hasattr(promocoes_cog, "announce"):
            await promocoes_cog.announce(membro=membro, nova_patente=patente_destino, actor=actor, motivo=motivo)

    @app_commands.command(name="sincronizar", description="Corrige cargos/apelido com base na ficha")
    @require_area("membros")
    async def sincronizar(self, interaction: discord.Interaction, membro: discord.Member) -> None:
        ficha = await membros_db.get_member(self.bot.db, membro.id)
        if not ficha:
            await interaction.response.send_message(embed=error_embed("Sem ficha", "O membro ainda não está registrado."), ephemeral=True)
            return
        await self._set_roles_and_nick(
            membro,
            patente_tag=str(ficha["patente_tag"]),
            nome=str(ficha["nome"]),
            passaporte=str(ficha["passaporte"]),
        )
        await interaction.response.send_message(embed=ok_embed("OK", f"{membro.mention} sincronizado."), ephemeral=True)

    @app_commands.command(name="demitir", description="Demite um membro e opcionalmente expulsa/ban do servidor")
    @require_area("membros")
    async def demitir(
        self,
        interaction: discord.Interaction,
        membro: discord.Member,
        motivo: str,
        expulsar: bool = False,
        banir: bool = False,
    ) -> None:
        if not isinstance(interaction.user, discord.Member):
            return
        actor: discord.Member = interaction.user
        if not await ensure_hierarchy(interaction, actor=actor, target=membro):
            return

        ficha = await membros_db.get_member(self.bot.db, membro.id)
        if not ficha:
            await interaction.response.send_message(embed=error_embed("Sem ficha", "O membro ainda não está registrado."), ephemeral=True)
            return

        await membros_db.update_status(self.bot.db, membro.id, "DEMITIDO")
        await membros_db.add_history(
            self.bot.db,
            member_discord_id=membro.id,
            event_type="demissao",
            actor_discord_id=actor.id,
            details={"motivo": motivo, "expulsar": expulsar, "banir": banir},
        )

        try:
            patentes = await self._get_patentes()
            to_remove = []
            for p in patentes:
                rid = int(p.get("role_id", 0) or 0)
                if rid:
                    r = membro.guild.get_role(rid)
                    if r and r in membro.roles:
                        to_remove.append(r)

            role_cb = int(await self.bot.db.get_setting("role_cb") or "0")
            role_msc = int(await self.bot.db.get_setting("role_curso_msc") or "0")
            for rid in (role_cb, role_msc):
                if rid:
                    r = membro.guild.get_role(rid)
                    if r and r in membro.roles:
                        to_remove.append(r)

            if to_remove:
                await membro.remove_roles(*to_remove, reason="Demissão")
        except discord.Forbidden:
            self.log.warning("Sem permissão para remover cargos de %s", membro.id)

        if banir:
            try:
                await membro.guild.ban(membro, reason=f"Demissão: {motivo}", delete_message_days=0)
            except discord.Forbidden:
                pass
        elif expulsar:
            try:
                await membro.kick(reason=f"Demissão: {motivo}")
            except discord.Forbidden:
                pass

        await interaction.response.send_message(embed=ok_embed("Demitido", f"{membro.mention} foi demitido."), ephemeral=True)
        await self.bot.log_action(
            "demissoes",
            "demitir",
            actor_id=actor.id,
            target_id=membro.id,
            data={"motivo": motivo, "expulsar": expulsar, "banir": banir},
        )

    @app_commands.command(name="reintegrar", description="Reintegra um membro demitido, restaurando ficha e cargos")
    @require_area("membros")
    async def reintegrar(self, interaction: discord.Interaction, membro: discord.Member) -> None:
        if not isinstance(interaction.user, discord.Member):
            return
        actor: discord.Member = interaction.user
        if not await ensure_hierarchy(interaction, actor=actor, target=membro):
            return

        ficha = await membros_db.get_member(self.bot.db, membro.id)
        if not ficha:
            await interaction.response.send_message(embed=error_embed("Sem ficha", "O membro ainda não está registrado."), ephemeral=True)
            return

        await membros_db.update_status(self.bot.db, membro.id, "ATIVO")
        await membros_db.add_history(
            self.bot.db,
            member_discord_id=membro.id,
            event_type="reintegracao",
            actor_discord_id=actor.id,
            details={},
        )

        await self._set_roles_and_nick(
            membro,
            patente_tag=str(ficha["patente_tag"]),
            nome=str(ficha["nome"]),
            passaporte=str(ficha["passaporte"]),
        )

        await interaction.response.send_message(embed=ok_embed("Reintegrado", f"{membro.mention} reintegrado."), ephemeral=True)
        await self.bot.log_action("demissoes", "reintegrar", actor_id=actor.id, target_id=membro.id, data={})

    relatorio = app_commands.Group(name="relatorio", description="Relatórios")

    @relatorio.command(name="mensal", description="Relatório mensal com rankings")
    @require_area("admin")
    async def relatorio_mensal(self, interaction: discord.Interaction, mes: str | None = None) -> None:
        month = mes or datetime.utcnow().strftime("%Y-%m")

        metas_rows = await self.bot.db.fetchall(
            """
            SELECT member_discord_id AS member_id, SUM(quantidade_salvamentos) AS total
            FROM metas
            WHERE data_meta LIKE ?
            GROUP BY member_discord_id
            ORDER BY total DESC
            LIMIT 10;
            """,
            (f"{month}%",),
        )
        cursos_rows = await self.bot.db.fetchall(
            """
            SELECT instructor_discord_id AS member_id, COUNT(*) AS total
            FROM course_instances
            WHERE status='APROVADO' AND finished_at LIKE ?
            GROUP BY instructor_discord_id
            ORDER BY total DESC
            LIMIT 10;
            """,
            (f"{month}%",),
        )
        recr_rows = await self.bot.db.fetchall(
            """
            SELECT recruiter_discord_id AS member_id, COUNT(*) AS total
            FROM recruitments
            WHERE created_at LIKE ?
            GROUP BY recruiter_discord_id
            ORDER BY total DESC
            LIMIT 10;
            """,
            (f"{month}%",),
        )
        geral_rows = await self.bot.db.fetchall(
            """
            WITH
            metas_m AS (
              SELECT member_discord_id AS member_id, COALESCE(SUM(quantidade_salvamentos),0) AS metas_total
              FROM metas
              WHERE data_meta LIKE ?
              GROUP BY member_discord_id
            ),
            cursos_m AS (
              SELECT student_discord_id AS member_id, COUNT(*) AS cursos_total
              FROM course_instances
              WHERE status='APROVADO' AND finished_at LIKE ?
              GROUP BY student_discord_id
            ),
            recr_m AS (
              SELECT recruiter_discord_id AS member_id, COUNT(*) AS recr_total
              FROM recruitments
              WHERE created_at LIKE ?
              GROUP BY recruiter_discord_id
            )
            SELECT
              members.discord_id AS member_id,
              COALESCE(metas_m.metas_total,0) AS metas_total,
              COALESCE(cursos_m.cursos_total,0) AS cursos_total,
              COALESCE(recr_m.recr_total,0) AS recr_total,
              (COALESCE(metas_m.metas_total,0) * 1) + (COALESCE(cursos_m.cursos_total,0) * 1) + (COALESCE(recr_m.recr_total,0) * 1) AS score
            FROM members
            LEFT JOIN metas_m ON metas_m.member_id = members.discord_id
            LEFT JOIN cursos_m ON cursos_m.member_id = members.discord_id
            LEFT JOIN recr_m ON recr_m.member_id = members.discord_id
            WHERE score > 0
            ORDER BY score DESC
            LIMIT 10;
            """,
            (f"{month}%", f"{month}%", f"{month}%"),
        )

        def fmt(rows: list[dict[str, Any]]) -> str:
            out = []
            for i, r in enumerate(rows, start=1):
                out.append(f"{i}. <@{r['member_id']}> — {r['total']}")
            return "\n".join(out) or "Sem dados."

        embed = discord.Embed(title="📊 Relatório Mensal", color=0x546E7A)
        embed.add_field(name="Mês", value=month, inline=False)
        embed.add_field(name="Ranking Metas (salvamentos)", value=fmt([dict(x) for x in metas_rows]), inline=False)
        embed.add_field(name="Ranking Cursos (instrutores)", value=fmt([dict(x) for x in cursos_rows]), inline=False)
        embed.add_field(name="Ranking Recrutamentos", value=fmt([dict(x) for x in recr_rows]), inline=False)

        geral_lines = []
        for i, r in enumerate([dict(x) for x in geral_rows], start=1):
            geral_lines.append(
                f"{i}. <@{r['member_id']}> — score={r['score']} (metas={r['metas_total']}, cursos={r['cursos_total']}, recr={r['recr_total']})"
            )
        embed.add_field(name="Ranking Geral (score)", value="\n".join(geral_lines) or "Sem dados.", inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @relatorio.command(name="membro", description="Relatório detalhado de um membro")
    @require_area("admin")
    async def relatorio_membro(self, interaction: discord.Interaction, membro: discord.Member, mes: str | None = None) -> None:
        month = mes or datetime.utcnow().strftime("%Y-%m")
        metas_row = await self.bot.db.fetchone(
            "SELECT COALESCE(SUM(quantidade_salvamentos),0) AS total FROM metas WHERE member_discord_id=? AND data_meta LIKE ?;",
            (membro.id, f"{month}%"),
        )
        cursos_row = await self.bot.db.fetchone(
            "SELECT COUNT(*) AS total FROM course_instances WHERE student_discord_id=? AND status='APROVADO' AND finished_at LIKE ?;",
            (membro.id, f"{month}%"),
        )
        recr_row = await self.bot.db.fetchone(
            "SELECT COUNT(*) AS total FROM recruitments WHERE recruiter_discord_id=? AND created_at LIKE ?;",
            (membro.id, f"{month}%"),
        )

        embed = ok_embed("📋 Relatório do Membro", f"{membro.mention} ({membro.id})")
        embed.add_field(name="Mês", value=month, inline=False)
        embed.add_field(name="Metas (salvamentos)", value=str(int(metas_row["total"]) if metas_row else 0), inline=True)
        embed.add_field(name="Cursos aprovados", value=str(int(cursos_row["total"]) if cursos_row else 0), inline=True)
        embed.add_field(name="Recrutamentos", value=str(int(recr_row["total"]) if recr_row else 0), inline=True)
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Membros(bot))
