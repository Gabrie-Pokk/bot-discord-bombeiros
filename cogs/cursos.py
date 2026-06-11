from __future__ import annotations

import re
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands

import config
from database import cursos as cursos_db
from database import membros as membros_db
from utils.embeds import error_embed, ok_embed
from utils.perms import require_area


RESULT_RE = re.compile(r"Curso\s*#(?P<id>\d+)", re.IGNORECASE)
STATUS_RE = re.compile(r"Resultado\s*:\s*(?P<res>Aprovado|Reprovado)", re.IGNORECASE)
COURSE_CHOICES = [app_commands.Choice(name=name, value=name) for name in config.COURSES.keys()]


class Cursos(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    curso = app_commands.Group(name="curso", description="Sistema de cursos")

    async def _patente_index(self, tag: str) -> int | None:
        rows = await self.bot.db.fetchall("SELECT tag FROM patentes ORDER BY ordem;")
        order = [str(r["tag"]) for r in rows]
        try:
            return order.index(tag)
        except ValueError:
            return None

    async def _student_is_allowed(self, student_rank: str, course_target_rank: str) -> bool:
        s = await self._patente_index(student_rank)
        t = await self._patente_index(course_target_rank)
        if s is None or t is None:
            return False
        return t <= s + 2

    @curso.command(name="iniciar", description="Inicia um curso para um aluno (gera ID e envia no canal de registro)")
    @app_commands.choices(curso=COURSE_CHOICES)
    @require_area("cursos")
    async def iniciar(
        self,
        interaction: discord.Interaction,
        aluno: discord.Member,
        curso: app_commands.Choice[str],
        instrutor: discord.Member | None = None,
    ) -> None:
        if not isinstance(interaction.user, discord.Member):
            return

        instructor = instrutor or interaction.user
        if not isinstance(instructor, discord.Member):
            return

        course_cfg = config.COURSES.get(curso.value)
        if not course_cfg:
            await interaction.response.send_message(embed=error_embed("Curso inválido", "Curso não configurado."), ephemeral=True)
            return

        cert_role_id = int(course_cfg.get("cert_role_id", 0) or 0)
        if cert_role_id:
            role = interaction.guild.get_role(cert_role_id) if interaction.guild else None
            if role and role not in instructor.roles:
                await interaction.response.send_message(embed=error_embed("Sem certificação", "Instrutor não possui certificação."), ephemeral=True)
                return

        ficha_aluno = await membros_db.get_member(self.bot.db, aluno.id)
        if not ficha_aluno or ficha_aluno["status"] != "ATIVO":
            await interaction.response.send_message(embed=error_embed("Aluno inválido", "Aluno sem ficha ativa."), ephemeral=True)
            return

        target_rank = str(course_cfg.get("target_rank") or "")
        if target_rank and not await self._student_is_allowed(str(ficha_aluno["patente_tag"]), target_rank):
            await interaction.response.send_message(
                embed=error_embed("Bloqueado", "Este curso excede o limite de até duas patentes acima da atual do aluno."),
                ephemeral=True,
            )
            return

        course_id = await cursos_db.start_course(
            self.bot.db,
            student_discord_id=aluno.id,
            instructor_discord_id=instructor.id,
            course_name=curso.value,
        )

        channel_id_raw = await self.bot.db.get_setting("channel_registro_cursos") or "0"
        channel_id = int(channel_id_raw) if channel_id_raw.isdigit() else 0
        channel = self.bot.get_channel(channel_id) if channel_id else None

        embed = discord.Embed(title=f"Curso #{course_id}", color=0x1976D2)
        embed.add_field(name="Aluno", value=f"{aluno.mention} ({aluno.id})", inline=False)
        embed.add_field(name="Instrutor", value=f"{instructor.mention} ({instructor.id})", inline=False)
        embed.add_field(name="Curso", value=curso.value, inline=False)
        embed.add_field(name="Status", value="INICIADO", inline=False)
        embed.set_footer(text="Para finalizar, envie: Curso #ID + Resultado: Aprovado/Reprovado")

        if isinstance(channel, discord.TextChannel):
            await channel.send(embed=embed)

        await interaction.response.send_message(embed=ok_embed("Curso iniciado", f"ID: {course_id}"), ephemeral=True)
        await self.bot.log_action("cursos", "curso_iniciar", actor_id=interaction.user.id, target_id=aluno.id, data={"course_id": course_id, "curso": curso.value, "instrutor": instructor.id})

    @curso.command(name="ficha", description="Mostra a ficha de um curso pelo ID")
    @require_area("cursos")
    async def ficha(self, interaction: discord.Interaction, id: int) -> None:
        instance = await cursos_db.get_course_instance(self.bot.db, id)
        if not instance:
            await interaction.response.send_message(embed=error_embed("Não encontrado", "Curso não existe."), ephemeral=True)
            return
        desc = "\n".join(
            [
                f"Aluno: <@{instance['student_discord_id']}> ({instance['student_discord_id']})",
                f"Instrutor: <@{instance['instructor_discord_id']}> ({instance['instructor_discord_id']})",
                f"Curso: {instance['course_name']}",
                f"Status: {instance['status']}",
                f"Início: {instance['started_at']}",
                f"Fim: {instance['finished_at'] or '-'}",
            ]
        )
        await interaction.response.send_message(embed=ok_embed(f"Curso #{id}", desc), ephemeral=True)

    @curso.command(name="historico", description="Histórico de cursos de um aluno")
    @require_area("cursos")
    async def historico(self, interaction: discord.Interaction, aluno: discord.Member) -> None:
        rows = await cursos_db.list_student_courses(self.bot.db, aluno.id)
        lines = [f"#{r['id']} | {r['course_name']} | {r['status']} | instrutor={r['instructor_discord_id']}" for r in rows[:20]]
        await interaction.response.send_message(embed=ok_embed("Histórico de cursos", "\n".join(lines) or "Nenhum."), ephemeral=True)

    @curso.command(name="ranking", description="Ranking de instrutores por cursos aprovados")
    @require_area("cursos")
    async def ranking(self, interaction: discord.Interaction, mes: str | None = None) -> None:
        rows = await cursos_db.ranking_instructors(self.bot.db, month_prefix=mes)
        out = []
        for i, r in enumerate(rows[:10], start=1):
            out.append(f"{i}. <@{r['instructor_id']}> — {r['total']}")
        await interaction.response.send_message(embed=ok_embed("Ranking de cursos (Aprovados)", "\n".join(out) or "Sem dados."), ephemeral=True)

    @commands.Cog.listener("on_message")
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or not message.guild:
            return

        channel_id_raw = await self.bot.db.get_setting("channel_registro_cursos") or "0"
        channel_id = int(channel_id_raw) if channel_id_raw.isdigit() else 0
        if not channel_id or message.channel.id != channel_id:
            return

        match = RESULT_RE.search(message.content)
        status_match = STATUS_RE.search(message.content)
        if not match or not status_match:
            return

        course_id = int(match.group("id"))
        result = status_match.group("res").lower()
        new_status = "APROVADO" if result == "aprovado" else "REPROVADO"

        instance = await cursos_db.get_course_instance(self.bot.db, course_id)
        if not instance:
            await message.add_reaction("❌")
            return

        reason_invalid: str | None = None
        if instance["status"] != "INICIADO":
            reason_invalid = "Curso já finalizado."
        elif int(instance["instructor_discord_id"]) != message.author.id:
            reason_invalid = "Somente o instrutor que iniciou pode finalizar."
        else:
            course_cfg = config.COURSES.get(str(instance["course_name"]))
            if not course_cfg:
                reason_invalid = "Curso não configurado."
            else:
                cert_role_id = int(course_cfg.get("cert_role_id", 0) or 0)
                if cert_role_id:
                    role = message.guild.get_role(cert_role_id)
                    if role and role not in message.author.roles:
                        reason_invalid = "Instrutor sem certificação."

                ficha_aluno = await membros_db.get_member(self.bot.db, int(instance["student_discord_id"]))
                if not ficha_aluno or ficha_aluno["status"] != "ATIVO":
                    reason_invalid = "Aluno sem ficha ativa."
                else:
                    target_rank = str(course_cfg.get("target_rank") or "")
                    if target_rank and not await self._student_is_allowed(str(ficha_aluno["patente_tag"]), target_rank):
                        reason_invalid = "Curso excede limite de patentes para o aluno."

        if reason_invalid:
            await message.add_reaction("❌")
            try:
                await message.author.send(f"Falha ao registrar o resultado do Curso #{course_id}: {reason_invalid}")
            except discord.Forbidden:
                pass
            return

        await cursos_db.finish_course(self.bot.db, course_id, new_status)
        await message.add_reaction("✅")

        course_cfg = config.COURSES.get(str(instance["course_name"])) or {}
        completion_role_id = int(course_cfg.get("completion_role_id", 0) or 0)
        if completion_role_id:
            role = message.guild.get_role(completion_role_id)
            student = message.guild.get_member(int(instance["student_discord_id"]))
            if role and student and role not in student.roles:
                try:
                    await student.add_roles(role, reason=f"Conclusão de curso {instance['course_name']}")
                except discord.Forbidden:
                    pass

        await self.bot.log_action(
            "cursos",
            "curso_finalizar",
            actor_id=message.author.id,
            target_id=int(instance["student_discord_id"]),
            data={"course_id": course_id, "curso": instance["course_name"], "resultado": new_status},
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Cursos(bot))
