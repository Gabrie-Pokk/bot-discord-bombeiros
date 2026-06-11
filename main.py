from __future__ import annotations

import asyncio
import logging
import sys

import discord
from discord.ext import commands

import config
from database.conexao import Database
from utils.logging import log_action


LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"


async def seed_defaults(db: Database) -> None:
    for key, value in config.DEFAULT_SETTINGS.items():
        current = await db.get_setting(key)
        if current is None:
            await db.set_setting(key, value)

    existing = await db.fetchone("SELECT COUNT(*) AS total FROM patentes;")
    total = int(existing["total"]) if existing else 0
    if total == 0:
        for p in sorted(config.DEFAULT_PATENTES, key=lambda x: int(x["ordem"])):
            await db.execute(
                "INSERT INTO patentes(ordem, nome, tag, role_id) VALUES(?, ?, ?, ?);",
                (int(p["ordem"]), str(p["nome"]), str(p["tag"]), int(p.get("role_id", 0) or 0)),
            )


class BombeirosBot(commands.Bot):
    def __init__(self, cfg: config.BotConfig) -> None:
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True

        super().__init__(command_prefix="!", intents=intents)
        self.cfg = cfg
        self.db = Database(cfg.database_path)
        self.log_action = lambda category, action, **kwargs: log_action(self, category, action, **kwargs)

    async def setup_hook(self) -> None:
        await self.db.connect()
        await seed_defaults(self.db)

        for ext in config.COGS:
            await self.load_extension(ext)

        if self.cfg.guild_id:
            guild = discord.Object(id=self.cfg.guild_id)
            try:
                await self.tree.sync(guild=guild)
                logging.getLogger("bot").info("Slash commands sincronizados na guild %s", self.cfg.guild_id)
            except discord.Forbidden:
                logging.getLogger("bot").warning(
                    "Sem acesso para sincronizar comandos na guild %s. "
                    "O bot continuará iniciando; confira se ele está no servidor correto "
                    "e se o GUILD_ID está certo.",
                    self.cfg.guild_id,
                )
                await self.tree.sync()
        else:
            await self.tree.sync()

    async def close(self) -> None:
        await super().close()
        await self.db.close()

    async def on_ready(self) -> None:
        logging.getLogger("bot").info("Conectado como %s (%s)", self.user, self.user.id if self.user else "?")

    async def on_app_command_error(self, interaction: discord.Interaction, error: discord.app_commands.AppCommandError) -> None:
        logging.getLogger("bot").exception("Erro em slash command: %s", error)
        if interaction.response.is_done():
            await interaction.followup.send("Ocorreu um erro ao executar o comando.", ephemeral=True)
        else:
            await interaction.response.send_message("Ocorreu um erro ao executar o comando.", ephemeral=True)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    cfg = config.load_config()
    bot = BombeirosBot(cfg)
    async with bot:
        await bot.start(cfg.token)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
