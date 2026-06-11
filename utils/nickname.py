from __future__ import annotations


def build_nickname(tag: str, nome: str, passaporte: str) -> str:
    nick = f"[{tag}] {nome} | {passaporte}".strip()
    if len(nick) <= 32:
        return nick
    trimmed_nome = nome.strip()
    base = f"[{tag}] "
    suffix = f" | {passaporte}".strip()
    allowed = 32 - len(base) - len(suffix)
    if allowed < 1:
        return nick[:32]
    trimmed_nome = trimmed_nome[:allowed]
    return f"{base}{trimmed_nome}{suffix}"

