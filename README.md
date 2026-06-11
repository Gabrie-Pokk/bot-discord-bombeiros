# Bot Bombeiros Cidade Santa (Discord)

Bot modular para Discord usando Python, discord.py (slash commands) e SQLite (aiosqlite).

## Requisitos

- Python 3.10+
- Permissões do bot: Manage Roles, Manage Nicknames, Read Message History, Add Reactions
- Intents no Developer Portal: Server Members Intent e Message Content Intent

## Instalação

```bash
pip install -r requirements.txt
```

## Configuração

- Defina o token do bot:
  - Windows PowerShell: `setx DISCORD_TOKEN "SEU_TOKEN"`
- (Opcional) Defina um guild fixo para sync mais rápido:
  - `setx GUILD_ID "123456789012345678"`
- Configure canais/cargos/patentes com os comandos de administração dentro do Discord.

## Execução

```bash
python main.py
```

