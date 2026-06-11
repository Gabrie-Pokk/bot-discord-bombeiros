$ErrorActionPreference = "Stop"

Set-Location -Path $PSScriptRoot

$token = Read-Host "Cole o DISCORD_TOKEN"
if ([string]::IsNullOrWhiteSpace($token)) {
    throw "DISCORD_TOKEN não informado."
}

$env:DISCORD_TOKEN = $token.Trim()
$env:GUILD_ID = "1220517504695144558"

python main.py
