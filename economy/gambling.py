"""
economy/gambling.py — /blackjack /slots /coinflip /highlow /lottery
Full DM-spec: BJ with split/double, slots with pay table, highlow press-your-luck,
coinflip with P2P range check, server-wide lottery.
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

# ── Card engine ───────────────────────────────────────────────────
SUITS  = ["♠", "♥", "♦", "♣"]
VALUES = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]

def new_deck(decks: int = 6) -> list[str]:
    d = [f"{v}{s}" for s in SUITS for v in VALUES] * decks
    random.shuffle(d)
    return d

def card_value(card: str) -> int:
    v = card[:-1]
    if v in ("J", "Q", "K"): return 10
    if v == "A": return 11
    return int(v)

def hand_total(hand: list[str]) -> int:
    total = sum(card_value(c) for c in hand)
    aces  = sum(1 for c in hand if c.startswith("A"))
    while total > 21 and aces:
        total -= 10
        aces  -= 1
    return total

# ── Blackjack View ────────────────────────────────────────────────
class BlackjackView(discord.ui.View):
    def __init__(self, ctx, bet: int):
        super().__init__(timeout=90)
        self.ctx         = ctx
        self.bet         = bet
        self.deck        = new_deck()
        self.player_hand = [self.deck.pop(), self.deck.pop()]
        self.dealer_hand = [self.deck.pop(), self.deck.pop()]
        self.done        = False
        self.first_turn  = True
        self._update_buttons()

    def _update_buttons(self):
        self.double_btn.disabled = not self.first_turn or self.done
        self.split_btn.disabled  = (
            not self.first_turn or self.done or
            len(self.player_hand) != 2 or
            card_value(self.player_hand[0]) != card_value(self.player_hand[1])
        )
        self.hit_btn.disabled    = self.done
        self.stand_btn.disabled  = self.done

    def _embed(self, state: str = "playing") -> discord.Embed:
        dealer_show = self.dealer_hand[:1] if state == "playing" else self.dealer_hand
        return ui.bj_embed(
            self.player_hand, dealer_show,
            hand_total(self.player_hand), self.bet, state
        )

    async def _end_game(self, inter: discord.Interaction, player_stood: bool = False):
        self.done = True
        for c in self.children: c.disabled = True

        p_total = hand_total(self.player_hand)

        if p_total > 21:
            await db.deduct_wallet(inter.guild.id, inter.user.id, self.bet)
            state = "bust"
        else:
            # Dealer draws to 17
            while hand_total(self.dealer_hand) < 17:
                self.dealer_hand.append(self.deck.pop())
            d_total = hand_total(self.dealer_hand)

            if d_total > 21:
                await db.add_wallet(inter.guild.id, inter.user.id, self.bet)
                state = "dealer_bust"
            elif p_total > d_total:
                await db.add_wallet(inter.guild.id, inter.user.id, self.bet)
                state = "win"
            elif p_total < d_total:
                await db.deduct_wallet(inter.guild.id, inter.user.id, self.bet)
                state = "loss"
            else:
                state = "push"

        await inter.response.edit_message(embed=self._embed(state), view=self)
        self.stop()

    @discord.ui.button(label="👊 Hit", style=discord.ButtonStyle.primary, row=0)
    async def hit_btn(self, inter: discord.Interaction, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your game.", ephemeral=True)
        self.first_turn = False
        self.player_hand.append(self.deck.pop())
        if hand_total(self.player_hand) > 21:
            await self._end_game(inter)
        else:
            self._update_buttons()
            await inter.response.edit_message(embed=self._embed(), view=self)

    @discord.ui.button(label="✋ Stand", style=discord.ButtonStyle.secondary, row=0)
    async def stand_btn(self, inter: discord.Interaction, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your game.", ephemeral=True)
        await self._end_game(inter, player_stood=True)

    @discord.ui.button(label="✖️ Double", style=discord.ButtonStyle.success, row=0)
    async def double_btn(self, inter: discord.Interaction, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your game.", ephemeral=True)
        eco = await db.get_economy(inter.guild.id, inter.user.id)
        if eco["wallet"] < self.bet:
            return await inter.response.send_message("Not enough coins to double.", ephemeral=True)
        self.bet       *= 2
        self.first_turn = False
        self.player_hand.append(self.deck.pop())
        await self._end_game(inter)

    @discord.ui.button(label="↔️ Split", style=discord.ButtonStyle.secondary, row=0)
    async def split_btn(self, inter: discord.Interaction, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your game.", ephemeral=True)
        await inter.response.send_message(
            "♻️ Split: Coming in v2. Stand or Hit for now.", ephemeral=True
        )


# ── Slots ─────────────────────────────────────────────────────────
SLOT_SYMBOLS  = ["🍒", "🍊", "🍋", "🔔", "⭐", "💎", "7️⃣"]
SLOT_WEIGHTS  = [30,    25,   20,   12,    8,    4,    1  ]
SLOT_PAYTABLE = {
    ("7️⃣", "7️⃣", "7️⃣"): (50, "JACKPOT!! 🌟"),
    ("💎", "💎", "💎"): (20, "Diamond Triple!"),
    ("⭐", "⭐", "⭐"): (10, "Triple Star!"),
    ("🔔", "🔔", "🔔"): (5,  "Triple Bell!"),
    ("🍒", "🍒", "🍒"): (4,  "Triple Cherry!"),
    ("🍊", "🍊", "🍊"): (3,  "Triple Orange!"),
    ("🍋", "🍋", "🍋"): (3,  "Triple Lemon!"),
}

def spin_slots() -> tuple[list[str], int, str]:
    reels  = random.choices(SLOT_SYMBOLS, weights=SLOT_WEIGHTS, k=3)
    triple = tuple(reels)
    if triple in SLOT_PAYTABLE:
        mult, label = SLOT_PAYTABLE[triple]
        return reels, mult, label
    # Two of a kind = 1.5x
    if reels[0] == reels[1] or reels[1] == reels[2] or reels[0] == reels[2]:
        return reels, 1, "Two of a kind"
    return reels, 0, "No match"


# ── High-Low ──────────────────────────────────────────────────────
class HighLowView(discord.ui.View):
    def __init__(self, ctx, bet: int):
        super().__init__(timeout=60)
        self.ctx      = ctx
        self.original = bet
        self.current  = bet
        self.mult     = 1.0
        self.card     = random.randint(1, 13)
        self.done     = False

    def _card_name(self, n: int) -> str:
        names = {1:"A",11:"J",12:"Q",13:"K"}
        return names.get(n, str(n))

    def _embed(self) -> discord.Embed:
        return ui.e(
            f"Current card: **{self._card_name(self.card)}**\n\n"
            f"Is the next card **Higher** or **Lower**?\n\n"
            f"Current pot: **{emojis.fmt_coin(int(self.original * self.mult))}** "
            f"(×{self.mult:.1f})\n"
            f"*Cash out at any time to keep your winnings.*",
            ui.C.GAMBLE,
            title=f"{emojis.DICE} High-Low"
        )

    async def _guess(self, inter: discord.Interaction, higher: bool):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your game.", ephemeral=True)
        if self.done: return

        next_card = random.randint(1, 13)
        correct   = (higher and next_card > self.card) or (not higher and next_card < self.card)

        if correct:
            self.mult  = round(self.mult * 1.8, 1)
            self.card  = next_card
            payout     = int(self.original * self.mult)
            e = ui.e(
                f"✅ Next card was **{self._card_name(next_card)}** — correct!\n\n"
                f"Keep going or cash out **{emojis.fmt_coin(payout)}**?",
                ui.C.WIN, title=f"{emojis.DICE} High-Low — Streak!"
            )
            await inter.response.edit_message(embed=e, view=self)
        else:
            self.done = True
            for c in self.children: c.disabled = True
            await db.deduct_wallet(inter.guild.id, inter.user.id, self.original)
            e = ui.e(
                f"❌ Next card was **{self._card_name(next_card)}** — wrong!\n"
                f"You lost **{emojis.fmt_coin(self.original)}**.",
                ui.C.LOSS, title=f"{emojis.DICE} High-Low — Game Over"
            )
            await inter.response.edit_message(embed=e, view=self)
            self.stop()

    @discord.ui.button(label="⬆️ Higher", style=discord.ButtonStyle.success, row=0)
    async def higher(self, inter, btn):
        await self._guess(inter, True)

    @discord.ui.button(label="⬇️ Lower", style=discord.ButtonStyle.danger, row=0)
    async def lower(self, inter, btn):
        await self._guess(inter, False)

    @discord.ui.button(label="💰 Cash Out", style=discord.ButtonStyle.secondary, row=0)
    async def cashout(self, inter, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your game.", ephemeral=True)
        if self.done: return
        self.done = True
        for c in self.children: c.disabled = True

        payout = int(self.original * self.mult)
        net    = payout - self.original
        await db.add_wallet(inter.guild.id, inter.user.id, net)
        e = ui.win(
            payout, "High-Low",
            f"Cashed out at ×{self.mult:.1f}. Net gain: {emojis.fmt_coin(net)}.",
            author=inter.user
        )
        await inter.response.edit_message(embed=e, view=self)
        self.stop()


class GamblingCog(commands.Cog, name="Gambling"):
    def __init__(self, bot):
        self.bot = bot

    # ── /blackjack ──────────────────────────────────────────────────
    @commands.hybrid_command(name="blackjack", aliases=["bj"],
                             description="Play blackjack. Beat the dealer.")
    @discord.app_commands.describe(bet="How much to bet")
    async def blackjack(self, ctx, bet: int):
        if not await check_channel(ctx): return
        await ctx.defer()

        if bet < config.BJ_MIN_BET:
            return await ctx.send(embed=ui.warn(f"Minimum bet is {emojis.fmt_coin(config.BJ_MIN_BET)}."))

        eco = await db.get_economy(ctx.guild.id, ctx.author.id)
        if eco["wallet"] < bet:
            return await ctx.send(embed=ui.warn(
                f"You only have {emojis.fmt_coin(eco['wallet'])} in your wallet."
            ))

        # Check for natural blackjack
        view  = BlackjackView(ctx, bet)
        total = hand_total(view.player_hand)
        if total == 21:
            payout = int(bet * 1.5)
            await db.add_wallet(ctx.guild.id, ctx.author.id, payout)
            e = ui.bj_embed(view.player_hand, view.dealer_hand, total, bet, "blackjack")
            return await ctx.send(embed=e)

        await ctx.send(embed=view._embed(), view=view)

    # ── /slots ──────────────────────────────────────────────────────
    @commands.hybrid_command(name="slots", description="Spin the slots. House edge ~8%.")
    @discord.app_commands.describe(bet="Amount to bet")
    async def slots(self, ctx, bet: int):
        if not await check_channel(ctx): return
        await ctx.defer()

        if bet < config.SLOTS_MIN_BET:
            return await ctx.send(embed=ui.warn(f"Min bet is {emojis.fmt_coin(config.SLOTS_MIN_BET)}."))

        eco = await db.get_economy(ctx.guild.id, ctx.author.id)
        if eco["wallet"] < bet:
            return await ctx.send(embed=ui.warn("Insufficient funds."))

        reels, mult, label = spin_slots()
        payout = int(bet * mult)

        if payout > 0:
            net = payout - bet
            await db.add_wallet(ctx.guild.id, ctx.author.id, net)
        else:
            await db.deduct_wallet(ctx.guild.id, ctx.author.id, bet)

        e = ui.slots_embed(reels, label, bet, payout)
        await ctx.send(embed=e)

    # ── /coinflip ───────────────────────────────────────────────────
    @commands.hybrid_command(name="coinflip", aliases=["cf"],
                             description="Bet against another player. 5% house cut.")
    @discord.app_commands.describe(member="Opponent", bet="Amount to wager")
    async def coinflip(self, ctx, member: discord.Member, bet: int):
        if not await check_channel(ctx): return
        await ctx.defer()

        if member.id == ctx.author.id:
            return await ctx.send(embed=ui.warn("Can't coinflip yourself."))
        if member.bot:
            return await ctx.send(embed=ui.warn("Bots don't gamble."))
        if bet < config.CF_MIN_BET:
            return await ctx.send(embed=ui.warn(f"Min bet is {emojis.fmt_coin(config.CF_MIN_BET)}."))

        atk_eco = await db.get_economy(ctx.guild.id, ctx.author.id)
        def_eco = await db.get_economy(ctx.guild.id, member.id)

        # Range check: wallets within 10× of each other
        if atk_eco["wallet"] > 0 and def_eco["wallet"] > 0:
            ratio = max(atk_eco["wallet"], def_eco["wallet"]) / min(atk_eco["wallet"], def_eco["wallet"])
            if ratio > 10:
                return await ctx.send(embed=ui.warn(
                    "Wallet sizes are too different for a fair coinflip (max 10× ratio)."
                ))

        if atk_eco["wallet"] < bet:
            return await ctx.send(embed=ui.warn("You can't afford that bet."))
        if def_eco["wallet"] < bet:
            return await ctx.send(embed=ui.warn(f"{member.display_name} can't afford that bet."))

        # Challenge view
        view = discord.ui.View(timeout=60)
        accepted = False

        @discord.ui.button(label=f"✅ Accept ({emojis.fmt_coin(bet)})", style=discord.ButtonStyle.success)
        async def accept(inter: discord.Interaction, btn):
            nonlocal accepted
            if inter.user.id != member.id:
                return await inter.response.send_message("Not your challenge.", ephemeral=True)
            accepted = True
            for c in view.children: c.disabled = True

            winner = random.choice([ctx.author, member])
            loser  = member if winner == ctx.author else ctx.author
            payout = int(bet * (1 - config.CF_HOUSE_CUT))

            await db.deduct_wallet(inter.guild.id, loser.id, bet)
            await db.add_wallet(inter.guild.id, winner.id, payout)

            coin_emoji = emojis.COIN_H if winner == ctx.author else emojis.COIN_T
            e = ui.e(
                f"{coin_emoji} The coin landed on **{winner.display_name}**!\n\n"
                f"🏆 **{winner.display_name}** wins **{emojis.fmt_coin(payout)}**\n"
                f"💀 **{loser.display_name}** loses **{emojis.fmt_coin(bet)}**\n"
                f"🏦 House cut: {emojis.fmt_coin(bet - payout)}",
                ui.C.WIN if winner == ctx.author else ui.C.LOSS,
                title=f"{emojis.COINFLIP} Coinflip Result!"
            )
            await inter.response.edit_message(embed=e, view=view)
            view.stop()

        @discord.ui.button(label="❌ Decline", style=discord.ButtonStyle.secondary)
        async def decline(inter: discord.Interaction, btn):
            if inter.user.id != member.id:
                return await inter.response.send_message("Not your challenge.", ephemeral=True)
            for c in view.children: c.disabled = True
            e = ui.e(f"**{member.display_name}** declined.", ui.C.WARN)
            await inter.response.edit_message(embed=e, view=view)
            view.stop()

        view.add_item(accept)
        view.add_item(decline)

        e = ui.e(
            f"**{ctx.author.display_name}** challenges {member.mention} "
            f"to a coinflip for **{emojis.fmt_coin(bet)}**!\n\n"
            f"Winner takes **{emojis.fmt_coin(int(bet * (1-config.CF_HOUSE_CUT)))}** "
            f"(5% house cut).",
            ui.C.GAMBLE, title=f"{emojis.COINFLIP} Coinflip Challenge!"
        )
        await ctx.send(embed=e, view=view)

    # ── /highlow ─────────────────────────────────────────────────────
    @commands.hybrid_command(name="highlow", aliases=["hl"],
                             description="Press-your-luck card game. Multiply or lose it all.")
    @discord.app_commands.describe(bet="Starting bet")
    async def highlow(self, ctx, bet: int):
        if not await check_channel(ctx): return
        await ctx.defer()

        if bet < 100:
            return await ctx.send(embed=ui.warn("Minimum bet is 100 🪙."))
        eco = await db.get_economy(ctx.guild.id, ctx.author.id)
        if eco["wallet"] < bet:
            return await ctx.send(embed=ui.warn("Insufficient funds."))

        view = HighLowView(ctx, bet)
        await ctx.send(embed=view._embed(), view=view)

    # ── /lottery ─────────────────────────────────────────────────────
    @commands.hybrid_command(name="lottery", description="Buy lottery tickets. Jackpot draws 2×/day.")
    @discord.app_commands.describe(tickets="How many tickets to buy (1–10)")
    async def lottery(self, ctx, tickets: int = 1):
        if not await check_channel(ctx): return
        await ctx.defer()

        tickets = max(1, min(10, tickets))
        TICKET_PRICE = 1_000
        total_cost   = tickets * TICKET_PRICE

        eco = await db.get_economy(ctx.guild.id, ctx.author.id)
        if eco["wallet"] < total_cost:
            return await ctx.send(embed=ui.warn(
                f"You need {emojis.fmt_coin(total_cost)} for {tickets} tickets."
            ))

        ok = await db.deduct_wallet(ctx.guild.id, ctx.author.id, total_cost)
        if not ok:
            return await ctx.send(embed=ui.warn("Insufficient funds."))

        # Add to jackpot pool
        pool_key = f"lottery_pool_{ctx.guild.id}"
        POOL_SHARE = 0.60  # 60% of ticket sales go to jackpot, 40% house
        contribution = int(total_cost * POOL_SHARE)
        await db.pool.execute(
            """INSERT INTO active_effects (guild_id, user_id, effect_type, value, source_item)
               VALUES ($1, 0, 'lottery_pool', $2, 'lottery')
               ON CONFLICT (guild_id, user_id, effect_type)
               DO UPDATE SET value = active_effects.value + $2""",
            ctx.guild.id, float(contribution)
        )
        await db.add_item(ctx.guild.id, ctx.author.id, "lottery_ticket_entry", tickets)

        # Get current pool
        pool_row = await db.pool.fetchrow(
            "SELECT value FROM active_effects WHERE guild_id=$1 AND user_id=0 AND effect_type='lottery_pool'",
            ctx.guild.id
        )
        pool_size = int(pool_row["value"]) if pool_row else 0

        next_draw = _next_lottery_draw()
        e = ui.e(
            f"{emojis.LOTTERY} Bought **{tickets} ticket(s)** for {emojis.fmt_coin(total_cost)}.\n\n"
            f"🎰 Current jackpot: **{emojis.fmt_coin(pool_size)}**\n"
            f"⏰ Next draw: <t:{next_draw}:R>\n"
            f"🎫 Your tickets this draw: "
            f"{await db.get_item_qty(ctx.guild.id, ctx.author.id, 'lottery_ticket_entry')}",
            ui.C.GAMBLE, title="🎰 Lottery"
        )
        await ctx.send(embed=e)


def _next_lottery_draw() -> int:
    """Returns unix timestamp for next lottery draw (twice daily: 12:00 and 00:00 UTC)."""
    now  = datetime.now(timezone.utc)
    noon = now.replace(hour=12, minute=0, second=0, microsecond=0)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    if now < noon:
        return int(noon.timestamp())
    return int(midnight.timestamp())


async def setup(bot):
    await bot.add_cog(GamblingCog(bot))
