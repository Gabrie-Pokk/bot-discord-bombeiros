from __future__ import annotations

import asyncio
import os

from config import COGS, load_config
from main import BombeirosBot, seed_defaults


async def main() -> None:
    os.environ.setdefault("DISCORD_TOKEN", "x")
    cfg = load_config()
    bot = BombeirosBot(cfg)
    await bot.db.connect()
    await seed_defaults(bot.db)

    for ext in COGS:
        try:
            await bot.load_extension(ext)
        except Exception as exc:
            print("FAIL", ext, type(exc).__name__, str(exc))
            raise
        else:
            print("OK", ext)

    await bot.db.close()


if __name__ == "__main__":
    asyncio.run(main())

