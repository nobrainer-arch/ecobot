"""
items/inventory.py — /inv /use
Paginated inventory with item actions inline.
/use dispatches effects through active_effects table.
"""
import discord
from discord.ext import commands
from datetime import datetime, timezone, timedelta
import random

import db
import core.ui as ui
import emojis
from core.checks import check_channel
from items.item_db import ITEMS, loot_box_result

PAGE_SIZE = 9


class InvView(discord.ui.View):
    def __init__(self, ctx, target: discord.Member, pages: list[list[dict]]):
        super().__init__(timeout=120)
        self.ctx    = ctx
        self.target = target
        self.pages  = pages
        self.page   = 0
        self._update_buttons()

    def _update_buttons(self):
        self.prev_btn.disabled = self.page == 0
        self.next_btn.disabled = self.page >= len(self.pages) - 1
        self.page_lbl.label    = f"{self.page+1}/{len(self.pages)}"

    async def _render(self) -> discord.Embed:
        chunk = self.pages[self.page] if self.pages else []
        return ui.inventory_embed(self.target, chunk, self.page, max(len(self.pages), 1))

    @discord.ui.button(label="◀", style=discord.ButtonStyle.secondary, row=0)
    async def prev_btn(self, inter, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your inventory.", ephemeral=True)
        self.page = max(0, self.page - 1)
        self._update_buttons()
        await inter.response.edit_message(embed=await self._render(), view=self)

    @discord.ui.button(label="1/1", style=discord.ButtonStyle.secondary, disabled=True, row=0)
    async def page_lbl(self, inter, btn): pass

    @discord.ui.button(label="▶", style=discord.ButtonStyle.secondary, row=0)
    async def next_btn(self, inter, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your inventory.", ephemeral=True)
        self.page = min(len(self.pages) - 1, self.page + 1)
        self._update_buttons()
        await inter.response.edit_message(embed=await self._render(), view=self)

    @discord.ui.button(label="🔄", style=discord.ButtonStyle.secondary, row=0)
    async def refresh_btn(self, inter, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your inventory.", ephemeral=True)
        raw    = await db.get_inventory(inter.guild.id, self.target.id)
        self.pages = [raw[i:i+PAGE_SIZE] for i in range(0, max(len(raw), 1), PAGE_SIZE)]
        self._update_buttons()
        await inter.response.edit_message(embed=await self._render(), view=self)


async def _use_item(guild_id: int, user_id: int, item_key: str) -> str:
    """
    Apply item effect. Returns a result message string.
    Handles: padlock, landmine, whiskey, alcohol, lifesaver, lucky_clover,
             cd_remover, mystery_box, mystery_box_gold, coin_bomb, fake_id,
             cell_phone, bolt_cutters (auto-equip confirmation).
    """
    info = ITEMS.get(item_key)
    if not info:
        return "❌ Unknown item."

    ok = await db.remove_item(guild_id, user_id, item_key, 1)
    if not ok:
        return "❌ You don't have that item."

    eff  = info.get("effect", {})
    etype = eff.get("type", "")
    now   = datetime.now(timezone.utc)

    # ── Padlock ─────────────────────────────────────────────────────
    if etype == "padlock":
        days    = eff.get("duration_days", 30)
        expires = now + timedelta(days=days)
        await db.set_effect(guild_id, user_id, "padlock", 1.0, expires, "padlock")
        return f"🔒 **Padlock** activated! You're protected from /rob for {days} days."

    # ── Landmine ────────────────────────────────────────────────────
    if etype == "passive_trap":
        await db.add_item(guild_id, user_id, "landmine", 1)  # keep in inventory as trap
        # Re-add since it's a passive trap (not consumed until triggered)
        return "💣 **Landmine** armed! The next person to rob you will trigger it."

    # ── Fake ID ─────────────────────────────────────────────────────
    if etype == "fake_id":
        days    = eff.get("duration_days", 30)
        expires = now + timedelta(days=days)
        await db.set_effect(guild_id, user_id, "fake_id", 1.0, expires, "fake_id")
        return f"🆔 **Fake ID** active! You're hidden from /wishlist and /scout for {days} days."

    # ── Lifesaver ───────────────────────────────────────────────────
    if etype == "death_prevention":
        await db.set_effect(guild_id, user_id, "lifesaver", 1.0, None, "lifesaver")
        return "💊 **Lifesaver** equipped! You'll survive the next death event."

    # ── Lucky Clover ────────────────────────────────────────────────
    if etype == "luck_boost":
        expires = now + timedelta(hours=1)
        await db.set_effect(guild_id, user_id, "luck_boost", eff.get("value", 1.15), expires, "lucky_clover")
        return f"🍀 **Lucky Clover** active! +15% luck for 1 hour."

    # ── CD Remover ──────────────────────────────────────────────────
    if etype == "skip_cooldown":
        # Returns a selector — handled by caller
        return "COOLDOWN_SELECTOR"

    # ── Mystery Box ─────────────────────────────────────────────────
    if etype == "loot_box":
        result_key = loot_box_result(eff.get("rarity_weights", [50,35,12,3,0]))
        result_info = ITEMS.get(result_key, {})
        await db.add_item(guild_id, user_id, result_key)
        return (
            f"📦 **Mystery Box** opened!\n"
            f"You got: {emojis.get_item(result_key)} **{result_info.get('name', result_key)}** "
            f"{emojis.get_rarity(result_info.get('rarity','common'))}"
        )

    # ── Coin Bomb ───────────────────────────────────────────────────
    if etype == "server_event":
        return "COIN_BOMB"  # handled by caller with guild context

    # ── Cell Phone / Bolt Cutters (confirmation messages) ───────────
    if etype == "active_interrupt":
        return "📱 **Cell Phone** ready! Use it during a /bankrob to call police."

    if etype == "bypass_padlock":
        return "🔧 **Bolt Cutters** ready! They'll automatically activate on your next /rob against a padlocked target."

    # ── Rob luck (whiskey/alcohol) ───────────────────────────────────
    if etype == "rob_luck":
        val     = eff.get("value", 1.25)
        expires = now + timedelta(hours=2)
        await db.set_effect(guild_id, user_id, "luck_boost", val, expires, item_key)
        bonus = int((val - 1) * 100)
        warning = "\n⚠️ **Warning:** 10% chance of death on use." if eff.get("death_chance") else ""
        return f"{'🥃' if item_key=='whiskey' else '🍺'} **+{bonus}%** rob luck for 2 hours.{warning}"

    return f"✅ Used **{info['name']}**."


class InvCog(commands.Cog, name="Inventory"):
    def __init__(self, bot):
        self.bot = bot

    # ── /inv ────────────────────────────────────────────────────────
    @commands.hybrid_command(name="inv", aliases=["inventory", "items"],
                             description="View your inventory.")
    @discord.app_commands.describe(member="View someone else's inventory")
    async def inv(self, ctx, member: discord.Member | None = None):
        if not await check_channel(ctx): return
        await ctx.defer()

        target = member or ctx.author
        raw    = await db.get_inventory(ctx.guild.id, target.id)
        pages  = [raw[i:i+PAGE_SIZE] for i in range(0, max(len(raw), 1), PAGE_SIZE)]

        e    = ui.inventory_embed(target, pages[0] if pages else [], 0, len(pages))
        view = InvView(ctx, target, pages)
        await ctx.send(embed=e, view=view)

    # ── /use ────────────────────────────────────────────────────────
    @commands.hybrid_command(name="use", description="Use an item from your inventory.")
    @discord.app_commands.describe(item_key="Item key (e.g. padlock, mystery_box)")
    async def use(self, ctx, item_key: str):
        if not await check_channel(ctx): return
        await ctx.defer()

        item_key = item_key.lower().strip()
        info     = ITEMS.get(item_key)
        if not info:
            return await ctx.send(embed=ui.warn(
                f"Unknown item `{item_key}`. Check `/inv` for your items."
            ))

        result = await _use_item(ctx.guild.id, ctx.author.id, item_key)

        # Special handlers
        if result == "COOLDOWN_SELECTOR":
            return await self._cd_remover_flow(ctx)

        if result == "COIN_BOMB":
            return await self._coin_bomb_flow(ctx)

        if result.startswith("❌"):
            await ctx.send(embed=ui.warn(result[2:].strip()))
        else:
            e = ui.e(result, ui.C.WIN, title=f"{emojis.get_item(item_key)} Item Used")
            await ctx.send(embed=e)

    async def _cd_remover_flow(self, ctx):
        """Show a selector to pick which cooldown to skip."""
        CMDS = ["work", "daily", "crime", "rob", "search", "beg", "fish", "dig", "hunt"]
        active = []
        for cmd in CMDS:
            rem = await db.get_cooldown(ctx.guild.id, ctx.author.id, cmd)
            if rem:
                active.append((cmd, rem))

        if not active:
            # Refund item
            await db.add_item(ctx.guild.id, ctx.author.id, "cd_remover")
            return await ctx.send(embed=ui.warn(
                "No active cooldowns to skip. Item refunded."
            ))

        opts = [
            discord.SelectOption(
                label=f"/{cmd}",
                description=f"{rem//60}m {rem%60}s remaining",
                value=cmd
            ) for cmd, rem in active
        ]
        sel = discord.ui.Select(placeholder="Which cooldown to skip?", options=opts)

        async def sel_cb(inter: discord.Interaction):
            if inter.user.id != ctx.author.id:
                return await inter.response.send_message("Not yours.", ephemeral=True)
            chosen = sel.values[0]
            await db.pool.execute(
                "DELETE FROM cooldowns WHERE guild_id=$1 AND user_id=$2 AND command=$3",
                inter.guild.id, inter.user.id, chosen
            )
            await inter.response.edit_message(
                embed=ui.e(f"⏩ Cooldown for `/{chosen}` removed!", ui.C.WIN,
                           title="⏩ CD Remover Used"),
                view=None
            )

        sel.callback = sel_cb
        v = discord.ui.View(timeout=30)
        v.add_item(sel)
        await ctx.send(embed=ui.e(
            "Choose which cooldown to skip:", ui.C.INFO, title="⏩ CD Remover"
        ), view=v)

    async def _coin_bomb_flow(self, ctx):
        """Drop coins on 5-10 random active members."""
        members = [m for m in ctx.guild.members if not m.bot and m.id != ctx.author.id]
        count   = min(len(members), random.randint(5, 10))
        lucky   = random.sample(members, count)
        share   = 50_000 // count

        for m in lucky:
            await db.add_wallet(ctx.guild.id, m.id, share)

        mentions = " ".join(m.mention for m in lucky[:5])
        more     = f" and {len(lucky)-5} others" if len(lucky) > 5 else ""
        e = ui.e(
            f"💣 **COIN BOMB** detonated by {ctx.author.mention}!\n\n"
            f"{mentions}{more} each received **{emojis.fmt_coin(share)}**!",
            ui.C.WIN, title="💣 Coin Bomb!"
        )
        await ctx.send(embed=e)


async def setup(bot):
    await bot.add_cog(InvCog(bot))
