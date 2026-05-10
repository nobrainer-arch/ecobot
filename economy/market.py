"""
economy/market.py — /market list/buy/search/cancel/browse
Player-driven market with 6-char codes, 5% tax, 7-day expiry.
Market codes let players share listings in chat.
"""
import discord
from discord.ext import commands
from datetime import datetime, timezone, timedelta
import random, string

import db
import core.ui as ui
import emojis
from core.checks import check_channel
from items.item_db import ITEMS
import config

PAGE_SIZE = 5


def _gen_code() -> str:
    return "".join(random.choices(config.MARKET_CODE_CHARS, k=6))


class MarketBrowseView(discord.ui.View):
    def __init__(self, ctx, rows: list[dict], title: str):
        super().__init__(timeout=120)
        self.ctx   = ctx
        self.rows  = rows
        self.page  = 0
        self.title = title
        self._update()

    @property
    def total_pages(self):
        return max(1, (len(self.rows) + PAGE_SIZE - 1) // PAGE_SIZE)

    def _update(self):
        self.prev_btn.disabled = self.page == 0
        self.next_btn.disabled = self.page >= self.total_pages - 1
        self.page_lbl.label    = f"{self.page+1}/{self.total_pages}"

    def _embed(self) -> discord.Embed:
        chunk = self.rows[self.page*PAGE_SIZE:(self.page+1)*PAGE_SIZE]
        e = discord.Embed(title=f"🏷️ {self.title}", color=ui.C.MARKET)
        if not chunk:
            e.description = "No listings found."
            return e
        for r in chunk:
            info = ITEMS.get(r["item_key"], {})
            icon = emojis.get_item(r["item_key"])
            rar  = emojis.get_rarity(info.get("rarity", "common"))
            e.add_field(
                name=f"{icon} {info.get('name', r['item_key'])} {rar} ×{r['quantity']}",
                value=(
                    f"💰 {emojis.fmt_coin(r['price'])} each\n"
                    f"📦 Total: {emojis.fmt_coin(r['price'] * r['quantity'])}\n"
                    f"🏷️ Code: `{r['code']}`\n"
                    f"⏰ Expires <t:{int(r['expires_at'].timestamp())}:R>"
                ),
                inline=True
            )
        e.set_footer(text=f"{config.FOOTER_TXT} • /market buy <code>")
        return e

    @discord.ui.button(label="◀", style=discord.ButtonStyle.secondary, row=0)
    async def prev_btn(self, inter, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your menu.", ephemeral=True)
        self.page = max(0, self.page - 1)
        self._update()
        await inter.response.edit_message(embed=self._embed(), view=self)

    @discord.ui.button(label="1/1", style=discord.ButtonStyle.secondary, disabled=True, row=0)
    async def page_lbl(self, inter, btn): pass

    @discord.ui.button(label="▶", style=discord.ButtonStyle.secondary, row=0)
    async def next_btn(self, inter, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your menu.", ephemeral=True)
        self.page = min(self.total_pages - 1, self.page + 1)
        self._update()
        await inter.response.edit_message(embed=self._embed(), view=self)

    @discord.ui.button(label="🔄", style=discord.ButtonStyle.secondary, row=0)
    async def refresh(self, inter, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your menu.", ephemeral=True)
        rows = await db.pool.fetch(
            "SELECT * FROM market WHERE guild_id=$1 AND expires_at > NOW() ORDER BY listed_at DESC",
            inter.guild.id
        )
        self.rows = [dict(r) for r in rows]
        self._update()
        await inter.response.edit_message(embed=self._embed(), view=self)


class MarketCog(commands.Cog, name="Market"):
    def __init__(self, bot):
        self.bot = bot

    # ── /market ─────────────────────────────────────────────────────
    @commands.hybrid_group(name="market", invoke_without_command=True,
                           description="Player-to-player item market.")
    async def market(self, ctx):
        await ctx.defer()
        rows = await db.pool.fetch(
            "SELECT * FROM market WHERE guild_id=$1 AND expires_at > NOW() ORDER BY listed_at DESC LIMIT 50",
            ctx.guild.id
        )
        rows = [dict(r) for r in rows]
        view = MarketBrowseView(ctx, rows, "Market — All Listings")
        await ctx.send(embed=view._embed(), view=view)

    # ── /market list ─────────────────────────────────────────────────
    @market.command(name="list", description="List an item on the market.")
    @discord.app_commands.describe(
        item_key="Item to list (e.g. padlock)",
        price="Price per item in coins",
        quantity="How many to list (default 1)"
    )
    async def market_list(self, ctx, item_key: str, price: int, quantity: int = 1):
        if not await check_channel(ctx): return
        await ctx.defer()

        item_key = item_key.lower().strip()
        info     = ITEMS.get(item_key)

        if not info:
            return await ctx.send(embed=ui.warn(f"Unknown item `{item_key}`."))
        if not info.get("tradable", True):
            return await ctx.send(embed=ui.warn(f"**{info['name']}** cannot be traded."))
        if price < 1:
            return await ctx.send(embed=ui.warn("Price must be at least 1 coin."))
        if quantity < 1:
            return await ctx.send(embed=ui.warn("Quantity must be at least 1."))

        # Check listing count (max 5 active per user)
        count = await db.pool.fetchval(
            "SELECT COUNT(*) FROM market WHERE guild_id=$1 AND seller_id=$2 AND expires_at > NOW()",
            ctx.guild.id, ctx.author.id
        )
        if count >= 5:
            return await ctx.send(embed=ui.warn(
                "You have 5 active listings. Cancel one before listing more."
            ))

        ok = await db.remove_item(ctx.guild.id, ctx.author.id, item_key, quantity)
        if not ok:
            return await ctx.send(embed=ui.warn("You don't have enough of that item."))

        # Listing fee
        fee  = config.MARKET_LISTING_FEE + int(price * quantity * 0.01)
        ok2  = await db.deduct_wallet(ctx.guild.id, ctx.author.id, fee)
        if not ok2:
            await db.add_item(ctx.guild.id, ctx.author.id, item_key, quantity)
            return await ctx.send(embed=ui.warn(
                f"Listing fee is {emojis.fmt_coin(fee)}. Insufficient funds."
            ))

        code    = _gen_code()
        expires = datetime.now(timezone.utc) + timedelta(days=config.MARKET_EXPIRY_DAYS)

        await db.pool.execute(
            """INSERT INTO market (guild_id, seller_id, item_key, quantity, price, expires_at, code)
               VALUES ($1,$2,$3,$4,$5,$6,$7)""",
            ctx.guild.id, ctx.author.id, item_key, quantity, price, expires, code
        )

        e = ui.e(
            f"Listed {emojis.get_item(item_key)} **{info['name']}** ×{quantity} "
            f"at **{emojis.fmt_coin(price)}** each.\n\n"
            f"🏷️ Code: `{code}`\n"
            f"💸 Listing fee: {emojis.fmt_coin(fee)}\n"
            f"⏰ Expires in {config.MARKET_EXPIRY_DAYS} days.",
            ui.C.MARKET, title="🏷️ Listed on Market"
        )
        await ctx.send(embed=e)

    # ── /market buy ──────────────────────────────────────────────────
    @market.command(name="buy", description="Buy a market listing by its code.")
    @discord.app_commands.describe(code="6-character listing code")
    async def market_buy(self, ctx, code: str):
        if not await check_channel(ctx): return
        await ctx.defer()

        code = code.upper().strip()
        row  = await db.pool.fetchrow(
            "SELECT * FROM market WHERE code=$1 AND guild_id=$2 AND expires_at > NOW()",
            code, ctx.guild.id
        )

        if not row:
            return await ctx.send(embed=ui.warn(
                f"No active listing found for code `{code}`."
            ))

        if row["seller_id"] == ctx.author.id:
            return await ctx.send(embed=ui.warn("You can't buy your own listing."))

        total   = row["price"] * row["quantity"]
        tax     = max(1, int(total * config.MARKET_SALE_TAX))
        payout  = total - tax
        eco     = await db.get_economy(ctx.guild.id, ctx.author.id)

        if eco["wallet"] < total:
            return await ctx.send(embed=ui.warn(
                f"You need {emojis.fmt_coin(total)}. You have {emojis.fmt_coin(eco['wallet'])}."
            ))

        async with db.pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute("DELETE FROM market WHERE code=$1", code)
                await conn.execute(
                    "UPDATE economy SET wallet=wallet-$3, updated_at=NOW() WHERE guild_id=$1 AND user_id=$2",
                    ctx.guild.id, ctx.author.id, total
                )
                await conn.execute(
                    "INSERT INTO economy (guild_id, user_id, wallet, net_worth) VALUES ($1,$2,$3,$3) "
                    "ON CONFLICT (guild_id, user_id) DO UPDATE SET wallet=economy.wallet+$3, "
                    "net_worth=economy.net_worth+$3, updated_at=NOW()",
                    ctx.guild.id, row["seller_id"], payout
                )

        await db.add_item(ctx.guild.id, ctx.author.id, row["item_key"], row["quantity"])

        info = ITEMS.get(row["item_key"], {})
        e    = ui.e(
            f"Bought {emojis.get_item(row['item_key'])} **{info.get('name', row['item_key'])}** "
            f"×{row['quantity']} for {emojis.fmt_coin(total)}.\n"
            f"🏦 Seller received {emojis.fmt_coin(payout)} (5% tax: {emojis.fmt_coin(tax)}).",
            ui.C.WIN, title="🛒 Purchase Complete"
        )
        await ctx.send(embed=e)

        seller = ctx.guild.get_member(row["seller_id"])
        if seller:
            try:
                await seller.send(embed=ui.e(
                    f"Your listing **{info.get('name', row['item_key'])}** ×{row['quantity']} "
                    f"sold for {emojis.fmt_coin(payout)} in **{ctx.guild.name}**.",
                    ui.C.WIN, title="🏷️ Item Sold!"
                ))
            except Exception:
                pass

    # ── /market search ───────────────────────────────────────────────
    @market.command(name="search", description="Search market listings by item name.")
    @discord.app_commands.describe(query="Item name or key to search")
    async def market_search(self, ctx, query: str):
        if not await check_channel(ctx): return
        await ctx.defer()

        query = query.lower().strip()
        rows  = await db.pool.fetch(
            "SELECT * FROM market WHERE guild_id=$1 AND expires_at > NOW() "
            "AND LOWER(item_key) LIKE $2 ORDER BY price ASC LIMIT 50",
            ctx.guild.id, f"%{query}%"
        )
        rows = [dict(r) for r in rows]

        if not rows:
            return await ctx.send(embed=ui.warn(f"No listings found for `{query}`."))

        view = MarketBrowseView(ctx, rows, f"Market — '{query}'")
        await ctx.send(embed=view._embed(), view=view)

    # ── /market cancel ───────────────────────────────────────────────
    @market.command(name="cancel", description="Cancel your market listing and get the item back.")
    @discord.app_commands.describe(code="Listing code to cancel")
    async def market_cancel(self, ctx, code: str):
        if not await check_channel(ctx): return
        await ctx.defer()

        code = code.upper().strip()
        row  = await db.pool.fetchrow(
            "SELECT * FROM market WHERE code=$1 AND seller_id=$2",
            code, ctx.author.id
        )

        if not row:
            return await ctx.send(embed=ui.warn(f"No listing found for code `{code}` that belongs to you."))

        await db.pool.execute("DELETE FROM market WHERE code=$1", code)
        await db.add_item(ctx.guild.id, ctx.author.id, row["item_key"], row["quantity"])

        info = ITEMS.get(row["item_key"], {})
        e    = ui.e(
            f"Listing cancelled. {emojis.get_item(row['item_key'])} **{info.get('name', row['item_key'])}** "
            f"×{row['quantity']} returned to your inventory.\n"
            f"*(Listing fee is non-refundable)*",
            ui.C.WARN, title="🏷️ Listing Cancelled"
        )
        await ctx.send(embed=e)

    # ── /market mylistings ───────────────────────────────────────────
    @market.command(name="mylistings", description="View your active market listings.")
    async def market_mylistings(self, ctx):
        if not await check_channel(ctx): return
        await ctx.defer()

        rows = await db.pool.fetch(
            "SELECT * FROM market WHERE guild_id=$1 AND seller_id=$2 AND expires_at > NOW() ORDER BY listed_at DESC",
            ctx.guild.id, ctx.author.id
        )
        rows = [dict(r) for r in rows]

        if not rows:
            return await ctx.send(embed=ui.warn("You have no active listings."))

        view = MarketBrowseView(ctx, rows, "Your Active Listings")
        await ctx.send(embed=view._embed(), view=view)


async def setup(bot):
    await bot.add_cog(MarketCog(bot))
