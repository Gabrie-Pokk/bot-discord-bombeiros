from __future__ import annotations

from datetime import datetime

import discord
from discord import app_commands
from discord.ext import commands

import config
from utils.embeds import ok_embed
from utils.perms import require_area
from utils.time import now_iso


class Pagamentos(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    pagamento = app_commands.Group(name="pagamento", description="Sistema de pagamentos")

    def _default_month(self) -> str:
        return datetime.utcnow().strftime("%Y-%m")

    @pagamento.command(name="calcular", description="Calcula pagamento com base em metas/cursos/recrutamentos e salva no histórico")
    @require_area("pagamentos")
    async def calcular(
        self,
        interaction: discord.Interaction,
        membro: discord.Member,
        mes: str | None = None,
        bonus: int = 0,
    ) -> None:
        month = mes or self._default_month()
        rule_meta = int(config.PAYMENT_RULES["valor_por_salvamento"])
        rule_course = int(config.PAYMENT_RULES["valor_por_curso_aprovado"])
        rule_recr = int(config.PAYMENT_RULES["valor_por_recrutamento"])

        row_metas = await self.bot.db.fetchone(
            "SELECT COALESCE(SUM(quantidade_salvamentos), 0) AS total FROM metas WHERE member_discord_id = ? AND data_meta LIKE ?;",
            (membro.id, f"{month}%"),
        )
        metas_total = int(row_metas["total"]) if row_metas else 0

        row_cursos = await self.bot.db.fetchone(
            "SELECT COUNT(*) AS total FROM course_instances WHERE student_discord_id = ? AND status = 'APROVADO' AND finished_at LIKE ?;",
            (membro.id, f"{month}%"),
        )
        cursos_total = int(row_cursos["total"]) if row_cursos else 0

        row_recr = await self.bot.db.fetchone(
            "SELECT COUNT(*) AS total FROM recruitments WHERE recruiter_discord_id = ? AND created_at LIKE ?;",
            (membro.id, f"{month}%"),
        )
        recr_total = int(row_recr["total"]) if row_recr else 0

        metas_valor = metas_total * rule_meta
        cursos_valor = cursos_total * rule_course
        recrutamentos_valor = recr_total * rule_recr
        bonus_valor = int(bonus)
        total = metas_valor + cursos_valor + recrutamentos_valor + bonus_valor

        await self.bot.db.execute(
            """
            INSERT INTO payments(member_discord_id, mes, metas_valor, cursos_valor, recrutamentos_valor, bonus_valor, total_valor, calculated_at, actor_discord_id)
            VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (membro.id, month, metas_valor, cursos_valor, recrutamentos_valor, bonus_valor, total, now_iso(), interaction.user.id),
        )

        desc = "\n".join(
            [
                f"Mês: {month}",
                f"Metas: {metas_total} salvamentos → {metas_valor}",
                f"Cursos aprovados: {cursos_total} → {cursos_valor}",
                f"Recrutamentos: {recr_total} → {recrutamentos_valor}",
                f"Bônus: {bonus_valor}",
                f"Total: {total}",
            ]
        )
        await interaction.response.send_message(embed=ok_embed(f"Pagamento - {membro.display_name}", desc), ephemeral=True)
        await self.bot.log_action("pagamentos", "calcular", actor_id=interaction.user.id, target_id=membro.id, data={"mes": month, "total": total})

    @pagamento.command(name="ficha", description="Mostra o histórico de pagamentos de um membro")
    @require_area("pagamentos")
    async def ficha(self, interaction: discord.Interaction, membro: discord.Member) -> None:
        rows = await self.bot.db.fetchall(
            "SELECT * FROM payments WHERE member_discord_id = ? ORDER BY id DESC LIMIT 10;",
            (membro.id,),
        )
        lines = [f"#{r['id']} | {r['mes']} | total={r['total_valor']} | em {r['calculated_at']}" for r in rows]
        await interaction.response.send_message(embed=ok_embed(f"Pagamentos - {membro.display_name}", "\n".join(lines) or "Nenhum."), ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Pagamentos(bot))

