"""
progression/badges.py — Achievement system.
30+ badges. Each badge tracks a specific milestone.
Unlocked automatically via award_badge() called from other cogs.
"""
import discord
from discord.ext import commands
from datetime import datetime, timezone

import db
import core.ui as ui
import emojis
from core.checks import check_channel

# ── Badge definitions ──────────────────────────────────────────────
BADGES: dict[str, dict] = {
    # Economy milestones
    "first_coins":    {"name": "🪙 First Coins",       "desc": "Earn your first coins.",                    "secret": False},
    "thousandaire":   {"name": "💰 Thousandaire",       "desc": "Reach 1,000 coins net worth.",              "secret": False},
    "millionaire":    {"name": "💎 Millionaire",        "desc": "Reach 1,000,000 coins net worth.",          "secret": False},
    "big_bank":       {"name": "🏦 Big Bank",           "desc": "Have 100,000 coins in the bank.",           "secret": False},
    "wallet_full":    {"name": "👛 Stuffed Wallet",     "desc": "Have 50,000 coins in your wallet.",         "secret": False},

    # Work milestones
    "first_work":     {"name": "👷 Clock In",           "desc": "Use /work for the first time.",             "secret": False},
    "hard_worker":    {"name": "⚒️ Hard Worker",        "desc": "Use /work 50 times.",                      "secret": False},
    "workaholic":     {"name": "😵 Workaholic",         "desc": "Use /work 500 times.",                     "secret": True},

    # Daily streak
    "week_streak":    {"name": "🔥 Week Streak",        "desc": "Maintain a 7-day daily streak.",            "secret": False},
    "month_streak":   {"name": "📅 Monthly",            "desc": "Maintain a 30-day daily streak.",           "secret": False},
    "century_streak": {"name": "💯 Centurion",          "desc": "Maintain a 100-day daily streak.",          "secret": True},

    # Theft
    "first_rob":      {"name": "🤏 Five Finger Discount","desc": "Successfully rob someone.",                "secret": False},
    "pro_robber":     {"name": "🦹 Pro Robber",         "desc": "Successfully rob 25 times.",                "secret": False},
    "heist_master":   {"name": "🏦 Heist Master",       "desc": "Complete a /bankrob.",                     "secret": False},
    "got_caught":     {"name": "🚔 Amateur Hour",       "desc": "Get caught robbing 10 times.",              "secret": True},
    "padlock_breaker":{"name": "🔧 Padlock Breaker",    "desc": "Break someone's padlock with bolt cutters.","secret": False},

    # Gambling
    "first_gamble":   {"name": "🎰 First Bet",         "desc": "Gamble for the first time.",                "secret": False},
    "blackjack_bj":   {"name": "🃏 Natural 21",        "desc": "Hit a natural blackjack.",                  "secret": False},
    "slots_jackpot":  {"name": "7️⃣ One Armed Bandit",  "desc": "Hit the triple 7 jackpot on slots.",       "secret": True},
    "highlow_x5":     {"name": "📈 Multiplier King",   "desc": "Reach ×5 in a single High-Low game.",      "secret": False},
    "big_winner":     {"name": "🏆 Big Winner",        "desc": "Win 10,000 coins in a single gamble.",      "secret": False},
    "big_loser":      {"name": "💸 It Is What It Is",  "desc": "Lose 10,000 coins in a single gamble.",    "secret": True},

    # Items
    "first_purchase": {"name": "🛍️ First Purchase",    "desc": "Buy your first item from the shop.",        "secret": False},
    "padlocked":      {"name": "🔒 Paranoid",           "desc": "Equip a padlock.",                         "secret": False},
    "landmined":      {"name": "💣 Minefield",          "desc": "Set a landmine.",                          "secret": False},
    "survived_death": {"name": "💊 Cat Lives",          "desc": "Survive a death event with a Lifesaver.",  "secret": False},
    "box_opener":     {"name": "📦 Unboxer",            "desc": "Open 10 mystery boxes.",                   "secret": False},

    # Market
    "first_listing":  {"name": "🏷️ Market Rookie",     "desc": "List your first item on the market.",      "secret": False},
    "market_mogul":   {"name": "📊 Market Mogul",       "desc": "Complete 10 market sales.",                "secret": False},

    # Social
    "coin_bomber":    {"name": "🎰 Generous",           "desc": "Drop a coin bomb.",                        "secret": False},
    "paid_it_forward":{"name": "💸 Pay It Forward",    "desc": "Send coins to 5 different people.",        "secret": False},

    # Prestige
    "first_prestige": {"name": "⭐ Rising Star",        "desc": "Prestige for the first time.",              "secret": False},
    "triple_prestige":{"name": "🌟 Legend",             "desc": "Reach prestige level 3.",                  "secret": True},

    # Hidden / fun
    "beg_100":        {"name": "🤲 Professional Beggar","desc": "Use /beg 100 times.",                      "secret": True},
    "crime_lord":     {"name": "👑 Crime Lord",         "desc": "Attempt crime 100 times.",                 "secret": True},
}

PAGE_SIZE = 9


