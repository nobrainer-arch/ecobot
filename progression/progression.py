"""
progression/leaderboard.py + prestige.py + profile.py
All in one file for brevity — each is its own Cog.
"""
import discord
from discord.ext import commands
from datetime import datetime, timezone

import db
import core.ui as ui
import emojis
from core.checks import check_channel
from progression.badges import award_badge, check_economy_badges


# ══════════════════════════════════════════════════════════════════
#   LEADERBOARD
# ══════════════════════════════════════════════════════════════════

class LBView(discord.ui.View):
    def __init__(self, ctx, guild: discord.Guild):
        super().__init__(timeout=90)
        self.ctx   = ctx
        self.guild = guild
        self.sort  = "net_worth"
        self._active_button("net_worth")

    def _active_button(self, sort: str):
        for item in self.children:
            if isinstance(item, discord.ui.Button) and hasattr(item, "_sort"):
                item.style = discord.ButtonStyle.primary if item._sort == sort else discord.ButtonStyle.secondary

    async def _render(self) -> discord.Embed:
        rows = await db.get_leaderboard(self.guild.id, self.sort)
        labels = {"net_worth": "Net Worth", "wallet": "Wallet", "bank": "Bank"}
        return ui.leaderboard_embed(self.guild, rows, labels.get(self.sort, "Net Worth"))

    @discord.ui.button(label="💰 Net Worth", style=discord.ButtonStyle.primary, row=0)
    async def nw_btn(self, inter, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your menu.", ephemeral=True)
        self.sort = "net_worth"
        self._active_button("net_worth")
        btn._sort = "net_worth"
        await inter.response.edit_message(embed=await self._render(), view=self)

    @discord.ui.button(label="👛 Wallet", style=discord.ButtonStyle.secondary, row=0)
    async def w_btn(self, inter, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your menu.", ephemeral=True)
        self.sort = "wallet"
        self._active_button("wallet")
        await inter.response.edit_message(embed=await self._render(), view=self)

    @discord.ui.button(label="🏦 Bank", style=discord.ButtonStyle.secondary, row=0)
    async def b_btn(self, inter, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your menu.", ephemeral=True)
        self.sort = "bank"
        self._active_button("bank")
        await inter.response.edit_message(embed=await self._render(), view=self)

    @discord.ui.button(label="🔄", style=discord.ButtonStyle.secondary, row=0)
    async def refresh(self, inter, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your menu.", ephemeral=True)
        await inter.response.edit_message(embed=await self._render(), view=self)


class LeaderboardCog(commands.Cog, name="Leaderboard"):
    def __init__(self, bot): self.bot = bot

    @commands.hybrid_command(name="leaderboard", aliases=["lb", "rich"],
                             description="Server wealth leaderboard.")
    async def leaderboard(self, ctx):
        if not await check_channel(ctx): return
        await ctx.defer()

        rows = await db.get_leaderboard(ctx.guild.id)
        e    = ui.leaderboard_embed(ctx.guild, rows)
        view = LBView(ctx, ctx.guild)
        view.nw_btn._sort = "net_worth"
        view.w_btn._sort  = "wallet"
        view.b_btn._sort  = "bank"
        await ctx.send(embed=e, view=view)


# ══════════════════════════════════════════════════════════════════
#   PRESTIGE
# ══════════════════════════════════════════════════════════════════

PRESTIGE_REQUIREMENTS = {
    1: {"net_worth": 500_000,   "level": 1},
    2: {"net_worth": 2_000_000, "level": 2},
    3: {"net_worth": 10_000_000,"level": 3},
}

class PrestigeConfirmView(discord.ui.View):
    def __init__(self, ctx, current_level: int, eco: dict):
        super().__init__(timeout=30)
        self.ctx   = ctx
        self.level = current_level
        self.eco   = eco

    @discord.ui.button(label="⭐ Confirm Prestige", style=discord.ButtonStyle.danger)
    async def confirm(self, inter: discord.Interaction, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not yours.", ephemeral=True)
        for c in self.children: c.disabled = True

        new_level = self.level + 1
        mult      = 1.0 + (new_level * 0.05)

        async with db.pool.acquire() as conn:
            async with conn.transaction():
                # Reset wallet, bank, inventory — keep badges and prestige history
                total_earned = self.eco["wallet"] + self.eco["bank"] + self.eco["net_worth"]
                await conn.execute(
                    "UPDATE economy SET wallet=0, bank=0, net_worth=0, bank_max=50000, updated_at=NOW() "
                    "WHERE guild_id=$1 AND user_id=$2",
                    inter.guild.id, inter.user.id
                )
                await conn.execute(
                    "DELETE FROM inventory WHERE guild_id=$1 AND user_id=$2",
                    inter.guild.id, inter.user.id
                )
                await conn.execute(
                    "DELETE FROM active_effects WHERE guild_id=$1 AND user_id=$2",
                    inter.guild.id, inter.user.id
                )
                await conn.execute(
                    """INSERT INTO prestige (guild_id, user_id, prestige_level, last_prestige, total_earned)
                       VALUES ($1,$2,$3,NOW(),$4)
                       ON CONFLICT (guild_id, user_id) DO UPDATE SET
                       prestige_level=$3, last_prestige=NOW(),
                       total_earned=prestige.total_earned+$4""",
                    inter.guild.id, inter.user.id, new_level, total_earned
                )

        stars = emojis.PRESTIGE * new_level
        await award_badge(inter.guild.id, inter.user.id, "first_prestige")
        if new_level >= 3:
            await award_badge(inter.guild.id, inter.user.id, "triple_prestige")

        e = ui.e(
            f"# {stars} Prestige {new_level} achieved!\n\n"
            f"Everything has been reset.\n"
            f"Permanent income multiplier: **×{mult:.2f}** on all earnings.\n\n"
            f"Start fresh. Go further.",
            ui.C.PRESTIGE, title=f"⭐ Prestige {new_level}"
        )
        await inter.response.edit_message(embed=e, view=self)

    @discord.ui.button(label="✖ Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, inter: discord.Interaction, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not yours.", ephemeral=True)
        for c in self.children: c.disabled = True
        await inter.response.edit_message(
            embed=ui.warn("Prestige cancelled. Nothing was changed."), view=self
        )


class PrestigeCog(commands.Cog, name="Prestige"):
    def __init__(self, bot): self.bot = bot

    @commands.hybrid_command(name="prestige",
                             description="Reset everything for a permanent income multiplier star.")
    async def prestige(self, ctx):
        if not await check_channel(ctx): return
        await ctx.defer()

        eco  = await db.get_economy(ctx.guild.id, ctx.author.id)
        pres = await db.get_prestige(ctx.guild.id, ctx.author.id)
        cur  = pres.get("prestige_level", 0)
        nxt  = cur + 1

        req = PRESTIGE_REQUIREMENTS.get(nxt)
        if not req:
            return await ctx.send(embed=ui.e(
                f"You've reached **maximum prestige** ({cur} ⭐).\n"
                f"You are a legend.",
                ui.C.PRESTIGE
            ))

        nw_ok = eco["net_worth"] >= req["net_worth"]

        if not nw_ok:
            return await ctx.send(embed=ui.e(
                f"**Prestige {nxt}** requirements:\n\n"
                f"{'✅' if nw_ok else '❌'} Net worth: "
                f"{emojis.fmt_coin(eco['net_worth'])} / {emojis.fmt_coin(req['net_worth'])}\n\n"
                f"Keep grinding.",
                ui.C.WARN, title=f"⭐ Prestige {nxt} — Not Ready"
            ))

        mult = 1.0 + (nxt * 0.05)
        e    = ui.e(
            f"**You're ready for Prestige {nxt}!** {emojis.PRESTIGE * nxt}\n\n"
            f"**⚠️ WARNING — This resets:**\n"
            f"• Wallet, bank, and all inventory\n"
            f"• Active effects and cooldowns\n\n"
            f"**You KEEP:**\n"
            f"• All badges\n"
            f"• Prestige history\n\n"
            f"**Reward:** Permanent **×{mult:.2f}** income multiplier on ALL earnings.\n\n"
            f"Are you sure?",
            ui.C.PRESTIGE, title=f"⭐ Prestige {nxt}"
        )
        await ctx.send(embed=e, view=PrestigeConfirmView(ctx, cur, eco))


# ══════════════════════════════════════════════════════════════════
#   PROFILE
# ══════════════════════════════════════════════════════════════════

class ProfileCog(commands.Cog, name="Profile"):
    def __init__(self, bot): self.bot = bot

    @commands.hybrid_command(name="profile", aliases=["p"],
                             description="View your or another user's profile.")
    @discord.app_commands.describe(member="User to view")
    async def profile(self, ctx, member: discord.Member | None = None):
        if not await check_channel(ctx): return
        await ctx.defer()

        target  = member or ctx.author
        eco     = await db.get_economy(ctx.guild.id, target.id)
        streak  = await db.get_streak(ctx.guild.id, target.id)
        prestige= await db.get_prestige(ctx.guild.id, target.id)
        rows    = await db.pool.fetch(
            "SELECT badge_id FROM user_badges WHERE guild_id=$1 AND user_id=$2 ORDER BY earned_at DESC",
            ctx.guild.id, target.id
        )
        badges  = [r["badge_id"] for r in rows]

        from progression.badges import BADGES
        badge_icons = [
            BADGES[b]["name"].split(" ", 1)[0]
            for b in badges[:6] if b in BADGES
        ]

        e    = ui.profile_embed(target, eco, streak, prestige, badge_icons)
        view = ProfileView(ctx, target, eco, streak, prestige) if target == ctx.author else discord.ui.View()
        await ctx.send(embed=e, view=view)

    @commands.hybrid_command(name="networth", aliases=["nw"],
                             description="Quick net worth check.")
    @discord.app_commands.describe(member="User to check")
    async def networth(self, ctx, member: discord.Member | None = None):
        if not await check_channel(ctx): return
        await ctx.defer()

        target = member or ctx.author
        eco    = await db.get_economy(ctx.guild.id, target.id)
        e      = ui.e(
            f"{emojis.NETWORTH} **{target.display_name}'s** net worth:\n"
            f"# {emojis.fmt_coin(eco['net_worth'])}",
            ui.C.ECONOMY
        )
        await ctx.send(embed=e)


class ProfileView(discord.ui.View):
    def __init__(self, ctx, member, eco, streak, prestige):
        super().__init__(timeout=90)
        self.ctx      = ctx
        self.member   = member
        self.eco      = eco
        self.streak   = streak
        self.prestige = prestige

    @discord.ui.button(label="🔄 Refresh", style=discord.ButtonStyle.secondary)
    async def refresh(self, inter: discord.Interaction, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your profile.", ephemeral=True)
        eco      = await db.get_economy(inter.guild.id, self.member.id)
        streak   = await db.get_streak(inter.guild.id, self.member.id)
        prestige = await db.get_prestige(inter.guild.id, self.member.id)
        rows     = await db.pool.fetch(
            "SELECT badge_id FROM user_badges WHERE guild_id=$1 AND user_id=$2 ORDER BY earned_at DESC LIMIT 6",
            inter.guild.id, self.member.id
        )
        from progression.badges import BADGES
        badge_icons = [
            BADGES[r["badge_id"]]["name"].split(" ", 1)[0]
            for r in rows if r["badge_id"] in BADGES
        ]
        e = ui.profile_embed(self.member, eco, streak, prestige, badge_icons)
        await inter.response.edit_message(embed=e, view=self)


async def setup(bot):
    await bot.add_cog(LeaderboardCog(bot))
    await bot.add_cog(PrestigeCog(bot))
    await bot.add_cog(ProfileCog(bot))
