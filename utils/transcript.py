from __future__ import annotations

import io
from datetime import datetime

import discord


async def build_transcript_file(channel: discord.TextChannel) -> discord.File:
    buffer = io.StringIO()
    buffer.write(f"Transcript do canal: #{channel.name} ({channel.id})\n")
    buffer.write(f"Gerado em: {datetime.utcnow().isoformat(timespec='seconds')}Z\n\n")

    messages = []
    async for msg in channel.history(limit=None, oldest_first=True):
        messages.append(msg)

    for msg in messages:
        created = msg.created_at.isoformat(timespec="seconds")
        author = f"{msg.author} ({msg.author.id})"
        content = msg.content or ""
        if msg.attachments:
            att = ", ".join(a.url for a in msg.attachments)
            content = f"{content}\n[Anexos] {att}".strip()
        buffer.write(f"[{created}Z] {author}: {content}\n")

    data = buffer.getvalue().encode("utf-8")
    return discord.File(fp=io.BytesIO(data), filename=f"transcript-{channel.id}.txt")

