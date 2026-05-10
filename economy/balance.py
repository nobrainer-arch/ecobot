"""
economy/balance.py — /balance /deposit /withdraw /pay /give
Anti-exploit: pay rate-limited 3/hr, 7-day account age gate on receive
"""
import discord
from discord.ext import commands
from datetime import datetime, timezone, timedelta
import random, string

import db
import config
import core.ui as ui
import emojis
from core.checks import check_channel


class BalanceView(discord.ui.View):
    def __init__(self, ctx, target: discord.Member):
        super().__init__(timeout=90)
        self._ctx    = ctx
        self._target = target

    @discord.ui.button(label="📥 Deposit All", style=discord.ButtonStyle.success)
    async def deposit_all(self, inter: discord.Interaction, btn):
        if inter.user.id != self._ctx.author.id:
            return await inter.response.send_message("Not your balance.", ephemeral=True)
        eco  = await db.get_economy(inter.guild.id, inter.user.id)
        amt  = eco["wallet"]
        if amt <= 0:
            return await inter.response.send_message("Wallet is empty.", ephemeral=True)
        tax     = max(1, int(amt * config.DEPOSIT_TAX))
        net     = amt - tax
        space   = eco["bank_max"] - eco["bank"]
        deposit = min(net, space)
        if deposit <= 0:
            return await inter.response.send_message("Bank is full.", ephemeral=True)
        async with db.pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    "UPDATE economy SET wallet=0, bank=bank+$3, updated_at=NOW() "
                    "WHERE guild_id=$1 AND user_id=$2",
                    inter.guild.id, inter.user.id, deposit
                )
        await inter.response.send_message(
            embed=ui.e(
                f"Deposited {emojis.fmt_coin(deposit)} into your bank.\n"
                f"{emojis.TAX} Tax: {emojis.fmt_coin(tax)} (2%)",
                ui.C.WIN
            ), ephemeral=True
        )

    @discord.ui.button(label="📤 Withdraw All", style=discord.ButtonStyle.secondary)
    async def withdraw_all(self, inter: discord.Interaction, btn):
        if inter.user.id != self._ctx.author.id:
            return await inter.response.send_message("Not your balance.", ephemeral=True)
        eco = await db.get_economy(inter.guild.id, inter.user.id)
        amt = eco["bank"]
        if amt <= 0:
            return await inter.response.send_message("Bank is empty.", ephemeral=True)
        await db.pool.execute(
            "UPDATE economy SET wallet=wallet+$3, bank=0, net_worth=net_worth+$3-$3, updated_at=NOW() "
            "WHERE guild_id=$1 AND user_id=$2",
            inter.guild.id, inter.user.id, amt
        )
        await inter.response.send_message(
            embed=ui.e(f"Withdrew {emojis.fmt_coin(amt)} to your wallet.", ui.C.WIN),
            ephemeral=True
        )

    @discord.ui.button(label="🔄 Refresh", style=discord.ButtonStyle.secondary)
    async def refresh(self, inter: discord.Interaction, btn):
        if inter.user.id != self._ctx.author.id:
            return await inter.response.send_message("Not your balance.", ephemeral=True)
        eco    = await db.get_economy(inter.guild.id, self._target.id)
        streak = await db.get_streak(inter.guild.id, self._target.id)
        rank   = await _get_rank(inter.guild.id, self._target.id)
        e      = ui.balance_embed(
            self._target, eco["wallet"], eco["bank"], eco["bank_max"],
            eco["net_worth"], rank, eco["passive"],
            streak.get("daily_streak", 0)
        )
        await inter.response.edit_message(embed=e, view=self)


async def _get_rank(guild_id: int, user_id: int) -> int:
    row = await db.pool.fetchrow(
        "SELECT COUNT(*) AS r FROM economy WHERE guild_id=$1 AND net_worth > "
        "(SELECT net_worth FROM economy WHERE guild_id=$1 AND user_id=$2)",
        guild_id, user_id
    )
    return (row["r"] or 0) + 1


