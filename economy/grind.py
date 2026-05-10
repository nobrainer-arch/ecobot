"""
economy/grind.py — All grind commands with full Dank Memer-style minigames.

Work minigames (rotate randomly):
  • Location Picker — choose a worksite for variable payout
  • Quick Task     — pick the right tool for the job (bonus coins on correct)
  • Pure flavour   — immediate payout, no interaction needed (40% of the time)

Crime minigames (rotate randomly):
  • Safe Combo     — pick the right 3-digit combo (1/3 chance)
  • Escape Route   — choose left/right/straight (1/3 chance)
  • Disguise Pick  — pick which disguise won't blow your cover (1/3 chance)
"""

import discord
from discord.ext import commands
import random
from datetime import datetime, timezone, timedelta

import db
import config
import core.ui as ui
import emojis
from core.checks import check_channel, check_cooldown
from items.item_db import ITEMS

# ── Work copy ──────────────────────────────────────────────────────
WORK_FLAVOUR = [
    "Debugged someone else's spaghetti code for 8 hours. The bug was a missing semicolon.",
    "Delivered 47 DoorDash orders. One person tipped you in Monopoly money.",
    "Attended 9 back-to-back meetings. All of them could have been a single email.",
    "Wrote 2,000 lines of code. Deleted 2,001 the next morning.",
    "Managed a Twitter account for a local plumber. The memes went completely unacknowledged.",
    "Sold overpriced coffee to people who desperately needed it. They still tipped well.",
    "Fixed grandma's WiFi four separate times this week. Same problem. Same fix. Every time.",
    "Freelanced a logo for a client who wanted 'something simple but also complex.'",
    "Drove 11 hours for a rideshare company that calls it 'being your own boss.'",
    "Spent 3 hours on customer service hold. Issue resolved in 4 minutes.",
    "Transcribed a 2-hour podcast by hand. The host said 'um' 847 times.",
    "Picked up a shift at a restaurant. Survived. Barely.",
    "Tutored a kid in algebra who was definitely smarter than you.",
    "Edited someone's essay into something readable. They got an A and didn't credit you.",
    "Tested a mobile game for bugs. Found 12. They fixed one.",
    "Packaged 300 orders in a warehouse. Your back still hasn't forgiven you.",
    "Answered tech support tickets all day. The answer was always 'have you tried turning it off?'",
    "Walked three dogs simultaneously. Two of them made new enemies.",
    "Did data entry for 6 hours. Questioned every life choice that led here.",
    "Ran social media for a struggling restaurant. Posted three reels. One went viral. Weird day.",
    "Assembled IKEA furniture for a family who lost the instructions. Nobody will discuss this.",
    "Recorded a voiceover for a corporate training video. The script was 14 pages.",
    "Worked a retail shift during a sale. You have seen things.",
    "Cleaned an Airbnb between guests. The previous guest was a mystery.",
    "Moderated a forum for 8 hours. Banned 3 bots and one person who deserved it.",
    "Painted a fence in July. You are now mostly paint.",
    "Performed at a children's birthday party. The birthday kid cried twice. Different reasons.",
    "Wrote product descriptions for items you've never seen in person.",
    "Fixed a printer at an office. It needed paper. Nobody checked.",
    "Reviewed academic papers as a peer reviewer. You have one brain cell left.",
    "Catered a corporate lunch. The pasta was wrong. You were not responsible for the pasta.",
    "Drove a catering van across town. Parallel parked on the first try. Nobody witnessed this.",
    "Operated a coffee machine at a farmers market. Made 200 lattes before 10am.",
    "Helped someone move apartments. Their couch did not fit through the door. It fit through the window.",
    "Did inventory at a bookstore. Found 3 books you want. Can't afford them.",
    "Taught a Zoom class to 30 people. Two had their cameras on.",
    "Took professional photos at an event. Two people asked if you were from the news.",
    "Tested an app's checkout flow. Found 4 bugs. Submitted the report. Heard nothing.",
    "Worked a booth at a trade show for 8 hours. Gave away 400 pens. Kept one.",
    "Translated a document with Google Translate and light prayer.",
]

# ── Crime copy ──────────────────────────────────────────────────────
CRIME_SUCCESS = [
    "Picked a pocket on the subway. The wallet had a loyalty card for a dog groomer.",
    "Sold counterfeit concert tickets. The buyer never checked the date.",
    "Hacked into a vending machine. Took four granola bars and your dignity.",
    "Convinced a parking lot attendant to let you in for free. Smiled confidently.",
    "Found an unlocked car and took the loose change. Classic.",
    "Posed as an IT technician and walked out with a monitor. Badge made on Canva.",
    "Filed a fake expense report. Finance didn't notice. Or did.",
    "Shoplifted a luxury scented candle. It was not worth it but here you are.",
    "Skipped a toll booth. Nobody was watching. Probably.",
    "Forged a parking pass. Parked for three weeks for free.",
]

