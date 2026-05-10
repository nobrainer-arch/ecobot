import discord
from discord.ext import commands
import db
import core.ui as ui


async def check_channel(ctx) -> bool:
    """Returns True if the command can run in this channel."""
    cfg = await db.get_server_config(ctx.guild.id)
    locked = cfg.get("economy_channel")
    if locked and ctx.channel.id != locked:
        ch = ctx.guild.get_channel(locked)
        mention = ch.mention if ch else f"<#{locked}>"
        await ctx.send(embed=ui.warn(
            f"Economy commands are locked to {mention} on this server."
        ), ephemeral=True, delete_after=8)
        return False
    return True


async def check_cooldown(ctx, command: str) -> bool:
    """
    Check if user is on cooldown.
    Sends a live-countdown embed and returns False if they are.
    """
    exp_unix = await db.cooldown_expiry_unix(ctx.guild.id, ctx.author.id, command)
    if exp_unix:
        await ctx.send(embed=ui.cooldown_embed(command, exp_unix),
                       ephemeral=True, delete_after=30)
        return False
    return True


async def check_passive_rob_cd(ctx) -> bool:
    """Prevent robbing immediately after leaving passive mode."""
    rem = await db.get_cooldown(ctx.guild.id, ctx.author.id, "passive_left")
    if rem:
        exp_unix = await db.cooldown_expiry_unix(ctx.guild.id, ctx.author.id, "passive_left")
        await ctx.send(embed=ui.warn(
            f"You recently left passive mode.\nCan rob again <t:{exp_unix}:R>."
        ), ephemeral=True, delete_after=20)
        return False
    return True


def economy_command(cooldown_name: str | None = None):
    """
    Decorator that:
    1. Checks channel lock
    2. Checks cooldown (if cooldown_name given)
    3. Defers the response
    """
    def decorator(func):
        async def wrapper(self, ctx, *args, **kwargs):
            if not await check_channel(ctx):
                return
            if cooldown_name and not await check_cooldown(ctx, cooldown_name):
                return
            await ctx.defer()
            return await func(self, ctx, *args, **kwargs)
        wrapper.__name__ = func.__name__
        return wrapper
    return decorator
