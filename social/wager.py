"""
social/wager.py — /wager with TicTacToe, Connect4, and RPS.
Winner takes the pot. 5% house cut.
"""
import discord
from discord.ext import commands
import random

import db
import core.ui as ui
import emojis
from core.checks import check_channel

HOUSE_CUT = 0.05


# ── Rock Paper Scissors ──────────────────────────────────────────
class RPSView(discord.ui.View):
    CHOICES = {"🪨": "rock", "📄": "paper", "✂️": "scissors"}
    BEATS   = {"rock": "scissors", "scissors": "paper", "paper": "rock"}

    def __init__(self, ctx, challenger: discord.Member, opponent: discord.Member, bet: int):
        super().__init__(timeout=60)
        self.ctx        = ctx
        self.challenger = challenger
        self.opponent   = opponent
        self.bet        = bet
        self.picks      = {}

    def _make_cb(self, emoji: str, choice: str):
        async def cb(inter: discord.Interaction):
            if inter.user.id not in (self.challenger.id, self.opponent.id):
                return await inter.response.send_message("You're not in this game.", ephemeral=True)
            if inter.user.id in self.picks:
                return await inter.response.send_message("Already picked.", ephemeral=True)

            self.picks[inter.user.id] = choice
            await inter.response.send_message(f"You picked {emoji}.", ephemeral=True)

            if len(self.picks) == 2:
                await self._resolve(inter)
        return cb

    async def _resolve(self, inter: discord.Interaction):
        for c in self.children: c.disabled = True
        c_pick = self.picks[self.challenger.id]
        o_pick = self.picks[self.opponent.id]

        if c_pick == o_pick:
            winner = loser = None
        elif self.BEATS[c_pick] == o_pick:
            winner, loser = self.challenger, self.opponent
        else:
            winner, loser = self.opponent, self.challenger

        payout = int(self.bet * (1 - HOUSE_CUT))

        pick_emojis = {v: k for k, v in self.CHOICES.items()}
        result_line = (
            f"{self.challenger.mention}: {pick_emojis[c_pick]}\n"
            f"{self.opponent.mention}: {pick_emojis[o_pick]}\n\n"
        )

        if winner is None:
            result = result_line + "🤝 **Tie!** Bets returned."
            color  = ui.C.WARN
        else:
            await db.deduct_wallet(inter.guild.id, loser.id, self.bet)
            await db.add_wallet(inter.guild.id, winner.id, payout)
            result = (
                result_line +
                f"🏆 **{winner.display_name}** wins **{emojis.fmt_coin(payout)}**!\n"
                f"💀 **{loser.display_name}** loses **{emojis.fmt_coin(self.bet)}**."
            )
            color  = ui.C.WIN

        e = ui.e(result, color, title="✂️ RPS — Result!")
        await inter.followup.edit_message(
            (await inter.original_response()).id,
            embed=e, view=self
        )
        self.stop()

    async def build(self):
        for emoji, choice in self.CHOICES.items():
            btn = discord.ui.Button(label=emoji, style=discord.ButtonStyle.secondary)
            btn.callback = self._make_cb(emoji, choice)
            self.add_item(btn)
        return self