CRIME_FAIL = [
    "Got caught trying to pickpocket a plain-clothes officer. Classic rookie mistake.",
    "The counterfeit bill was printed on glossy photo paper. The cashier noticed immediately.",
    "Your getaway was a rental scooter. It ran out of battery two blocks away.",
    "Tried to hack a vending machine. It beeped louder than expected. Everyone turned around.",
    "Forgot to wear gloves. Left fingerprints on the door handle. Textbook.",
    "The 'unlocked' car had a Ring camera inside. It uploaded instantly.",
    "Your fake ID said your birthdate was 2085. Nobody was fooled.",
    "Got caught on a camera you didn't notice. It was not subtle.",
    "The off-duty cop happened to be shopping in the same aisle. Unlucky.",
    "A grandma chased you for half a block. You tripped. She did not.",
]

# ── Location Picker minigame ────────────────────────────────────────
WORK_LOCATIONS = [
    ("🏗️ Construction Site",  (300, 700),  "dusty, hard, honest money"),
    ("💻 Tech Startup",        (400, 900),  "free snacks, unclear job title"),
    ("🍕 Pizza Place",         (200, 500),  "tips vary wildly"),
    ("🏦 Bank",                (350, 800),  "fluorescent lights, free pens"),
    ("🏥 Hospital",            (450, 950),  "stressful but respected"),
    ("🎪 Street Fair Booth",   (150, 600),  "sunburnt but entertained"),
]

WORK_TASKS = [
    ("🔧 Fix a server", "🔧 Wrench",  ["🔧 Wrench", "🪣 Bucket", "📎 Paperclip"], 0),
    ("📦 Sort packages", "📋 Clipboard", ["📋 Clipboard", "🔨 Hammer", "🕯️ Candle"], 0),
    ("🧹 Clean the office", "🧹 Mop", ["🧹 Mop", "🖥️ Monitor", "🎸 Guitar"], 0),
    ("💻 Write a report", "⌨️ Keyboard", ["⌨️ Keyboard", "🍕 Pizza", "🔑 Key"], 0),
    ("🔌 Set up equipment", "🔌 Cable", ["🔌 Cable", "🧤 Gloves", "📚 Book"], 0),
]

CRIME_SAFES = ["741", "852", "963", "147", "258", "369", "123", "456", "789"]
CRIME_ROUTES = ["🌲 Forest path", "🏙️ Back alley", "🌉 Rooftop shortcut"]
CRIME_DISGUISES = [
    ("👷 Construction worker", True),
    ("🧑‍⚕️ Doctor",            True),
    ("🎅 Santa Claus",         False),  # too suspicious
    ("🕵️ Detective",          False),  # too suspicious
    ("🧑‍🍳 Chef",               True),
    ("🤡 Clown",               False),  # too suspicious
]


class WorkLocationView(discord.ui.View):
    """Pick a location — each has a different payout range."""
    def __init__(self, ctx, base_pay: int, mult: float, cd: int):
        super().__init__(timeout=30)
        self.ctx      = ctx
        self.base_pay = base_pay
        self.mult     = mult
        self.cd       = cd
        self.done     = False

        locs = random.sample(WORK_LOCATIONS, 3)
        for name, rng, tip in locs:
            btn = discord.ui.Button(label=name, style=discord.ButtonStyle.primary)
            btn._rng  = rng
            btn._tip  = tip
            btn.callback = self._make_cb(name, rng, tip)
            self.add_item(btn)

    def _make_cb(self, name, rng, tip):
        async def cb(inter: discord.Interaction):
            if inter.user.id != self.ctx.author.id:
                return await inter.response.send_message("Not your game.", ephemeral=True)
            if self.done: return
            self.done = True
            for c in self.children: c.disabled = True

            payout = int(random.randint(*rng) * self.mult)
            await db.add_wallet(inter.guild.id, inter.user.id, payout)
            await db.set_cooldown(inter.guild.id, inter.user.id, "work", self.cd)
            await db.log_txn(inter.guild.id, inter.user.id, payout, "work", name)

            flavour = random.choice(WORK_FLAVOUR)
            e = ui.win(payout, "Work", f"📍 **{name}** — *{tip}*\n\n*{flavour}*",
                       author=inter.user)
            await inter.response.edit_message(embed=e, view=self)
        return cb

    async def on_timeout(self):
        # Auto-pay base if they didn't choose
        if not self.done:
            self.done = True
            payout = int(self.base_pay * self.mult)
            await db.add_wallet(self.ctx.guild.id, self.ctx.author.id, payout)
            await db.set_cooldown(self.ctx.guild.id, self.ctx.author.id, "work", self.cd)
            e = ui.win(payout, "Work", "*You took too long to decide and got assigned the worst shift.*",
                       author=self.ctx.author)
            try:
                await self.ctx.edit_original_response(embed=e, view=self)
            except Exception:
                pass


