"""
main.py — EcoBot entry point.
Loads all cogs, syncs slash commands once on first ready.
"""
import discord
from discord.ext import commands
import asyncio

import config
import db

intents = discord.Intents.default()
intents.message_content = True
intents.members         = True

bot = commands.Bot(
    command_prefix="!",
    intents=intents,
    help_command=None,
)

COGS = [
    "economy.balance",
    "economy.grind",
    "economy.theft",
    "economy.gambling",
    "economy.market",
    "items.shop",
    "items.inventory",
    "progression.quests",
    "progression.badges",
    "progression.progression",
    "social.wager",
    "social.settings",
    "admin.economy_health",
]

_synced = False


@bot.event
async def on_ready():
    global _synced
    print(f"✅ {bot.user} online | {len(bot.guilds)} guilds")
    if _synced:
        return
    _synced = True
    for guild in bot.guilds:
        try:
            await bot.tree.sync(guild=guild)
        except Exception as e:
            print(f"  Guild sync failed {guild.id}: {e}")
    try:
        await bot.tree.sync()
        print("✅ Global slash commands synced")
    except Exception as e:
        print(f"  Global sync failed: {e}")


@bot.event
async def on_guild_join(guild: discord.Guild):
    """Sync slash commands to new guilds immediately."""
    try:
        await bot.tree.sync(guild=guild)
    except Exception:
        pass
    ch = guild.system_channel
    if ch:
        try:
            e = discord.Embed(
                title="👋 Thanks for adding EcoBot!",
                description=(
                    "Get started with `/help` for a full command list.\n\n"
                    "**Quick start:**\n"
                    "• `/daily` — claim your first coins\n"
                    "• `/work` — earn coins every hour\n"
                    "• `/shop` — buy your first item\n"
                    "• `/balance` — check your wallet\n\n"
                    "Set an economy channel with `/serverconfig channel #channel` "
                    "to lock commands to one place."
                ),
                color=0x5865F2
            )
            await ch.send(embed=e)
        except Exception:
            pass


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return
    if isinstance(error, commands.MissingPermissions):
        await ctx.send(embed=discord.Embed(
            description="❌ You don't have permission to use this command.",
            color=0xED4245
        ), ephemeral=True)
        return
    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(embed=discord.Embed(
            description=f"❌ Missing argument: `{error.param.name}`",
            color=0xED4245
        ), ephemeral=True)
        return
    if isinstance(error, commands.BadArgument):
        await ctx.send(embed=discord.Embed(
            description=f"❌ Invalid argument. {error}",
            color=0xED4245
        ), ephemeral=True)
        return
    print(f"Unhandled error in {ctx.command}: {type(error).__name__}: {error}")


# Owner-only: force re-sync slash commands
@bot.command(name="sync", hidden=True)
@commands.is_owner()
async def force_sync(ctx, scope: str = "guild"):
    await ctx.defer()
    if scope == "global":
        await bot.tree.sync()
        await ctx.send("✅ Global slash commands synced. Up to 1 hour to propagate.")
    else:
        await bot.tree.sync(guild=ctx.guild)
        await ctx.send(f"✅ Guild synced for **{ctx.guild.name}**. Appears instantly.")


async def main():
    async with bot:
        await db.init()
        for cog in COGS:
            try:
                await bot.load_extension(cog)
                print(f"  ✅ {cog}")
            except Exception as e:
                print(f"  ❌ {cog}: {e}")
        print(f"✅ {len(COGS)} cogs loaded")
        await bot.start(config.TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