class BalanceCog(commands.Cog, name="Balance"):
    def __init__(self, bot):
        self.bot = bot

    # ── /balance ────────────────────────────────────────────────────
    @commands.hybrid_command(name="balance", aliases=["bal", "wallet"],
                             description="View yours or another user's balance.")
    @discord.app_commands.describe(member="User to check (leave blank for yourself)")
    async def balance(self, ctx, member: discord.Member | None = None):
        if not await check_channel(ctx): return
        await ctx.defer()

        target = member or ctx.author
        eco    = await db.get_economy(ctx.guild.id, target.id)
        streak = await db.get_streak(ctx.guild.id, target.id)
        rank   = await _get_rank(ctx.guild.id, target.id)

        e    = ui.balance_embed(
            target, eco["wallet"], eco["bank"], eco["bank_max"],
            eco["net_worth"], rank, eco["passive"],
            streak.get("daily_streak", 0)
        )
        view = BalanceView(ctx, target) if target == ctx.author else discord.ui.View()
        await ctx.send(embed=e, view=view)

    # ── /deposit ────────────────────────────────────────────────────
    @commands.hybrid_command(name="deposit", aliases=["dep"],
                             description="Move coins from wallet to bank. 2% tax.")
    @discord.app_commands.describe(amount="Amount to deposit (or 'all')")
    async def deposit(self, ctx, amount: str = "all"):
        if not await check_channel(ctx): return
        await ctx.defer()

        eco = await db.get_economy(ctx.guild.id, ctx.author.id)

        if amount.lower() == "all":
            amt = eco["wallet"]
        else:
            try:
                amt = int(amount.replace(",", ""))
            except ValueError:
                return await ctx.send(embed=ui.warn("Invalid amount. Use a number or `all`."))

        if amt <= 0:
            return await ctx.send(embed=ui.warn("Nothing to deposit."))
        if amt > eco["wallet"]:
            return await ctx.send(embed=ui.warn(
                f"You only have {emojis.fmt_coin(eco['wallet'])} in your wallet."
            ))

        space   = eco["bank_max"] - eco["bank"]
        tax     = max(1, int(amt * config.DEPOSIT_TAX))
        net     = amt - tax
        deposit = min(net, space)

        if deposit <= 0:
            return await ctx.send(embed=ui.warn("Your bank is full."))

        async with db.pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    "UPDATE economy SET wallet=wallet-$3, bank=bank+$4, updated_at=NOW() "
                    "WHERE guild_id=$1 AND user_id=$2",
                    ctx.guild.id, ctx.author.id, amt, deposit
                )

        e = ui.e(
            f"{emojis.BANK} Deposited **{emojis.fmt_coin(deposit)}** into your bank.\n"
            f"{emojis.TAX} Tax paid: **{emojis.fmt_coin(tax)}** (2%)\n"
            f"Bank: **{emojis.fmt_coin(eco['bank'] + deposit)}** / {emojis.fmt_coin(eco['bank_max'])}",
            ui.C.WIN, title="📥 Deposit"
        )
        await ctx.send(embed=e)

    # ── /withdraw ───────────────────────────────────────────────────
    @commands.hybrid_command(name="withdraw", aliases=["with"],
                             description="Move coins from bank to wallet. Free.")
    @discord.app_commands.describe(amount="Amount to withdraw (or 'all')")
    async def withdraw(self, ctx, amount: str = "all"):
        if not await check_channel(ctx): return
        await ctx.defer()

        eco = await db.get_economy(ctx.guild.id, ctx.author.id)

        if amount.lower() == "all":
            amt = eco["bank"]
        else:
            try:
                amt = int(amount.replace(",", ""))
            except ValueError:
                return await ctx.send(embed=ui.warn("Invalid amount. Use a number or `all`."))

        if amt <= 0:
            return await ctx.send(embed=ui.warn("Nothing to withdraw."))
        if amt > eco["bank"]:
            return await ctx.send(embed=ui.warn(
                f"Bank only has {emojis.fmt_coin(eco['bank'])}."
            ))

        await db.pool.execute(
            "UPDATE economy SET wallet=wallet+$3, bank=bank-$3, updated_at=NOW() "
            "WHERE guild_id=$1 AND user_id=$2",
            ctx.guild.id, ctx.author.id, amt
        )

        e = ui.e(
            f"{emojis.WALLET} Withdrew **{emojis.fmt_coin(amt)}** to your wallet.\n"
            f"Wallet: **{emojis.fmt_coin(eco['wallet'] + amt)}**",
            ui.C.WIN, title="📤 Withdraw"
        )
        await ctx.send(embed=e)

    # ── /pay ────────────────────────────────────────────────────────
    @commands.hybrid_command(name="pay", description="Send coins to another user.")
    @discord.app_commands.describe(member="Who to pay", amount="How much to send")
    async def pay(self, ctx, member: discord.Member, amount: int):
        if not await check_channel(ctx): return
        await ctx.defer()

        if member.id == ctx.author.id:
            return await ctx.send(embed=ui.warn("You can't pay yourself."))
        if member.bot:
            return await ctx.send(embed=ui.warn("Bots don't accept payments."))
        if amount <= 0:
            return await ctx.send(embed=ui.warn("Amount must be positive."))

        # Anti-exploit: rate limit 3/hour
        pay_row = await db.pool.fetchrow(
            "SELECT count, window_start FROM pay_log WHERE guild_id=$1 AND user_id=$2",
            ctx.guild.id, ctx.author.id
        )
        now = datetime.now(timezone.utc)
        if pay_row:
            ws = pay_row["window_start"]
            if ws.tzinfo is None: ws = ws.replace(tzinfo=timezone.utc)
            if (now - ws).total_seconds() < 3600 and pay_row["count"] >= config.PAY_RATE_LIMIT:
                reset_unix = int((ws + timedelta(hours=1)).timestamp())
                return await ctx.send(embed=ui.warn(
                    f"Pay rate limit reached (3/hour).\nResets <t:{reset_unix}:R>."
                ))

        # Anti-exploit: 7 day account age gate on recipient
        if member.created_at:
            age_days = (now - member.created_at.replace(tzinfo=timezone.utc)).days
            if age_days < config.MIN_ACCOUNT_AGE_DAYS:
                return await ctx.send(embed=ui.warn(
                    f"**{member.display_name}**'s account is too new to receive payments."
                ))

        ok = await db.transfer(ctx.guild.id, ctx.author.id, member.id, amount)
        if not ok:
            return await ctx.send(embed=ui.warn(
                f"Insufficient funds. You have {emojis.fmt_coin(await db.get_wallet(ctx.guild.id, ctx.author.id))}."
            ))

        # Update rate limit counter
        if pay_row and (now - (pay_row["window_start"].replace(tzinfo=timezone.utc)
                               if pay_row["window_start"].tzinfo is None
                               else pay_row["window_start"])).total_seconds() < 3600:
            await db.pool.execute(
                "UPDATE pay_log SET count=count+1 WHERE guild_id=$1 AND user_id=$2",
                ctx.guild.id, ctx.author.id
            )
        else:
            await db.pool.execute(
                "INSERT INTO pay_log (guild_id, user_id, count, window_start) VALUES ($1,$2,1,$3) "
                "ON CONFLICT (guild_id, user_id) DO UPDATE SET count=1, window_start=$3",
                ctx.guild.id, ctx.author.id, now
            )

        e = ui.e(
            f"Sent **{emojis.fmt_coin(amount)}** to {member.mention}.",
            ui.C.WIN, title="💸 Payment Sent"
        )
        e.set_footer(text=f"From {ctx.author.display_name}")
        await ctx.send(embed=e)

        try:
            await member.send(embed=ui.e(
                f"**{ctx.author.display_name}** sent you **{emojis.fmt_coin(amount)}**"
                f" in **{ctx.guild.name}**.",
                ui.C.WIN, title="💸 You received coins!"
            ))
        except Exception:
            pass

    # ── /give ────────────────────────────────────────────────────────
    @commands.hybrid_command(name="give", description="Give an item directly to another user. No coins.")
    @discord.app_commands.describe(member="Who to give to", item_key="Item key (e.g. padlock)",
                                   amount="Quantity (default 1)")
    async def give(self, ctx, member: discord.Member, item_key: str, amount: int = 1):
        if not await check_channel(ctx): return
        await ctx.defer()

        from items.item_db import ITEMS
        item_key = item_key.lower().strip()
        info     = ITEMS.get(item_key)

        if not info:
            return await ctx.send(embed=ui.warn(
                f"Unknown item `{item_key}`. Check `/inv` for your item keys."
            ))
        if not info.get("tradable", True):
            return await ctx.send(embed=ui.warn("That item cannot be traded."))
        if member.id == ctx.author.id:
            return await ctx.send(embed=ui.warn("You can't give items to yourself."))
        if member.bot:
            return await ctx.send(embed=ui.warn("Bots don't accept items."))
        if amount < 1:
            return await ctx.send(embed=ui.warn("Amount must be at least 1."))

        ok = await db.remove_item(ctx.guild.id, ctx.author.id, item_key, amount)
        if not ok:
            return await ctx.send(embed=ui.warn("You don't have enough of that item."))

        await db.add_item(ctx.guild.id, member.id, item_key, amount)
        icon = emojis.get_item(item_key)
        e    = ui.e(
            f"Gave {icon} **{info['name']}** ×{amount} to {member.mention}.",
            ui.C.WIN, title="🤝 Item Transferred"
        )
        await ctx.send(embed=e)


async def setup(bot):
    await bot.add_cog(BalanceCog(bot))
