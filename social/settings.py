"""
social/settings.py — /settings /help /usecd
Passive mode, notification prefs, cooldown skip.
"""
import discord
from discord.ext import commands
from datetime import datetime, timezone, timedelta

import db
import config
import core.ui as ui
import emojis
from core.checks import check_channel


class SettingsView(discord.ui.View):
    def __init__(self, ctx, eco: dict):
        super().__init__(timeout=120)
        self.ctx = ctx
        self.eco = eco
        self._update()

    def _update(self):
        passive = self.eco.get("passive", False)
        self.passive_btn.label = "🛡️ Passive: ON" if passive else "🛡️ Passive: OFF"
        self.passive_btn.style = (discord.ButtonStyle.success if passive
                                  else discord.ButtonStyle.secondary)

    @discord.ui.button(label="🛡️ Passive: OFF", style=discord.ButtonStyle.secondary, row=0)
    async def passive_btn(self, inter: discord.Interaction, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your settings.", ephemeral=True)

        current = self.eco.get("passive", False)

        if current:
            # Turning OFF → apply cooldown before they can rob
            await db.pool.execute(
                "UPDATE economy SET passive=FALSE, updated_at=NOW() WHERE guild_id=$1 AND user_id=$2",
                inter.guild.id, inter.user.id
            )
            await db.set_cooldown(inter.guild.id, inter.user.id, "passive_left", config.PASSIVE_TOGGLE_CD)
            self.eco["passive"] = False
            msg = f"🛡️ Passive mode **disabled**.\nYou can rob others again <t:{int((datetime.now(timezone.utc)+timedelta(seconds=config.PASSIVE_TOGGLE_CD)).timestamp())}:R>."
        else:
            await db.pool.execute(
                "UPDATE economy SET passive=TRUE, updated_at=NOW() WHERE guild_id=$1 AND user_id=$2",
                inter.guild.id, inter.user.id
            )
            self.eco["passive"] = True
            msg = "🛡️ Passive mode **enabled**. You cannot be robbed — but you can't rob others either."

        self._update()
        await inter.response.edit_message(
            embed=await self._build_embed(inter.guild.id, inter.user.id),
            view=self
        )
        await inter.followup.send(embed=ui.e(msg, ui.C.INFO), ephemeral=True)

    @discord.ui.button(label="🔄 Refresh", style=discord.ButtonStyle.secondary, row=0)
    async def refresh(self, inter: discord.Interaction, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your settings.", ephemeral=True)
        self.eco = await db.get_economy(inter.guild.id, inter.user.id)
        self._update()
        await inter.response.edit_message(
            embed=await self._build_embed(inter.guild.id, inter.user.id),
            view=self
        )

    async def _build_embed(self, guild_id: int, user_id: int) -> discord.Embed:
        eco     = self.eco
        passive = eco.get("passive", False)

        # Check passive_left cooldown
        passive_cd = await db.get_cooldown(guild_id, user_id, "passive_left")
        passive_cd_str = ""
        if passive_cd and not passive:
            unix = await db.cooldown_expiry_unix(guild_id, user_id, "passive_left")
            passive_cd_str = f"\n⏰ Rob cooldown expires <t:{unix}:R>"

        e = discord.Embed(title="⚙️ Settings", color=ui.C.INFO)
        e.add_field(
            name="🛡️ Passive Mode",
            value=(
                ("✅ **Active** — rob-immune, but can't rob others." if passive
                 else "❌ **Off** — can rob and be robbed.")
                + passive_cd_str
            ),
            inline=False
        )
        e.add_field(
            name="📬 DM Notifications",
            value="You'll receive DMs when you're robbed or receive payments.",
            inline=False
        )
        e.set_footer(text=config.FOOTER_TXT)
        return e


class SettingsCog(commands.Cog, name="Settings"):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="settings", aliases=["config"],
                             description="View and toggle your personal settings.")
    async def settings(self, ctx):
        if not await check_channel(ctx): return
        await ctx.defer()

        eco  = await db.get_economy(ctx.guild.id, ctx.author.id)
        view = SettingsView(ctx, eco)
        e    = await view._build_embed(ctx.guild.id, ctx.author.id)
        await ctx.send(embed=e, view=view)

    @commands.hybrid_command(name="passive",
                             description="Quick-toggle passive mode.")
    @discord.app_commands.describe(state="on or off")
    async def passive(self, ctx, state: str = "toggle"):
        if not await check_channel(ctx): return
        await ctx.defer()

        eco     = await db.get_economy(ctx.guild.id, ctx.author.id)
        current = eco.get("passive", False)

        if state.lower() == "on" or (state == "toggle" and not current):
            await db.pool.execute(
                "UPDATE economy SET passive=TRUE, updated_at=NOW() WHERE guild_id=$1 AND user_id=$2",
                ctx.guild.id, ctx.author.id
            )
            e = ui.e("🛡️ Passive mode **enabled**. You can't be robbed.", ui.C.WIN)
        else:
            cd = await db.get_cooldown(ctx.guild.id, ctx.author.id, "passive_left")
            if cd:
                unix = await db.cooldown_expiry_unix(ctx.guild.id, ctx.author.id, "passive_left")
                return await ctx.send(embed=ui.warn(
                    f"You recently left passive. Can disable again <t:{unix}:R>."
                ))
            await db.pool.execute(
                "UPDATE economy SET passive=FALSE, updated_at=NOW() WHERE guild_id=$1 AND user_id=$2",
                ctx.guild.id, ctx.author.id
            )
            await db.set_cooldown(ctx.guild.id, ctx.author.id, "passive_left", config.PASSIVE_TOGGLE_CD)
            e = ui.e("🛡️ Passive mode **disabled**. You can now rob others.", ui.C.WARN)

        await ctx.send(embed=e)

    @commands.hybrid_command(name="usecd",
                             description="Use a CD Remover to skip a cooldown.")
    async def usecd(self, ctx):
        if not await check_channel(ctx): return
        await ctx.defer()

        has = await db.has_item(ctx.guild.id, ctx.author.id, "cd_remover")
        if not has:
            return await ctx.send(embed=ui.warn(
                "You don't have a ⏩ **CD Remover**.\n"
                "Find them as rare drops from grind commands."
            ))

        CMDS = ["work", "daily", "crime", "rob", "search", "beg", "fish", "dig", "hunt", "weekly"]
        active = []
        for cmd in CMDS:
            rem = await db.get_cooldown(ctx.guild.id, ctx.author.id, cmd)
            if rem:
                active.append((cmd, rem))

        if not active:
            return await ctx.send(embed=ui.warn("No active cooldowns to skip."))

        opts = [
            discord.SelectOption(
                label=f"/{cmd}",
                description=f"{rem // 60}m {rem % 60}s remaining",
                value=cmd
            )
            for cmd, rem in active
        ]

        sel = discord.ui.Select(placeholder="Which cooldown to skip?", options=opts)

        async def sel_cb(inter: discord.Interaction):
            if inter.user.id != ctx.author.id:
                return await inter.response.send_message("Not yours.", ephemeral=True)
            chosen = sel.values[0]
            ok     = await db.remove_item(inter.guild.id, inter.user.id, "cd_remover", 1)
            if not ok:
                return await inter.response.send_message("Item not found.", ephemeral=True)
            await db.pool.execute(
                "DELETE FROM cooldowns WHERE guild_id=$1 AND user_id=$2 AND command=$3",
                inter.guild.id, inter.user.id, chosen
            )
            await inter.response.edit_message(
                embed=ui.e(
                    f"⏩ `/{chosen}` cooldown removed!\nItem consumed.",
                    ui.C.WIN, title="⏩ CD Remover Used"
                ),
                view=None
            )

        sel.callback = sel_cb
        v = discord.ui.View(timeout=30)
        v.add_item(sel)
        await ctx.send(
            embed=ui.e("Select which cooldown to skip:", ui.C.INFO, title="⏩ CD Remover"),
            view=v
        )

    @commands.hybrid_command(name="help", description="Full command list.")
    async def help_cmd(self, ctx):
        e = discord.Embed(title="📖 Command List", color=ui.C.INFO)
        e.description = (
            f"**Support:** {config.INVITE_URL}\n\n"
            "All commands work with `/` (slash) or prefix."
        )
        categories = {
            "💰 Economy": [
                "`/balance` — Wallet, bank, net worth",
                "`/deposit` `/withdraw` — Manage bank (2% tax to deposit)",
                "`/pay @user amount` — Send coins",
                "`/give @user item` — Give an item",
            ],
            "⚒️ Grind": [
                "`/work` — Work for coins (1h) — **Minigame!**",
                "`/daily` — Daily claim with streak bonus",
                "`/beg` — Small coins, 30s cooldown",
                "`/search` — Pick a location (1m)",
                "`/crime` — High risk/reward (30m) — **Minigame!**",
                "`/fish` `/dig` `/hunt` — Item grinding (needs tools)",
                "`/postmemes` — Passive income (needs laptop)",
                "`/weekly` — Big weekly payout",
            ],
            "🦹 Theft": [
                "`/rob @user` — Steal wallet coins (1h)",
                "`/bankrob @user` — Steal bank funds (6h, can be stopped)",
                "`/scout @user` — Spy on wallet size",
                "`/wishlist` — Top 5 robable wallets",
            ],
            "🎰 Gambling": [
                "`/blackjack <bet>` — Full blackjack with double/split",
                "`/slots <bet>` — 3-reel slots",
                "`/coinflip @user <bet>` — P2P coin flip",
                "`/highlow <bet>` — Press-your-luck multiplier",
                "`/lottery <tickets>` — Server jackpot (2×/day draws)",
            ],
            "🛒 Items": [
                "`/shop` — Browse rotating shop",
                "`/buy <item>` — Buy by item key",
                "`/sell <item>` — Sell at 40% value",
                "`/inv` `/use <item>` — Manage inventory",
            ],
            "🏷️ Market": [
                "`/market` — Browse all listings",
                "`/market list <item> <price>` — List an item",
                "`/market buy <code>` — Buy by 6-char code",
                "`/market search <query>` — Search items",
                "`/market cancel <code>` — Cancel your listing",
            ],
            "⚔️ Social": [
                "`/wager @user <bet> <ttt/c4/rps>` — Play for coins",
                "`/settings` — Toggle passive mode",
                "`/passive on/off` — Quick passive toggle",
                "`/usecd` — Use a CD Remover item",
            ],
            "📊 Progression": [
                "`/profile` — Full profile card",
                "`/badges` — Achievement collection",
                "`/leaderboard` — Server wealth rankings",
                "`/quests` — Daily + weekly quests",
                "`/prestige` — Reset for permanent multiplier",
            ],
        }
        for cat, cmds in categories.items():
            e.add_field(name=cat, value="\n".join(cmds), inline=False)
        e.set_footer(text=config.FOOTER_TXT)
        await ctx.send(embed=e)


async def setup(bot):
    await bot.add_cog(SettingsCog(bot))
