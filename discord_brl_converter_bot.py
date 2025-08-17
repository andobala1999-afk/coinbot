"""
Discord Bot: BRL → EUR / USD / Pesos (ARS & MXN) converter

• Framework: discord.py (v2+ with app_commands for slash commands)
• Rates API: exchangerate.host (free, no API key)
• Command: /convert amount:<number> to:<currency>

Quick start (terminal):
  pip install -U discord.py aiohttp python-dotenv
  # set your bot token in a .env file: DISCORD_TOKEN=your_token_here
  python discord_brl_converter_bot.py

Invite permissions:
  - Send Messages
  - Use Slash Commands
  - Read Message History

"""
from __future__ import annotations
import os
import time
import asyncio
from typing import Dict, Tuple

import aiohttp
import discord
from discord import app_commands
from dotenv import load_dotenv

# ---- Config ----
SUPPORTED = {
    "EUR": "Euro",
    "USD": "US Dollar",
    "ARS": "Argentine Peso",
    "MXN": "Mexican Peso",
}
API_URL = "https://api.exchangerate.host/latest"
CACHE_TTL = 60  # seconds (avoid hammering the API)

# ---- Simple in-memory cache ----
class RatesCache:
    def __init__(self) -> None:
        self._data: Dict[str, Tuple[float, float]] = {}
        # key -> (timestamp, rate)

    def get(self, symbol: str) -> float | None:
        row = self._data.get(symbol)
        if not row:
            return None
        ts, rate = row
        if time.time() - ts > CACHE_TTL:
            return None
        return rate

    def set(self, symbol: str, rate: float) -> None:
        self._data[symbol] = (time.time(), rate)

rates_cache = RatesCache()

# ---- Fetch rate: 1 BRL -> target ----
async def fetch_rate(session: aiohttp.ClientSession, target: str) -> float:
    cached = rates_cache.get(target)
    if cached is not None:
        return cached

    params = {
        "base": "BRL",
        "symbols": target,
    }
    async with session.get(API_URL, params=params, timeout=10) as resp:
        if resp.status != 200:
            text = await resp.text()
            raise RuntimeError(f"API error {resp.status}: {text[:200]}")
        data = await resp.json()
        rate = float(data["rates"][target])
        rates_cache.set(target, rate)
        return rate

# ---- Discord bot ----
class BRLConverter(discord.Client):
    def __init__(self):
        intents = discord.Intents.none()
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self) -> None:
        # Sync commands globally on startup. You can scope to a specific guild for faster sync during testing.
        await self.tree.sync()

client = BRLConverter()

# Autocomplete for currency choices
async def currency_autocomplete(
    interaction: discord.Interaction, current: str
) -> list[app_commands.Choice[str]]:
    current = current.upper()
    matches = [c for c in SUPPORTED if current in c or current in SUPPORTED[c].upper()]
    if not matches:
        matches = list(SUPPORTED.keys())
    return [app_commands.Choice(name=f"{code} · {SUPPORTED[code]}", value=code) for code in matches][:12]

@client.tree.command(name="convert", description="Converta BRL → EUR / USD / ARS / MXN em tempo real")
@app_commands.describe(amount="Valor em BRL (ex.: 129.90)", to="Moeda de destino: EUR, USD, ARS ou MXN")
@app_commands.autocomplete(to=currency_autocomplete)
async def convert(interaction: discord.Interaction, amount: float, to: str):
    to = to.upper()
    if to not in SUPPORTED:
        valid = ", ".join(SUPPORTED.keys())
        await interaction.response.send_message(
            f"Moeda inválida. Use: {valid}", ephemeral=True
        )
        return

    await interaction.response.defer(thinking=True)

    try:
        async with aiohttp.ClientSession() as session:
            rate = await fetch_rate(session, to)
    except Exception as e:
        await interaction.followup.send(
            f"❌ Erro ao buscar taxa: {e}", ephemeral=True
        )
        return

    converted = amount * rate
    # Format numbers with 2-4 decimals depending on currency
    def fmt(n: float, decimals: int = 2) -> str:
        return f"{n:,.{decimals}f}".replace(",", "_").replace(".", ",").replace("_", ".")

    decimals = 2 if to in ("EUR", "USD", "MXN") else 2
    embed = discord.Embed(
        title="Conversão de Moeda",
        description=f"**BRL → {to}** (fonte: exchangerate.host)",
        color=0x2b8a3e,
    )
    embed.add_field(name="Valor", value=f"R$ {fmt(amount)}", inline=True)
    embed.add_field(name="Taxa", value=f"1 BRL = {fmt(rate, 4)} {to}", inline=True)
    embed.add_field(name="Convertido", value=f"{to} {fmt(converted, decimals)}", inline=False)
    embed.set_footer(text="Atualizado em tempo real • cache 60s")

    await interaction.followup.send(embed=embed)

@client.tree.command(name="rates", description="Mostra as taxas atuais de 1 BRL para EUR/USD/ARS/MXN")
async def rates(interaction: discord.Interaction):
    await interaction.response.defer(thinking=True)
    try:
        async with aiohttp.ClientSession() as session:
            values = {}
            for code in SUPPORTED.keys():
                values[code] = await fetch_rate(session, code)
    except Exception as e:
        await interaction.followup.send(f"❌ Erro ao buscar taxas: {e}", ephemeral=True)
        return

    lines = [f"1 BRL = {code} {values[code]:.4f}" for code in values]
    await interaction.followup.send("\n".join(lines))

# ---- Entrypoint ----
if __name__ == "__main__":
    load_dotenv()
    token = os.getenv("MTQwNjQ0NTY0MTE5Mzc1NDc2NQ.GLN5Xk.HTEeO9JOKGJGefaJ6vJ7XDIN0cvXVzlcahrSU4")
    if not token:
        raise SystemExit("Set DISCORD_TOKEN in .env or environment variables.")
    try:
        client.run(token)
    except KeyboardInterrupt:
        print("Bot encerrado.")
