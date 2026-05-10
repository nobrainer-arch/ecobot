"""
admin/economy_health.py — Economy health monitoring.
Background tasks: hourly snapshots, lottery draws, market expiry cleanup.
Admin command: /econ dashboard
Inflation auto-correction: reduces grind payouts when supply grows too fast.
"""
import discord
from discord.ext import commands
from discord.ext import tasks
from datetime import datetime, timezone, timedelta
import random

import db
import core.ui as ui
from core.checks import check_channel


async def get_inflation_rate(guild_id: int) -> float:
    """
    Compare total supply now vs 7 days ago.
    Returns growth as a float (0.10 = 10% growth).
    """
    rows = await db.pool.fetch(
        """SELECT total_supply, snapshot_at FROM economy_health
           WHERE guild_id=$1
           ORDER BY snapshot_at DESC
           LIMIT 168""",  # last 168 hours = 7 days
        guild_id
    )
    if len(rows) < 2:
        return 0.0
    newest = rows[0]["total_supply"]
    oldest = rows[-1]["total_supply"]
    if oldest <= 0:
        return 0.0
    return (newest - oldest) / oldest


async def get_inflation_multiplier(guild_id: int) -> float:
    """
    Returns payout multiplier based on inflation rate.
    Applied to ALL grind payouts automatically.
    >30% weekly growth → 0.55×
    >20% → 0.70×
    >10% → 0.85×
    Normal → 1.0×
    """
    rate = await get_inflation_rate(guild_id)
    if rate > 0.30: return 0.55
    if rate > 0.20: return 0.70
    if rate > 0.10: return 0.85
    return 1.00


async def _run_lottery_draw(bot: commands.Bot):
    """Pick lottery winners for all guilds. Runs 2× daily."""
    for guild in bot.guilds:
        pool_row = await db.pool.fetchrow(
            "SELECT value FROM active_effects WHERE guild_id=$1 AND user_id=0 AND effect_type='lottery_pool'",
            guild.id
        )
        if not pool_row or pool_row["value"] < 1000:
            continue

        jackpot = int(pool_row["value"])

        # Get all entries
        rows = await db.pool.fetch(
            "SELECT user_id, quantity FROM inventory WHERE guild_id=$1 AND item_key='lottery_ticket_entry'",
            guild.id
        )
        if not rows:
            continue

        # Weighted draw
        pool    = []
        for r in rows:
            pool.extend([r["user_id"]] * r["quantity"])

        if not pool:
            continue

        winner_id = random.choice(pool)
        payout    = int(jackpot * 0.60)  # 60% to winner, 40% house

        await db.add_wallet(guild.id, winner_id, payout)

        # Clear pool and tickets
        await db.pool.execute(
            "DELETE FROM active_effects WHERE guild_id=$1 AND user_id=0 AND effect_type='lottery_pool'",
            guild.id
        )
        await db.pool.execute(
            "DELETE FROM inventory WHERE guild_id=$1 AND item_key='lottery_ticket_entry'",
            guild.id
        )

        winner = guild.get_member(winner_id)
        if winner:
            try:
                await winner.send(embed=ui.e(
                    f"🎰 **Lottery Draw in {guild.name}!**\n\n"
                    f"You won the jackpot! **+{db.coins(payout)}**\n"
                    f"Jackpot pool was {db.coins(jackpot)}.",
                    ui.C.PRESTIGE, title="🎰 You Won the Lottery!"
                ))
            except Exception:
                pass

        # Announce in system channel
        ch = guild.system_channel
        if ch:
            try:
                await ch.send(embed=ui.e(
                    f"🎰 **Lottery Draw!**\n\n"
                    f"🏆 **{winner.display_name if winner else 'Unknown'}** won "
                    f"**{payout:,}** 🪙 from a {jackpot:,} 🪙 jackpot!\n\n"
                    f"Next draw in 12 hours. Buy tickets with `/lottery`.",
                    ui.C.PRESTIGE, title="🎰 Lottery Results!"
                ))
            except Exception:
                pass