async def award_badge(guild_id: int, user_id: int, badge_id: str) -> bool:
    """
    Award a badge if not already earned. Returns True if newly awarded.
    Called from other cogs: await badges.award_badge(gid, uid, "first_work")
    """
    if badge_id not in BADGES:
        return False
    existing = await db.pool.fetchval(
        "SELECT 1 FROM user_badges WHERE guild_id=$1 AND user_id=$2 AND badge_id=$3",
        guild_id, user_id, badge_id
    )
    if existing:
        return False
    await db.pool.execute(
        "INSERT INTO user_badges (guild_id, user_id, badge_id) VALUES ($1,$2,$3) ON CONFLICT DO NOTHING",
        guild_id, user_id, badge_id
    )
    return True


async def check_economy_badges(guild_id: int, user_id: int):
    """Check and award economy milestone badges. Call after any wallet change."""
    eco = await db.get_economy(guild_id, user_id)
    nw  = eco.get("net_worth", 0)
    if nw >= 1:          await award_badge(guild_id, user_id, "first_coins")
    if nw >= 1_000:      await award_badge(guild_id, user_id, "thousandaire")
    if nw >= 1_000_000:  await award_badge(guild_id, user_id, "millionaire")
    if eco.get("bank", 0) >= 100_000: await award_badge(guild_id, user_id, "big_bank")
    if eco.get("wallet", 0) >= 50_000: await award_badge(guild_id, user_id, "wallet_full")


class BadgesView(discord.ui.View):
    def __init__(self, ctx, member: discord.Member, earned: set, pages: list):
        super().__init__(timeout=120)
        self.ctx    = ctx
        self.member = member
        self.earned = earned
        self.pages  = pages
        self.page   = 0
        self._update()

    def _update(self):
        self.prev_btn.disabled = self.page == 0
        self.next_btn.disabled = self.page >= len(self.pages) - 1
        self.page_lbl.label    = f"{self.page+1}/{len(self.pages)}"

    def _build_embed(self) -> discord.Embed:
        chunk = self.pages[self.page] if self.pages else []
        e = discord.Embed(
            title=f"{emojis.BADGE} {self.member.display_name}'s Badges",
            color=ui.C.PRESTIGE
        )
        e.set_thumbnail(url=self.member.display_avatar.url)
        total_earned = len(self.earned)
        total_badges = len([b for b in BADGES.values() if not b.get("secret")])
        e.description = (
            f"**{total_earned}** badges earned "
            f"({total_badges} visible + hidden)\n"
        )
        for badge_id, info in chunk:
            has   = badge_id in self.earned
            secret = info.get("secret", False)
            if secret and not has:
                e.add_field(
                    name="❓ ???",
                    value="*Secret badge — keep playing to discover it.*",
                    inline=True
                )
            else:
                icon  = "✅" if has else "⬜"
                e.add_field(
                    name=f"{icon} {info['name']}",
                    value=info["desc"],
                    inline=True
                )
        e.set_footer(text=f"Page {self.page+1}/{len(self.pages)} • {len(self.earned)} earned")
        return e

    @discord.ui.button(label="◀", style=discord.ButtonStyle.secondary, row=0)
    async def prev_btn(self, inter, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your menu.", ephemeral=True)
        self.page = max(0, self.page - 1)
        self._update()
        await inter.response.edit_message(embed=self._build_embed(), view=self)

    @discord.ui.button(label="1/1", style=discord.ButtonStyle.secondary, disabled=True, row=0)
    async def page_lbl(self, inter, btn): pass

    @discord.ui.button(label="▶", style=discord.ButtonStyle.secondary, row=0)
    async def next_btn(self, inter, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your menu.", ephemeral=True)
        self.page = min(len(self.pages) - 1, self.page + 1)
        self._update()
        await inter.response.edit_message(embed=self._build_embed(), view=self)

    @discord.ui.button(label="🔄", style=discord.ButtonStyle.secondary, row=0)
    async def refresh(self, inter, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your menu.", ephemeral=True)
        rows  = await db.pool.fetch(
            "SELECT badge_id FROM user_badges WHERE guild_id=$1 AND user_id=$2",
            inter.guild.id, self.member.id
        )
        self.earned = {r["badge_id"] for r in rows}
        await inter.response.edit_message(embed=self._build_embed(), view=self)


class BadgesCog(commands.Cog, name="Badges"):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="badges", description="View earned badges and achievements.")
    @discord.app_commands.describe(member="User to view (default: yourself)")
    async def badges(self, ctx, member: discord.Member | None = None):
        if not await check_channel(ctx): return
        await ctx.defer()

        target = member or ctx.author
        rows   = await db.pool.fetch(
            "SELECT badge_id FROM user_badges WHERE guild_id=$1 AND user_id=$2",
            ctx.guild.id, target.id
        )
        earned = {r["badge_id"] for r in rows}

        all_badges = list(BADGES.items())
        pages      = [all_badges[i:i+PAGE_SIZE] for i in range(0, len(all_badges), PAGE_SIZE)]

        view = BadgesView(ctx, target, earned, pages)
        await ctx.send(embed=view._build_embed(), view=view)


async def setup(bot):
    await bot.add_cog(BadgesCog(bot))