# ── Tic Tac Toe ───────────────────────────────────────────────────
class TTTView(discord.ui.View):
    def __init__(self, ctx, x_player: discord.Member, o_player: discord.Member, bet: int):
        super().__init__(timeout=300)
        self.ctx      = ctx
        self.players  = {x_player.id: "❌", o_player.id: "⭕"}
        self.x_player = x_player
        self.o_player = o_player
        self.bet      = bet
        self.turn     = x_player.id
        self.board    = [None] * 9
        self.done     = False
        self._build_buttons()

    def _build_buttons(self):
        self.clear_items()
        for i in range(9):
            val   = self.board[i]
            label = val if val else "​"  # zero-width space for empty
            style = (discord.ButtonStyle.danger   if val == "❌" else
                     discord.ButtonStyle.success  if val == "⭕" else
                     discord.ButtonStyle.secondary)
            btn   = discord.ui.Button(label=label, style=style,
                                      disabled=(val is not None or self.done),
                                      row=i // 3)
            btn.callback = self._make_cb(i)
            self.add_item(btn)

    def _check_winner(self) -> str | None:
        wins = [(0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)]
        for a,b,c in wins:
            if self.board[a] and self.board[a] == self.board[b] == self.board[c]:
                return self.board[a]
        if all(self.board):
            return "tie"
        return None

    def _make_cb(self, idx: int):
        async def cb(inter: discord.Interaction):
            if inter.user.id != self.turn:
                return await inter.response.send_message("Not your turn.", ephemeral=True)
            if self.done or self.board[idx]:
                return

            self.board[idx] = self.players[inter.user.id]
            result          = self._check_winner()

            if result:
                self.done = True
                payout    = int(self.bet * (1 - HOUSE_CUT))

                if result == "tie":
                    desc  = "🤝 **Tie!** Bets returned."
                    color = ui.C.WARN
                else:
                    winner = self.x_player if result == "❌" else self.o_player
                    loser  = self.o_player if result == "❌" else self.x_player
                    await db.deduct_wallet(inter.guild.id, loser.id, self.bet)
                    await db.add_wallet(inter.guild.id, winner.id, payout)
                    desc  = (f"🏆 **{winner.display_name}** wins with {result}!\n"
                             f"+{emojis.fmt_coin(payout)}")
                    color = ui.C.WIN

                self._build_buttons()
                await inter.response.edit_message(
                    embed=ui.e(desc, color, title="❌⭕ Tic Tac Toe"), view=self
                )
                self.stop()
            else:
                self.turn = self.o_player.id if inter.user.id == self.x_player.id else self.x_player.id
                nxt       = self.x_player if self.turn == self.x_player.id else self.o_player
                self._build_buttons()
                await inter.response.edit_message(
                    embed=ui.e(
                        f"**{nxt.display_name}'s turn** ({self.players[self.turn]})\n"
                        f"Pot: {emojis.fmt_coin(self.bet)}",
                        ui.C.GAMBLE, title="❌⭕ Tic Tac Toe"
                    ),
                    view=self
                )
        return cb


# ── Connect 4 ─────────────────────────────────────────────────────
class C4View(discord.ui.View):
    ROWS = 6; COLS = 7

    def __init__(self, ctx, p1: discord.Member, p2: discord.Member, bet: int):
        super().__init__(timeout=300)
        self.ctx    = ctx
        self.p1     = p1
        self.p2     = p2
        self.bet    = bet
        self.board  = [[None]*self.COLS for _ in range(self.ROWS)]
        self.turn   = p1.id
        self.tokens = {p1.id: "🔴", p2.id: "🔵"}
        self.done   = False
        self._build()

    def _build(self):
        self.clear_items()
        for col in range(self.COLS):
            btn = discord.ui.Button(label=str(col+1), style=discord.ButtonStyle.primary,
                                    disabled=self.done, row=0)
            btn.callback = self._make_cb(col)
            self.add_item(btn)

    def _board_str(self) -> str:
        rows = []
        for r in self.board:
            rows.append("".join(cell or "⬛" for cell in r))
        return "\n".join(rows)

    def _drop(self, col: int, token: str) -> int | None:
        for row in range(self.ROWS - 1, -1, -1):
            if not self.board[row][col]:
                self.board[row][col] = token
                return row
        return None

    def _check_winner(self, row: int, col: int, token: str) -> bool:
        def count(dr, dc):
            r, c, cnt = row+dr, col+dc, 0
            while 0 <= r < self.ROWS and 0 <= c < self.COLS and self.board[r][c] == token:
                r += dr; c += dc; cnt += 1
            return cnt

        for dr, dc in [(0,1),(1,0),(1,1),(1,-1)]:
            if count(dr,dc) + count(-dr,-dc) + 1 >= 4:
                return True
        return False

    def _make_cb(self, col: int):
        async def cb(inter: discord.Interaction):
            if inter.user.id != self.turn:
                return await inter.response.send_message("Not your turn.", ephemeral=True)
            if self.done: return

            token = self.tokens[inter.user.id]
            row   = self._drop(col, token)
            if row is None:
                return await inter.response.send_message("Column full.", ephemeral=True)

            payout = int(self.bet * (1 - HOUSE_CUT))
            if self._check_winner(row, col, token):
                self.done = True
                winner    = self.p1 if inter.user.id == self.p1.id else self.p2
                loser     = self.p2 if winner == self.p1 else self.p1
                await db.deduct_wallet(inter.guild.id, loser.id, self.bet)
                await db.add_wallet(inter.guild.id, winner.id, payout)
                self._build()
                await inter.response.edit_message(
                    embed=ui.e(
                        self._board_str() + f"\n\n🏆 **{winner.display_name}** wins!\n"
                        f"+{emojis.fmt_coin(payout)}",
                        ui.C.WIN, title="🔴🔵 Connect 4"
                    ), view=self
                )
                self.stop()
            elif all(self.board[0][c] for c in range(self.COLS)):
                self.done = True
                self._build()
                await inter.response.edit_message(
                    embed=ui.e(self._board_str() + "\n\n🤝 **Board full — Tie!**",
                               ui.C.WARN, title="🔴🔵 Connect 4"),
                    view=self
                )
                self.stop()
            else:
                self.turn = self.p2.id if inter.user.id == self.p1.id else self.p1.id
                nxt       = self.p1 if self.turn == self.p1.id else self.p2
                self._build()
                await inter.response.edit_message(
                    embed=ui.e(
                        self._board_str() +
                        f"\n\n**{nxt.display_name}'s turn** ({self.tokens[self.turn]})\n"
                        f"Pot: {emojis.fmt_coin(self.bet)}",
                        ui.C.GAMBLE, title="🔴🔵 Connect 4"
                    ), view=self
                )
        return cb


# ── Wager Cog ─────────────────────────────────────────────────────
class WagerCog(commands.Cog, name="Wager"):
    def __init__(self, bot): self.bot = bot

    @commands.hybrid_command(name="wager",
                             description="Challenge someone to a game for coins.")
    @discord.app_commands.describe(
        member="Your opponent",
        bet="Coins on the line",
        game="ttt, c4, or rps"
    )
    async def wager(self, ctx, member: discord.Member, bet: int, game: str = "rps"):
        if not await check_channel(ctx): return
        await ctx.defer()

        game = game.lower().strip()
        if game not in ("ttt", "c4", "rps", "tictactoe", "connect4"):
            return await ctx.send(embed=ui.warn("Valid games: `ttt`, `c4`, `rps`."))

        if member.id == ctx.author.id:
            return await ctx.send(embed=ui.warn("Can't wager against yourself."))
        if member.bot:
            return await ctx.send(embed=ui.warn("Bots don't play games."))
        if bet < 100:
            return await ctx.send(embed=ui.warn("Min bet is 100 🪙."))

        atk_eco = await db.get_economy(ctx.guild.id, ctx.author.id)
        def_eco = await db.get_economy(ctx.guild.id, member.id)

        if atk_eco["wallet"] < bet:
            return await ctx.send(embed=ui.warn("Insufficient funds."))
        if def_eco["wallet"] < bet:
            return await ctx.send(embed=ui.warn(f"{member.display_name} can't afford that bet."))

        # Challenge accept flow
        accept_view = discord.ui.View(timeout=60)
        accepted    = None

        @discord.ui.button(label="✅ Accept", style=discord.ButtonStyle.success)
        async def accept_btn(inter: discord.Interaction, btn):
            nonlocal accepted
            if inter.user.id != member.id:
                return await inter.response.send_message("Not your challenge.", ephemeral=True)
            accepted = True
            for c in accept_view.children: c.disabled = True
            await inter.response.edit_message(view=accept_view)
            accept_view.stop()

        @discord.ui.button(label="❌ Decline", style=discord.ButtonStyle.secondary)
        async def decline_btn(inter: discord.Interaction, btn):
            nonlocal accepted
            if inter.user.id != member.id:
                return await inter.response.send_message("Not yours.", ephemeral=True)
            accepted = False
            for c in accept_view.children: c.disabled = True
            e = ui.e(f"{member.display_name} declined.", ui.C.WARN)
            await inter.response.edit_message(embed=e, view=accept_view)
            accept_view.stop()

        accept_view.add_item(accept_btn)
        accept_view.add_item(decline_btn)

        game_names = {"ttt":"Tic Tac Toe", "tictactoe":"Tic Tac Toe",
                      "c4":"Connect 4", "connect4":"Connect 4", "rps":"Rock Paper Scissors"}
        e = ui.e(
            f"{ctx.author.mention} challenges {member.mention} to "
            f"**{game_names[game]}** for **{emojis.fmt_coin(bet)}**!\n\n"
            f"Winner takes **{emojis.fmt_coin(int(bet*(1-HOUSE_CUT)))}** (5% house cut).",
            ui.C.GAMBLE, title="⚔️ Challenge!"
        )
        msg = await ctx.send(embed=e, view=accept_view)
        await accept_view.wait()

        if not accepted:
            return

        # Start the game
        if game in ("rps",):
            view = await RPSView(ctx, ctx.author, member, bet).build()
            e = ui.e(
                f"**{ctx.author.display_name}** vs **{member.display_name}**\n"
                f"Both pick secretly — nobody sees the other's choice!",
                ui.C.GAMBLE, title="✂️ Rock Paper Scissors"
            )
            await msg.edit(embed=e, view=view)

        elif game in ("ttt", "tictactoe"):
            view = TTTView(ctx, ctx.author, member, bet)
            e = ui.e(
                f"**{ctx.author.display_name}** (❌) vs **{member.display_name}** (⭕)\n"
                f"❌ goes first. Pot: {emojis.fmt_coin(bet)}",
                ui.C.GAMBLE, title="❌⭕ Tic Tac Toe"
            )
            await msg.edit(embed=e, view=view)

        elif game in ("c4", "connect4"):
            view = C4View(ctx, ctx.author, member, bet)
            board_str = view._board_str()
            e = ui.e(
                board_str + f"\n\n**{ctx.author.display_name}'s turn** (🔴)\nPot: {emojis.fmt_coin(bet)}",
                ui.C.GAMBLE, title="🔴🔵 Connect 4"
            )
            await msg.edit(embed=e, view=view)


async def setup(bot):
    await bot.add_cog(WagerCog(bot))