class WorkTaskView(discord.ui.View):
    """Pick the right tool — correct gets a bonus."""
    def __init__(self, ctx, base_pay: int, mult: float, cd: int):
        super().__init__(timeout=25)
        self.ctx      = ctx
        self.base_pay = base_pay
        self.mult     = mult
        self.cd       = cd
        self.done     = False

        task_name, correct_tool, choices, _ = random.choice(WORK_TASKS)
        self.task_name    = task_name
        self.correct_tool = correct_tool
        random.shuffle(choices)

        for tool in choices:
            btn = discord.ui.Button(label=tool, style=discord.ButtonStyle.secondary)
            btn.callback = self._make_cb(tool, correct_tool)
            self.add_item(btn)

    def _make_cb(self, tool, correct):
        async def cb(inter: discord.Interaction):
            if inter.user.id != self.ctx.author.id:
                return await inter.response.send_message("Not your game.", ephemeral=True)
            if self.done: return
            self.done = True
            for c in self.children:
                c.disabled = True
                if hasattr(c, 'label'):
                    if c.label == correct:
                        c.style = discord.ButtonStyle.success

            is_correct = (tool == correct)
            bonus      = int(self.base_pay * 0.5) if is_correct else 0
            payout     = int((self.base_pay + bonus) * self.mult)

            await db.add_wallet(inter.guild.id, inter.user.id, payout)
            await db.set_cooldown(inter.guild.id, inter.user.id, "work", self.cd)

            note = (f"✅ Correct tool! **+{emojis.fmt_coin(bonus)}** bonus."
                    if is_correct else f"❌ Wrong tool. No bonus.")
            e = ui.win(payout, f"Work — {self.task_name}", note, author=inter.user)
            await inter.response.edit_message(embed=e, view=self)
        return cb

    async def on_timeout(self):
        if not self.done:
            self.done = True
            payout = int(self.base_pay * self.mult)
            await db.add_wallet(self.ctx.guild.id, self.ctx.author.id, payout)
            await db.set_cooldown(self.ctx.guild.id, self.ctx.author.id, "work", self.cd)


