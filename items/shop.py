"""
items/shop.py — /shop /buy /sell
Stock rotates every 4 hours (same for all users on same server at same time).
"""
import discord
from discord.ext import commands
import time

import db
import core.ui as ui
import emojis
from core.checks import check_channel
from items.item_db import ITEMS, get_shop_items


class ShopView(discord.ui.View):
    def __init__(self, ctx, items: list[dict]):
        super().__init__(timeout=60)
        self.ctx   = ctx
        self.items = items

        for it in items[:5]:
            price = it.get("shop_price") or 0
            btn   = discord.ui.Button(
                label=f"{it['name'].split(' ', 1)[-1][:20]} — {price:,}",
                style=discord.ButtonStyle.secondary,
                emoji=emojis.get_item(it["key"]) if "REPLACE" not in emojis.get_item(it["key"]) else None,
            )
            btn.callback = self._make_cb(it["key"], price, it["name"])
            self.add_item(btn)

        refresh = discord.ui.Button(label="🔄", style=discord.ButtonStyle.secondary, row=1)
        refresh.callback = self._refresh
        self.add_item(refresh)

    def _make_cb(self, key, price, name):
        async def cb(inter: discord.Interaction):
            if inter.user.id != self.ctx.author.id:
                return await inter.response.send_message("Not your shop.", ephemeral=True)
            eco = await db.get_economy(inter.guild.id, inter.user.id)
            if eco["wallet"] < price:
                return await inter.response.send_message(
                    embed=ui.warn(f"You need {emojis.fmt_coin(price)}."), ephemeral=True)
            info = ITEMS.get(key, {})
            if not info.get("stackable", True):
                if await db.has_item(inter.guild.id, inter.user.id, key):
                    return await inter.response.send_message(
                        embed=ui.warn(f"You already own **{name}**."), ephemeral=True)
            ok = await db.deduct_wallet(inter.guild.id, inter.user.id, price)
            if not ok:
                return await inter.response.send_message(embed=ui.warn("Purchase failed."), ephemeral=True)

            dur = info.get("effect", {}).get("max_durability", -1) if info.get("has_durability") else -1
            if dur > 0:
                await db.pool.execute(
                    """INSERT INTO inventory (guild_id, user_id, item_key, quantity, durability)
                       VALUES ($1,$2,$3,1,$4)
                       ON CONFLICT (guild_id, user_id, item_key)
                       DO UPDATE SET quantity=inventory.quantity+1, durability=$4""",
                    inter.guild.id, inter.user.id, key, dur
                )
            else:
                await db.add_item(inter.guild.id, inter.user.id, key)

            await inter.response.send_message(
                embed=ui.e(
                    f"Bought {emojis.get_item(key)} **{name}**!\n"
                    f"Spent: {emojis.fmt_coin(price)}\n"
                    f"Wallet: {emojis.fmt_coin(eco['wallet'] - price)}",
                    ui.C.WIN, title="🛒 Purchased"
                ), ephemeral=True
            )
        return cb

    async def _refresh(self, inter: discord.Interaction):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your shop.", ephemeral=True)
        seed  = int(time.time() // 14400)
        items = get_shop_items(seed)
        e     = ui.shop_embed(items)
        await inter.response.edit_message(embed=e, view=ShopView(self.ctx, items))


class ShopCog(commands.Cog, name="Shop"):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="shop", description="Browse the rotating item shop. Stock changes every 4h.")
    async def shop(self, ctx):
        if not await check_channel(ctx): return
        await ctx.defer()
        seed  = int(time.time() // 14400)
        items = get_shop_items(seed)
        e     = ui.shop_embed(items)
        await ctx.send(embed=e, view=ShopView(ctx, items))

    @commands.hybrid_command(name="buy", description="Buy an item from the shop by key.")
    @discord.app_commands.describe(item_key="Item key (e.g. padlock, whiskey)")
    async def buy(self, ctx, item_key: str, quantity: int = 1):
        if not await check_channel(ctx): return
        await ctx.defer()

        item_key = item_key.lower().strip()
        info     = ITEMS.get(item_key)

        if not info:
            return await ctx.send(embed=ui.warn(f"Unknown item `{item_key}`. Browse `/shop` for available items."))
        if not info.get("in_shop"):
            return await ctx.send(embed=ui.warn(f"**{info['name']}** isn't sold in the shop. Find it as a drop."))
        if not info.get("stackable") and quantity > 1:
            quantity = 1

        price = info.get("shop_price", 0)
        total = price * quantity
        eco   = await db.get_economy(ctx.guild.id, ctx.author.id)

        if eco["wallet"] < total:
            return await ctx.send(embed=ui.warn(
                f"You need **{emojis.fmt_coin(total)}**. You have {emojis.fmt_coin(eco['wallet'])}."
            ))
        if not info.get("stackable"):
            if await db.has_item(ctx.guild.id, ctx.author.id, item_key):
                return await ctx.send(embed=ui.warn(f"You already own **{info['name']}**."))

        ok = await db.deduct_wallet(ctx.guild.id, ctx.author.id, total)
        if not ok:
            return await ctx.send(embed=ui.warn("Purchase failed."))

        dur = info.get("effect", {}).get("max_durability", -1) if info.get("has_durability") else -1
        if dur > 0:
            await db.pool.execute(
                """INSERT INTO inventory (guild_id, user_id, item_key, quantity, durability)
                   VALUES ($1,$2,$3,$4,$5)
                   ON CONFLICT (guild_id, user_id, item_key)
                   DO UPDATE SET quantity=inventory.quantity+$4, durability=$5""",
                ctx.guild.id, ctx.author.id, item_key, quantity, dur
            )
        else:
            await db.add_item(ctx.guild.id, ctx.author.id, item_key, quantity)

        e = ui.e(
            f"Bought {emojis.get_item(item_key)} **{info['name']}** ×{quantity}\n"
            f"Spent: {emojis.fmt_coin(total)}\n"
            f"Wallet: {emojis.fmt_coin(eco['wallet'] - total)}",
            ui.C.WIN, title="🛒 Purchased"
        )
        await ctx.send(embed=e)

    @commands.hybrid_command(name="sell", description="Sell an item back to the bot for 40% of shop value.")
    @discord.app_commands.describe(item_key="Item key to sell", quantity="How many (default 1)")
    async def sell(self, ctx, item_key: str, quantity: int = 1):
        if not await check_channel(ctx): return
        await ctx.defer()

        item_key = item_key.lower().strip()
        info     = ITEMS.get(item_key)

        if not info:
            return await ctx.send(embed=ui.warn(f"Unknown item `{item_key}`."))

        sell_price = info.get("sell_price", 0)
        if sell_price <= 0:
            return await ctx.send(embed=ui.warn(f"**{info['name']}** can't be sold."))

        ok = await db.remove_item(ctx.guild.id, ctx.author.id, item_key, quantity)
        if not ok:
            return await ctx.send(embed=ui.warn("You don't have enough of that item."))

        total = sell_price * quantity
        await db.add_wallet(ctx.guild.id, ctx.author.id, total)

        e = ui.win(
            total, "Sold",
            f"Sold {emojis.get_item(item_key)} **{info['name']}** ×{quantity}"
        )
        await ctx.send(embed=e)


async def setup(bot):
    await bot.add_cog(ShopCog(bot))