class EconomyHealthCog(commands.Cog, name="EconomyHealth"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.snapshot_task.start()
        self.lottery_task.start()
        self.cleanup_task.start()

    def cog_unload(self):
        self.snapshot_task.cancel()
        self.lottery_task.cancel()
        self.cleanup_task.cancel()

    # ── Background tasks ────────────────────────────────────────────

    @tasks.loop(hours=1)
    async def snapshot_task(self):
        """Hourly economy snapshot for inflation tracking."""
        for guild in self.bot.guilds:
            try:
                row = await db.pool.fetchrow(
                    """SELECT
                           SUM(wallet) AS tw,
                           SUM(bank)   AS tb,
                           COUNT(*)    AS au
                       FROM economy
                       WHERE guild_id=$1
                       AND updated_at > NOW() - INTERVAL '7 days'""",
                    guild.id
                )
                if not row:
                    continue
                tw = row["tw"] or 0
                tb = row["tb"] or 0
                await db.pool.execute(
                    """INSERT INTO economy_health
                           (guild_id, total_wallet, total_bank, total_supply, active_users)
                       VALUES ($1,$2,$3,$4,$5)""",
                    guild.id, tw, tb, tw + tb, row["au"] or 0
                )
                # Prune old snapshots (keep 30 days)
                await db.pool.execute(
                    "DELETE FROM economy_health WHERE guild_id=$1 AND snapshot_at < NOW() - INTERVAL '30 days'",
                    guild.id
                )
            except Exception as e:
                print(f"Snapshot error {guild.id}: {e}")

    @tasks.loop(hours=12)
    async def lottery_task(self):
        """Lottery draw twice daily."""
        try:
            await _run_lottery_draw(self.bot)
        except Exception as e:
            print(f"Lottery error: {e}")

    @tasks.loop(hours=6)
    async def cleanup_task(self):
        """Remove expired market listings and return items to sellers."""
        try:
            expired = await db.pool.fetch(
                "SELECT * FROM market WHERE expires_at < NOW()"
            )
            for row in expired:
                await db.add_item(row["guild_id"], row["seller_id"],
                                  row["item_key"], row["quantity"])
                seller = self.bot.get_guild(row["guild_id"])
                if seller:
                    m = seller.get_member(row["seller_id"])
                    if m:
                        try:
                            from items.item_db import ITEMS
                            info = ITEMS.get(row["item_key"], {})
                            await m.send(embed=ui.e(
                                f"🏷️ Your listing for **{info.get('name', row['item_key'])}** "
                                f"×{row['quantity']} expired and was returned to your inventory.",
                                ui.C.WARN
                            ))
                        except Exception:
                            pass
            if expired:
                await db.pool.execute("DELETE FROM market WHERE expires_at < NOW()")

            # Clean up expired active effects
            await db.pool.execute(
                "DELETE FROM active_effects WHERE expires_at IS NOT NULL AND expires_at < NOW()"
            )
        except Exception as e:
            print(f"Cleanup error: {e}")

    @snapshot_task.before_loop
    @lottery_task.before_loop
    @cleanup_task.before_loop
    async def before_tasks(self):
        await self.bot.wait_until_ready()

    # ── Admin dashboard ─────────────────────────────────────────────

    @commands.hybrid_command(name="econdash",
                             description="[Admin] View server economy health dashboard.")
    @commands.has_permissions(manage_guild=True)
    async def econdash(self, ctx):
        await ctx.defer()

        snap = await db.pool.fetchrow(
            """SELECT total_wallet, total_bank, total_supply, active_users, snapshot_at
               FROM economy_health WHERE guild_id=$1
               ORDER BY snapshot_at DESC LIMIT 1""",
            ctx.guild.id
        )

        if not snap:
            return await ctx.send(embed=ui.warn(
                "No economy data yet. Wait up to 1 hour for the first snapshot."
            ))

        snap     = dict(snap)
        rate     = await get_inflation_rate(ctx.guild.id)
        mult     = await get_inflation_multiplier(ctx.guild.id)
        status   = ("🟢 Healthy"  if rate < 0.10 else
                    "🟡 Elevated" if rate < 0.20 else
                    "🔴 Inflating")

        # Top 3 richest
        top = await db.pool.fetch(
            "SELECT user_id, net_worth FROM economy WHERE guild_id=$1 ORDER BY net_worth DESC LIMIT 3",
            ctx.guild.id
        )

        e = discord.Embed(title=f"📊 Economy Health — {ctx.guild.name}", color=ui.C.INFO)
        e.add_field(name="💰 Total Supply",
                    value=f"{snap['total_supply']:,} 🪙", inline=True)
        e.add_field(name="👛 In Wallets",
                    value=f"{snap['total_wallet']:,} 🪙", inline=True)
        e.add_field(name="🏦 In Banks",
                    value=f"{snap['total_bank']:,} 🪙", inline=True)
        e.add_field(name="📈 7-Day Growth",
                    value=f"{rate*100:.1f}%", inline=True)
        e.add_field(name="👥 Active Users (7d)",
                    value=str(snap["active_users"]), inline=True)
        e.add_field(name="📉 Payout Mult",
                    value=f"×{mult:.2f} {'(⚠️ reduced)' if mult < 1.0 else '(normal)'}", inline=True)
        e.add_field(name="Status", value=status, inline=True)
        e.add_field(name="🕐 Last Snapshot",
                    value=f"<t:{int(snap['snapshot_at'].timestamp())}:R>", inline=True)

        if top:
            lines = []
            for r in top:
                m = ctx.guild.get_member(r["user_id"])
                name = m.display_name if m else f"<@{r['user_id']}>"
                lines.append(f"{name} — {r['net_worth']:,} 🪙")
            e.add_field(name="🏆 Top 3 Net Worth", value="\n".join(lines), inline=False)

        if mult < 1.0:
            e.add_field(
                name="⚠️ Inflation Correction Active",
                value=(
                    f"Supply grew {rate*100:.0f}% in 7 days (threshold: 10%).\n"
                    f"Grind payouts reduced to ×{mult:.2f} automatically.\n"
                    f"Will restore when growth normalises."
                ),
                inline=False
            )

        e.set_footer(text="Snapshots every hour • Data resets after 30 days")
        await ctx.send(embed=e)

    @commands.hybrid_command(name="econreset",
                             description="[Admin] Manually trigger economy snapshot.")
    @commands.has_permissions(administrator=True)
    async def econreset(self, ctx):
        await ctx.defer()
        self.snapshot_task.restart()
        await ctx.send(embed=ui.e("📊 Snapshot task restarted.", ui.C.WIN))

    @commands.hybrid_command(name="lotteryrun",
                             description="[Admin] Manually run a lottery draw.")
    @commands.has_permissions(administrator=True)
    async def lotteryrun(self, ctx):
        await ctx.defer()
        await _run_lottery_draw(self.bot)
        await ctx.send(embed=ui.e("🎰 Lottery draw executed.", ui.C.WIN))


async def setup(bot):
    await bot.add_cog(EconomyHealthCog(bot))