class CrimeSafeView(discord.ui.View):
    """Crack the safe — pick the right combination."""
    def __init__(self, ctx, payout: int, fine: int, cd_win: int, cd_fail: int):
        super().__init__(timeout=25)
        self.ctx     = ctx
        self.payout  = payout
        self.fine    = fine
        self.cd_win  = cd_win
        self.cd_fail = cd_fail
        self.done    = False

        combos  = random.sample(CRIME_SAFES, 3)
        self.answer = combos[0]
        random.shuffle(combos)
        for c in combos:
            btn = discord.ui.Button(label=c, style=discord.ButtonStyle.secondary)
            btn.callback = self._make_cb(c)
            self.add_item(btn)

    def _make_cb(self, combo):
        async def cb(inter: discord.Interaction):
            if inter.user.id != self.ctx.author.id:
                return await inter.response.send_message("Not your game.", ephemeral=True)
            if self.done: return
            self.done = True
            for c in self.children: c.disabled = True

            if combo == self.answer:
                await db.add_wallet(inter.guild.id, inter.user.id, self.payout)
                await db.set_cooldown(inter.guild.id, inter.user.id, "crime", self.cd_win)
                note = random.choice(CRIME_SUCCESS)
                e = ui.win(self.payout, "Crime", f"🔓 Correct combo! `{combo}`\n\n*{note}*",
                           author=inter.user)
                e.color = ui.C.ROB
            else:
                ok = await db.deduct_wallet(inter.guild.id, inter.user.id, self.fine)
                await db.set_cooldown(inter.guild.id, inter.user.id, "crime", self.cd_fail)
                note = random.choice(CRIME_FAIL)
                e = ui.loss(self.fine if ok else 0, "Crime",
                            f"❌ Wrong combo. The alarm went off.\n\n*{note}*",
                            author=inter.user)
            await inter.response.edit_message(embed=e, view=self)
        return cb

    async def on_timeout(self):
        if not self.done:
            self.done = True
            ok = await db.deduct_wallet(self.ctx.guild.id, self.ctx.author.id, self.fine // 2)
            await db.set_cooldown(self.ctx.guild.id, self.ctx.author.id, "crime", self.cd_fail)


class CrimeEscapeView(discord.ui.View):
    """Choose the escape route."""
    def __init__(self, ctx, payout: int, fine: int, cd_win: int, cd_fail: int):
        super().__init__(timeout=25)
        self.ctx     = ctx
        self.payout  = payout
        self.fine    = fine
        self.cd_win  = cd_win
        self.cd_fail = cd_fail
        self.done    = False

        self.safe_route = random.choice(CRIME_ROUTES)
        for route in CRIME_ROUTES:
            btn = discord.ui.Button(label=route, style=discord.ButtonStyle.secondary)
            btn.callback = self._make_cb(route)
            self.add_item(btn)

    def _make_cb(self, route):
        async def cb(inter: discord.Interaction):
            if inter.user.id != self.ctx.author.id:
                return await inter.response.send_message("Not your game.", ephemeral=True)
            if self.done: return
            self.done = True
            for c in self.children:
                c.disabled = True
                if hasattr(c, 'label') and c.label == self.safe_route:
                    c.style = discord.ButtonStyle.success

            if route == self.safe_route:
                await db.add_wallet(inter.guild.id, inter.user.id, self.payout)
                await db.set_cooldown(inter.guild.id, inter.user.id, "crime", self.cd_win)
                note = random.choice(CRIME_SUCCESS)
                e = ui.win(self.payout, "Crime",
                           f"🏃 Right route! You slipped away clean.\n\n*{note}*",
                           author=inter.user)
                e.color = ui.C.ROB
            else:
                ok = await db.deduct_wallet(inter.guild.id, inter.user.id, self.fine)
                await db.set_cooldown(inter.guild.id, inter.user.id, "crime", self.cd_fail)
                note = random.choice(CRIME_FAIL)
                e = ui.loss(self.fine if ok else 0, "Crime",
                            f"🚨 Dead end. You got cornered.\n\n*{note}*",
                            author=inter.user)
            await inter.response.edit_message(embed=e, view=self)
        return cb

    async def on_timeout(self):
        if not self.done:
            self.done = True
            await db.deduct_wallet(self.ctx.guild.id, self.ctx.author.id, self.fine // 2)
            await db.set_cooldown(self.ctx.guild.id, self.ctx.author.id, "crime", self.cd_fail)


class CrimeDisguiseView(discord.ui.View):
    """Pick the disguise that won't blow your cover."""
    def __init__(self, ctx, payout: int, fine: int, cd_win: int, cd_fail: int):
        super().__init__(timeout=25)
        self.ctx     = ctx
        self.payout  = payout
        self.fine    = fine
        self.cd_win  = cd_win
        self.cd_fail = cd_fail
        self.done    = False

        choices = random.sample(CRIME_DISGUISES, 3)
        self.correct = [d[0] for d in choices if d[1]]
        for name, safe in choices:
            btn = discord.ui.Button(label=name, style=discord.ButtonStyle.secondary)
            btn.callback = self._make_cb(name, safe)
            self.add_item(btn)

    def _make_cb(self, name, safe):
        async def cb(inter: discord.Interaction):
            if inter.user.id != self.ctx.author.id:
                return await inter.response.send_message("Not your game.", ephemeral=True)
            if self.done: return
            self.done = True
            for c in self.children:
                c.disabled = True
                if hasattr(c, 'label') and c.label in self.correct:
                    c.style = discord.ButtonStyle.success

            if safe:
                await db.add_wallet(inter.guild.id, inter.user.id, self.payout)
                await db.set_cooldown(inter.guild.id, inter.user.id, "crime", self.cd_win)
                note = random.choice(CRIME_SUCCESS)
                e = ui.win(self.payout, "Crime",
                           f"🎭 Perfect disguise. Nobody suspected a thing.\n\n*{note}*",
                           author=inter.user)
                e.color = ui.C.ROB
            else:
                ok = await db.deduct_wallet(inter.guild.id, inter.user.id, self.fine)
                await db.set_cooldown(inter.guild.id, inter.user.id, "crime", self.cd_fail)
                note = random.choice(CRIME_FAIL)
                e = ui.loss(self.fine if ok else 0, "Crime",
                            f"🚨 That disguise raised every eyebrow in the building.\n\n*{note}*",
                            author=inter.user)
            await inter.response.edit_message(embed=e, view=self)
        return cb

    async def on_timeout(self):
        if not self.done:
            self.done = True
            await db.deduct_wallet(self.ctx.guild.id, self.ctx.author.id, self.fine // 2)
            await db.set_cooldown(self.ctx.guild.id, self.ctx.author.id, "crime", self.cd_fail)


class GrindCog(commands.Cog, name="Grind"):
    def __init__(self, bot):
        self.bot = bot

    # ── /work ───────────────────────────────────────────────────────
    @commands.hybrid_command(name="work", description="Work for coins. 1h cooldown. Minigame included.")
    async def work(self, ctx):
        if not await check_channel(ctx): return
        if not await check_cooldown(ctx, "work"): return
        await ctx.defer()

        mult     = await db.get_prestige_mult(ctx.guild.id, ctx.author.id)
        luck     = await db.get_luck_mult(ctx.guild.id, ctx.author.id)
        base_pay = int(random.randint(250, 600) * luck)
        cd       = config.WORK_CD

        game_type = random.choices(
            ["location", "task", "flavour"],
            weights=[35, 25, 40], k=1
        )[0]

        if game_type == "location":
            locs = random.sample(WORK_LOCATIONS, 3)
            desc = "**Pick your worksite:**\n" + "\n".join(f"{n} — *{t}*" for n, _, t in locs)
            e = ui.e(desc, ui.C.GRIND, title=f"{emojis.WORK} Work", author=ctx.author)
            view = WorkLocationView(ctx, base_pay, mult * luck, cd)
            await ctx.send(embed=e, view=view)

        elif game_type == "task":
            task_name, correct, choices, _ = random.choice(WORK_TASKS)
            random.shuffle(choices)
            desc = f"**Quick task:** {task_name}\nPick the right tool for a bonus!"
            e = ui.e(desc, ui.C.GRIND, title=f"{emojis.WORK} Work", author=ctx.author)
            view = WorkTaskView(ctx, base_pay, mult * luck, cd)
            await ctx.send(embed=e, view=view)

        else:
            payout  = int(base_pay * mult * luck)
            flavour = random.choice(WORK_FLAVOUR)
            await db.add_wallet(ctx.guild.id, ctx.author.id, payout)
            await db.set_cooldown(ctx.guild.id, ctx.author.id, "work", cd)
            await db.log_txn(ctx.guild.id, ctx.author.id, payout, "work")
            await ctx.send(embed=ui.win(payout, "Work", f"*{flavour}*", author=ctx.author))

    # ── /daily ──────────────────────────────────────────────────────
    @commands.hybrid_command(name="daily", description="Claim your daily coins. Streak multiplier applies.")
    async def daily(self, ctx):
        if not await check_channel(ctx): return
        await ctx.defer()

        streak   = await db.get_streak(ctx.guild.id, ctx.author.id)
        now      = datetime.now(timezone.utc)
        last     = streak.get("last_daily")

        if last:
            if last.tzinfo is None: last = last.replace(tzinfo=timezone.utc)
            hours_since = (now - last).total_seconds() / 3600
            if hours_since < 24:
                ready_unix = int((last + timedelta(hours=24)).timestamp())
                return await ctx.send(embed=ui.cooldown_embed("daily", ready_unix))
            days_since = (now - last).days
        else:
            days_since = 999

        # Streak logic — grace: 1 miss per 2 days
        new_streak = (streak.get("daily_streak", 0) + 1) if days_since <= 2 else 1
        streak_mult = min(2.0, 1.0 + (new_streak - 1) * 0.07)
        prestige_mult = await db.get_prestige_mult(ctx.guild.id, ctx.author.id)

        base   = random.randint(1200, 2400)
        payout = int(base * streak_mult * prestige_mult)

        # Streak milestone bonuses
        bonus_item = None
        if new_streak == 7:    bonus_item = "mystery_box"
        elif new_streak == 30: bonus_item = "mystery_box_gold"
        elif new_streak % 50 == 0: bonus_item = "lifesaver"

        await db.add_wallet(ctx.guild.id, ctx.author.id, payout)
        await db.update_streak(ctx.guild.id, ctx.author.id, new_streak, now)
        await db.log_txn(ctx.guild.id, ctx.author.id, payout, "daily")
        if bonus_item:
            await db.add_item(ctx.guild.id, ctx.author.id, bonus_item)

        streak_bar  = ui.progress_bar(new_streak % 7 or 7, 7, 7)
        streak_line = f"🔥 **{new_streak}** day streak ({streak_mult:.2f}×)\n{streak_bar}"
        bonus_line  = f"\n🎁 **Milestone bonus:** {ITEMS[bonus_item]['name']}!" if bonus_item else ""

        e = ui.win(payout, "Daily", f"{streak_line}{bonus_line}", author=ctx.author)
        await ctx.send(embed=e)

    # ── /beg ────────────────────────────────────────────────────────
    @commands.hybrid_command(name="beg", description="Beg for coins. Tiny payout. Occasionally drops an item.")
    async def beg(self, ctx):
        if not await check_channel(ctx): return
        if not await check_cooldown(ctx, "beg"): return
        await ctx.defer()

        BEG_LINES = [
            "A passing stranger tossed you some change without making eye contact.",
            "A pigeon walked up to you. You stared at each other. The pigeon left.",
            "Someone handed you a coupon. It's expired.",
            "A child gave you their last {n} coins from their allowance. You feel terrible.",
            "A kind soul read your sign and gave you something.",
            "You performed an improvised tap dance. Three people clapped. One paid.",
            "You held up a sign that said 'will debug for food.' It worked.",
            "A delivery robot passed by and dispensed coins by accident.",
            "The parking meter next to you had {n} coins left on it. Finder's keepers.",
            "Someone threw coins into the fountain and you retrieved them.",
        ]
        payout = random.randint(15, 90)
        note   = random.choice(BEG_LINES).format(n=payout)

        # Rare item drop (3%)
        item_drop = None
        if random.random() < 0.03:
            item_drop = random.choice(["lucky_clover", "mystery_box", "cd_remover"])
            await db.add_item(ctx.guild.id, ctx.author.id, item_drop)

        await db.add_wallet(ctx.guild.id, ctx.author.id, payout)
        await db.set_cooldown(ctx.guild.id, ctx.author.id, "beg", config.BEG_CD)
        await db.log_txn(ctx.guild.id, ctx.author.id, payout, "beg")

        bonus = f"\n🎁 Also found: **{ITEMS[item_drop]['name']}**!" if item_drop else ""
        await ctx.send(embed=ui.win(payout, "Beg", f"*{note}*{bonus}", author=ctx.author))

    # ── /search ─────────────────────────────────────────────────────
    @commands.hybrid_command(name="search", description="Search a location for coins. Pick wisely.")
    async def search(self, ctx):
        if not await check_channel(ctx): return
        if not await check_cooldown(ctx, "search"): return
        await ctx.defer()

        LOCATIONS = [
            ("🚗 Car seat cushions",  (40,  200),  True),
            ("🛋️ Couch",              (20,  150),  True),
            ("🗑️ Dumpster",           (0,   300),  True),
            ("📚 Old textbooks",      (50,  180),  True),
            ("🏧 ATM tray",           (100, 400),  True),
            ("🧥 Old jacket pocket",  (60,  250),  True),
            ("🌳 Under the park bench",(10, 180),  True),
            ("🧳 Lost luggage",       (0,   500),  True),
            ("🏪 Store parking lot",  (30,  220),  True),
        ]

        choices = random.sample(LOCATIONS, 3)
        chosen_idx = random.randint(0, 2)  # only one has real payout

        view = discord.ui.View(timeout=25)
        for i, (loc, rng, _) in enumerate(choices):
            btn = discord.ui.Button(label=loc, style=discord.ButtonStyle.primary, row=0)
            async def cb(inter, idx=i, location=loc, rng=rng):
                if inter.user.id != ctx.author.id:
                    return await inter.response.send_message("Not your search.", ephemeral=True)
                for c in view.children: c.disabled = True
                if idx == chosen_idx:
                    payout = random.randint(*rng)
                    if payout == 0:
                        e = ui.e("Nothing. The dust was undisturbed before you got here.", ui.C.WARN,
                                 title="🔍 Search", author=inter.user)
                    else:
                        await db.add_wallet(inter.guild.id, inter.user.id, payout)
                        await db.log_txn(inter.guild.id, inter.user.id, payout, "search")
                        e = ui.win(payout, "Search", f"📍 {location}", author=inter.user)
                else:
                    e = ui.e(f"📍 **{location}** — Nothing here.", ui.C.WARN,
                             title="🔍 Search", author=inter.user)
                await db.set_cooldown(inter.guild.id, inter.user.id, "search", config.SEARCH_CD)
                await inter.response.edit_message(embed=e, view=view)
            btn.callback = cb
            view.add_item(btn)

        e = ui.e("Pick a location to search. Only one has something worth taking.",
                 ui.C.GRIND, title=f"{emojis.SEARCH} Search", author=ctx.author)
        await ctx.send(embed=e, view=view)

    # ── /crime ──────────────────────────────────────────────────────
    @commands.hybrid_command(name="crime", description="Commit a crime. High reward, risk of fine. 30m cooldown.")
    async def crime(self, ctx):
        if not await check_channel(ctx): return
        if not await check_cooldown(ctx, "crime"): return
        await ctx.defer()

        wallet = await db.get_wallet(ctx.guild.id, ctx.author.id)
        mult   = await db.get_prestige_mult(ctx.guild.id, ctx.author.id)
        luck   = await db.get_luck_mult(ctx.guild.id, ctx.author.id)
        payout = int(random.randint(500, 2000) * mult * luck)
        fine   = random.randint(300, int(max(300, wallet * 0.35)))

        game_type = random.choices(
            ["safe", "escape", "disguise"],
            weights=[35, 35, 30], k=1
        )[0]

        game_titles = {
            "safe":     "🔐 Crack the safe — pick the right combination:",
            "escape":   "🏃 Pick your escape route:",
            "disguise": "🎭 Choose your disguise — pick one that won't raise suspicion:",
        }

        e = ui.e(game_titles[game_type], ui.C.ROB,
                 title=f"{emojis.CRIME} Crime", author=ctx.author)

        if game_type == "safe":
            view = CrimeSafeView(ctx, payout, fine, config.CRIME_CD, config.CRIME_CD - 300)
        elif game_type == "escape":
            view = CrimeEscapeView(ctx, payout, fine, config.CRIME_CD, config.CRIME_CD - 300)
        else:
            view = CrimeDisguiseView(ctx, payout, fine, config.CRIME_CD, config.CRIME_CD - 300)

        await ctx.send(embed=e, view=view)

    # ── /fish ───────────────────────────────────────────────────────
    @commands.hybrid_command(name="fish", description="Fish for items. Requires a fishing rod.")
    async def fish(self, ctx):
        if not await check_channel(ctx): return
        if not await check_cooldown(ctx, "fish"): return

        has_rod = await db.has_item(ctx.guild.id, ctx.author.id, "fishing_rod")
        if not has_rod:
            return await ctx.send(embed=ui.warn(
                "You need a 🎣 **Fishing Rod** to fish.\nBuy one from `/shop` for 12,000 🪙."
            ))
        await ctx.defer()

        CATCHES = [
            ("common_fish", 65), ("rare_fish", 20),
            ("treasure",    10), ("cd_remover",  5),
        ]
        items, weights = zip(*CATCHES)
        catch = random.choices(items, weights=weights, k=1)[0]
        await db.add_item(ctx.guild.id, ctx.author.id, catch)

        # Degrade rod
        rod_dur = await db.pool.fetchval(
            "SELECT durability FROM inventory WHERE guild_id=$1 AND user_id=$2 AND item_key='fishing_rod'",
            ctx.guild.id, ctx.author.id
        ) or 50
        new_dur = rod_dur - 1
        if new_dur <= 0:
            await db.remove_item(ctx.guild.id, ctx.author.id, "fishing_rod")
            rod_note = "\n⚠️ Your **Fishing Rod** broke! Buy a new one from `/shop`."
        else:
            await db.pool.execute(
                "UPDATE inventory SET durability=$3 WHERE guild_id=$1 AND user_id=$2 AND item_key='fishing_rod'",
                ctx.guild.id, ctx.author.id, new_dur
            )
            rod_note = f"\n🎣 Rod: `{new_dur}` uses remaining"

        await db.set_cooldown(ctx.guild.id, ctx.author.id, "fish", 30)
        item_info = ITEMS.get(catch, {})
        e = ui.e(
            f"You caught a **{item_info.get('name', catch)}**!{rod_note}",
            ui.C.WIN, title=f"{emojis.FISH} Fishing", author=ctx.author
        )
        await ctx.send(embed=e)

    # ── /dig ────────────────────────────────────────────────────────
    @commands.hybrid_command(name="dig", description="Dig for buried treasure. Requires a shovel.")
    async def dig(self, ctx):
        if not await check_channel(ctx): return
        if not await check_cooldown(ctx, "dig"): return

        has_shovel = await db.has_item(ctx.guild.id, ctx.author.id, "shovel")
        if not has_shovel:
            return await ctx.send(embed=ui.warn(
                "You need an ⛏️ **Shovel** to dig.\nBuy one from `/shop` for 8,000 🪙."
            ))
        await ctx.defer()

        FINDS = [
            ("dirt", 50), ("common_fish", 20), ("mystery_box", 15),
            ("treasure", 10), ("cd_remover", 5),
        ]
        items, weights = zip(*FINDS)
        find = random.choices(items, weights=weights, k=1)[0]
        await db.add_item(ctx.guild.id, ctx.author.id, find)

        # Degrade shovel
        dur = await db.pool.fetchval(
            "SELECT durability FROM inventory WHERE guild_id=$1 AND user_id=$2 AND item_key='shovel'",
            ctx.guild.id, ctx.author.id
        ) or 40
        new_dur = dur - 1
        if new_dur <= 0:
            await db.remove_item(ctx.guild.id, ctx.author.id, "shovel")
            tool_note = "\n⚠️ Your **Shovel** broke!"
        else:
            await db.pool.execute(
                "UPDATE inventory SET durability=$3 WHERE guild_id=$1 AND user_id=$2 AND item_key='shovel'",
                ctx.guild.id, ctx.author.id, new_dur
            )
            tool_note = f"\n⛏️ Shovel: `{new_dur}` uses remaining"

        await db.set_cooldown(ctx.guild.id, ctx.author.id, "dig", 30)
        item_info = ITEMS.get(find, {})
        e = ui.e(
            f"You dug up **{item_info.get('name', find)}**!{tool_note}",
            ui.C.WIN, title=f"{emojis.DIG} Digging", author=ctx.author
        )
        await ctx.send(embed=e)

    # ── /hunt ───────────────────────────────────────────────────────
    @commands.hybrid_command(name="hunt", description="Hunt animals. Requires a rifle and ammo.")
    async def hunt(self, ctx):
        if not await check_channel(ctx): return
        if not await check_cooldown(ctx, "hunt"): return

        has_rifle = await db.has_item(ctx.guild.id, ctx.author.id, "hunting_rifle")
        has_ammo  = await db.has_item(ctx.guild.id, ctx.author.id, "ammo")
        if not has_rifle:
            return await ctx.send(embed=ui.warn(
                "You need a 🔫 **Hunting Rifle** to hunt.\nBuy from `/shop` for 18,000 🪙."
            ))
        if not has_ammo:
            return await ctx.send(embed=ui.warn(
                "You're out of 🔴 **Ammo**. Buy a pack from `/shop` for 800 🪙."
            ))
        await ctx.defer()

        HUNTS = [("rabbit", 55), ("deer", 35), ("mystery_box_gold", 10)]
        items, weights = zip(*HUNTS)
        catch = random.choices(items, weights=weights, k=1)[0]
        await db.add_item(ctx.guild.id, ctx.author.id, catch)
        await db.remove_item(ctx.guild.id, ctx.author.id, "ammo", 1)
        await db.set_cooldown(ctx.guild.id, ctx.author.id, "hunt", 30)

        item_info = ITEMS.get(catch, {})
        ammo_left = await db.get_item_qty(ctx.guild.id, ctx.author.id, "ammo")
        e = ui.e(
            f"You hunted a **{item_info.get('name', catch)}**!\n🔴 Ammo remaining: `{ammo_left}`",
            ui.C.WIN, title=f"{emojis.HUNT} Hunting", author=ctx.author
        )
        await ctx.send(embed=e)

    # ── /postmemes ──────────────────────────────────────────────────
    @commands.hybrid_command(name="postmemes", description="Post memes for passive income. Requires a laptop.")
    async def postmemes(self, ctx):
        if not await check_channel(ctx): return
        if not await check_cooldown(ctx, "postmemes"): return

        has_laptop = await db.has_item(ctx.guild.id, ctx.author.id, "laptop")
        if not has_laptop:
            return await ctx.send(embed=ui.warn(
                "You need a 💻 **Laptop** to post memes.\nBuy from `/shop` for 25,000 🪙."
            ))
        await ctx.defer()

        import random as r
        payout = r.randint(400, 1200)
        mult   = await db.get_prestige_mult(ctx.guild.id, ctx.author.id)
        payout = int(payout * mult)
        await db.add_wallet(ctx.guild.id, ctx.author.id, payout)
        await db.set_cooldown(ctx.guild.id, ctx.author.id, "postmemes", 300)

        MEME_OUTCOMES = [
            "Posted 3 memes. One hit 4k views. The other two got 8.",
            "Your meme got ratio'd but you still got paid.",
            "The algorithm loved you today. The comment section did not.",
            "Someone stole your meme and got more views. You got the ad revenue anyway.",
            "Three people said 'bro really just stole this' under your original content.",
        ]

        # 20% chance laptop breaks
        if r.random() < 0.20:
            await db.remove_item(ctx.guild.id, ctx.author.id, "laptop")
            note = "\n⚠️ Your **Laptop** overheated and broke. Buy a new one from `/shop`."
        else:
            note = f"\n💻 Laptop still intact."

        e = ui.win(payout, "Post Memes",
                   f"*{r.choice(MEME_OUTCOMES)}*{note}",
                   author=ctx.author)
        await ctx.send(embed=e)

    # ── /weekly ─────────────────────────────────────────────────────
    @commands.hybrid_command(name="weekly", description="Claim your weekly payout. Big coins. 7 day cooldown.")
    async def weekly(self, ctx):
        if not await check_channel(ctx): return
        if not await check_cooldown(ctx, "weekly"): return
        await ctx.defer()

        mult   = await db.get_prestige_mult(ctx.guild.id, ctx.author.id)
        payout = int(random.randint(10_000, 50_000) * mult)
        await db.add_wallet(ctx.guild.id, ctx.author.id, payout)
        await db.set_cooldown(ctx.guild.id, ctx.author.id, "weekly", config.WEEKLY_CD)
        await db.log_txn(ctx.guild.id, ctx.author.id, payout, "weekly")

        e = ui.win(payout, "Weekly",
                   "Your weekly earnings. Come back in 7 days.",
                   author=ctx.author)
        await ctx.send(embed=e)


async def setup(bot):
    await bot.add_cog(GrindCog(bot))
