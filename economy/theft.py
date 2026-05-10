"""
economy/theft.py — /rob /bankrob /scout /wishlist
Full DM-style rob with padlock, bolt cutters, landmine, whiskey/alcohol, luck system.
"""
import discord
from discord.ext import commands
from datetime import datetime, timezone, timedelta
import random

import db
import config
import core.ui as ui
import emojis
from core.checks import check_channel, check_cooldown, check_passive_rob_cd


ROB_FLAVOUR_WIN = [
    "Clean getaway. Nobody saw a thing. Allegedly.",
    "You moved faster than their eyes could follow. Or maybe they just didn't care.",
    "Picked the right moment. Wrong person, right timing.",
    "In and out. Three seconds. Untouchable.",
    "The security camera had a sticky note over the lens. Lucky.",
    "You smiled at the guard on your way out. He smiled back. Neither of you knew.",
    "They were busy arguing about something unrelated. Perfect cover.",
    "Chaos creates opportunity. You created both.",
]

ROB_FLAVOUR_FAIL = [
    "The target was watching. You were not subtle.",
    "Tripped on nothing. Dropped everything. They stared.",
    "Your getaway vehicle was a rental scooter at 12% battery.",
    "You panicked and said 'excuse me' while running. They still caught you.",
    "The security footage is already online. You look exactly like yourself.",
    "Turned the wrong corner. Ended up back where you started.",
    "Someone's grandma recognised you. She yelled. Everyone heard.",
]


class BankrobView(discord.ui.View):
    """2-player bankrob. Target can call police via cell phone."""
    def __init__(self, attacker: discord.Member, target: discord.Member,
                 steal_amount: int, timeout: int = 45):
        super().__init__(timeout=timeout)
        self.attacker     = attacker
        self.target       = target
        self.steal_amount = steal_amount
        self.resolved     = False
        self.police_called = False

    @discord.ui.button(label="📱 Call Police", style=discord.ButtonStyle.danger)
    async def call_police(self, inter: discord.Interaction, btn):
        if inter.user.id != self.target.id:
            return await inter.response.send_message("Only the target can call police.", ephemeral=True)
        if self.resolved: return
        self.resolved = True

        has_phone = await db.has_item(inter.guild.id, self.target.id, "cell_phone")
        if not has_phone:
            return await inter.response.send_message(
                embed=ui.warn("You don't have a 📱 Cell Phone to call police!"),
                ephemeral=True
            )

        await db.remove_item(inter.guild.id, self.target.id, "cell_phone")
        # Robber pays compensation
        comp = int(self.steal_amount * 0.5)
        await db.transfer(inter.guild.id, self.attacker.id, self.target.id, comp)
        for c in self.children: c.disabled = True

        e = ui.e(
            f"📱 **{self.target.display_name}** called the police!\n"
            f"**{self.attacker.display_name}** pays {emojis.fmt_coin(comp)} compensation.",
            ui.C.WIN, title="🚨 Bankrob Stopped!"
        )
        await inter.response.edit_message(embed=e, view=self)
        self.stop()

    async def on_timeout(self):
        if not self.resolved:
            self.resolved = True
            # Heist succeeds
            for c in self.children: c.disabled = True


class TheftCog(commands.Cog, name="Theft"):
    def __init__(self, bot):
        self.bot = bot

    # ── /rob ────────────────────────────────────────────────────────
    @commands.hybrid_command(name="rob", description="Steal from another user's wallet. 1h cooldown.")
    @discord.app_commands.describe(member="Who to rob")
    async def rob(self, ctx, member: discord.Member):
        if not await check_channel(ctx): return
        if not await check_cooldown(ctx, "rob"): return
        if not await check_passive_rob_cd(ctx): return
        await ctx.defer()

        # Basic guards
        if member.id == ctx.author.id:
            return await ctx.send(embed=ui.warn("You can't rob yourself."))
        if member.bot:
            return await ctx.send(embed=ui.warn("Bots don't carry wallets."))

        cfg = await db.get_server_config(ctx.guild.id)
        if not cfg.get("rob_enabled", True):
            return await ctx.send(embed=ui.warn("Robbery is disabled on this server."))

        atk_wallet = await db.get_wallet(ctx.guild.id, ctx.author.id)
        def_eco    = await db.get_economy(ctx.guild.id, member.id)
        def_wallet = def_eco["wallet"]

        if atk_wallet < config.ROB_MIN_WALLET:
            return await ctx.send(embed=ui.warn(
                f"You need at least **{emojis.fmt_coin(config.ROB_MIN_WALLET)}** in your wallet to rob."
            ))
        if def_wallet <= 0:
            return await ctx.send(embed=ui.warn(
                f"**{member.display_name}** has nothing in their wallet."
            ))

        # Check target passive
        if def_eco.get("passive"):
            return await ctx.send(embed=ui.warn(
                f"**{member.display_name}** is in passive mode — they cannot be robbed."
            ))

        # Attacker passive can't rob (shouldn't reach here but safety check)
        atk_eco = await db.get_economy(ctx.guild.id, ctx.author.id)
        if atk_eco.get("passive"):
            return await ctx.send(embed=ui.warn(
                "Disable passive mode before robbing. (`/settings passive off`)"
            ))

        # Check padlock on target
        padlock = await db.get_effect(ctx.guild.id, member.id, "padlock")
        bolt    = await db.has_item(ctx.guild.id, ctx.author.id, "bolt_cutters")

        if padlock and not bolt:
            fine = random.randint(500, int(atk_wallet * 0.35))
            await db.deduct_wallet(ctx.guild.id, ctx.author.id, fine)
            await db.set_cooldown(ctx.guild.id, ctx.author.id, "rob", config.ROB_CD_FAIL)
            e = ui.e(
                f"{emojis.PADLOCK} **{member.display_name}** has a padlock.\n"
                f"You paid **{emojis.fmt_coin(fine)}** in damages.",
                ui.C.LOSS, title=f"{emojis.CAUGHT} Caught!", author=ctx.author
            )
            return await ctx.send(embed=e)

        if padlock and bolt:
            await db.remove_item(ctx.guild.id, ctx.author.id, "bolt_cutters", 1)
            await db.remove_effect(ctx.guild.id, member.id, "padlock")
            # Continue — padlock bypassed

        # Check landmine on target
        landmine = await db.has_item(ctx.guild.id, member.id, "landmine")
        if landmine:
            await db.remove_item(ctx.guild.id, member.id, "landmine", 1)
            fine = random.randint(1000, int(atk_wallet * 0.60))
            lifesaver = await db.has_item(ctx.guild.id, ctx.author.id, "lifesaver")

            if lifesaver:
                await db.remove_item(ctx.guild.id, ctx.author.id, "lifesaver", 1)
                actual_fine = int(fine * 0.4)
                await db.deduct_wallet(ctx.guild.id, ctx.author.id, actual_fine)
                await db.set_cooldown(ctx.guild.id, ctx.author.id, "rob", config.ROB_CD_FAIL)
                e = ui.e(
                    f"💣 **{member.display_name}** had a landmine!\n"
                    f"💊 Your **Lifesaver** saved you — only lost {emojis.fmt_coin(actual_fine)}.",
                    ui.C.WARN, title="💥 BOOM — Survived!", author=ctx.author
                )
            else:
                await db.deduct_wallet(ctx.guild.id, ctx.author.id, fine)
                await db.set_cooldown(ctx.guild.id, ctx.author.id, "rob", config.ROB_CD_FAIL)
                e = ui.e(
                    f"💣 **{member.display_name}** had a landmine!\n"
                    f"You paid **{emojis.fmt_coin(fine)}** in the blast.",
                    ui.C.LOSS, title="💥 BOOM", author=ctx.author
                )
            return await ctx.send(embed=e)

        # Luck modifiers from items
        luck_mult = await db.get_luck_mult(ctx.guild.id, ctx.author.id)
        death_chance = 0.0

        whiskey = await db.has_item(ctx.guild.id, ctx.author.id, "whiskey")
        alcohol = await db.has_item(ctx.guild.id, ctx.author.id, "alcohol")

        if whiskey:
            await db.remove_item(ctx.guild.id, ctx.author.id, "whiskey", 1)
            luck_mult *= 1.25
        elif alcohol:
            await db.remove_item(ctx.guild.id, ctx.author.id, "alcohol", 1)
            luck_mult *= 1.45
            death_chance = 0.10

        # Drunk death check
        if death_chance > 0 and random.random() < death_chance:
            fine = int(atk_wallet * 0.50)
            await db.deduct_wallet(ctx.guild.id, ctx.author.id, fine)
            await db.set_cooldown(ctx.guild.id, ctx.author.id, "rob", config.ROB_CD_FAIL)
            e = ui.e(
                f"🍺 The alcohol hit different this time.\n"
                f"You passed out mid-robbery and lost **{emojis.fmt_coin(fine)}**.",
                ui.C.LOSS, title="💀 Died of Drunkness", author=ctx.author
            )
            return await ctx.send(embed=e)

        # Rob outcome — luck reduces fail chance
        fail_chance = max(0.20, 0.55 - (luck_mult - 1.0) * 0.25)
        if random.random() < fail_chance:
            fine = random.randint(300, int(atk_wallet * 0.30))
            await db.deduct_wallet(ctx.guild.id, ctx.author.id, fine)
            await db.set_cooldown(ctx.guild.id, ctx.author.id, "rob", config.ROB_CD_FAIL)
            note = random.choice(ROB_FLAVOUR_FAIL)
            e = ui.e(
                f"You tried to rob **{member.display_name}** and got caught.\n"
                f"Fine: **{emojis.fmt_coin(fine)}**\n\n*{note}*",
                ui.C.LOSS, title=f"{emojis.CAUGHT} Caught!", author=ctx.author
            )
            return await ctx.send(embed=e)

        # Success — calculate steal amount
        max_steal = min(def_wallet, atk_wallet * 100)
        pct  = random.choices(
            [0.05, 0.12, 0.30, 0.65],
            weights=[25, 40, 25, 10]
        )[0]
        stolen = max(1, int(max_steal * pct))

        # Drop 10% while escaping (10% chance)
        dropped = 0
        if random.random() < 0.10:
            dropped = int(stolen * 0.10)
            stolen  = max(1, stolen - dropped)

        labels = {
            "tiny":   "a **TINY** amount 🤏",
            "small":  "a small amount 💸",
            "decent": "a decent chunk 💰",
            "alot":   "**BASICALLY EVERYTHING** 🤑",
        }
        label = (labels["tiny"]   if pct <= 0.08 else
                 labels["small"]  if pct <= 0.18 else
                 labels["decent"] if pct <= 0.45 else
                 labels["alot"])

        ok = await db.transfer(ctx.guild.id, member.id, ctx.author.id, stolen)
        if not ok:
            stolen = def_wallet
            await db.transfer(ctx.guild.id, member.id, ctx.author.id, stolen)

        await db.set_cooldown(ctx.guild.id, ctx.author.id, "rob", config.ROB_CD_WIN)
        await db.log_txn(ctx.guild.id, ctx.author.id, stolen, "rob", f"from {member.id}")
        await db.log_txn(ctx.guild.id, member.id, -stolen, "robbed", f"by {ctx.author.id}")

        note  = random.choice(ROB_FLAVOUR_WIN)
        extra = f"\n💨 Dropped **{emojis.fmt_coin(dropped)}** escaping." if dropped else ""
        e     = ui.e(
            f"You stole {label} from **{member.display_name}**!\n"
            f"{emojis.PLUS} **{emojis.fmt_coin(stolen)}**{extra}\n\n*{note}*",
            ui.C.ROB, title=f"{emojis.ROB} Robbery!", author=ctx.author
        )
        await ctx.send(embed=e)

        # Notify victim
        try:
            await member.send(embed=ui.e(
                f"💀 **{ctx.author.display_name}** robbed you in **{ctx.guild.name}**!\n"
                f"They stole **{emojis.fmt_coin(stolen)}** from your wallet.",
                ui.C.LOSS, title="You've been robbed!"
            ))
        except Exception:
            pass

    # ── /bankrob ────────────────────────────────────────────────────
    @commands.hybrid_command(name="bankrob", description="Attempt to rob a user's bank. High risk, huge reward.")
    @discord.app_commands.describe(member="Who to bankrob")
    async def bankrob(self, ctx, member: discord.Member):
        if not await check_channel(ctx): return
        if not await check_cooldown(ctx, "bankrob"): return
        await ctx.defer()

        if member.id == ctx.author.id:
            return await ctx.send(embed=ui.warn("You can't bankrob yourself."))
        if member.bot:
            return await ctx.send(embed=ui.warn("Bots don't have banks."))

        def_eco = await db.get_economy(ctx.guild.id, member.id)
        atk_eco = await db.get_economy(ctx.guild.id, ctx.author.id)

        if def_eco["bank"] < 5_000:
            return await ctx.send(embed=ui.warn(
                f"**{member.display_name}**'s bank has less than 5,000 🪙 — not worth the risk."
            ))
        if atk_eco["wallet"] < 5_000:
            return await ctx.send(embed=ui.warn(
                "You need at least 5,000 🪙 in your wallet for a bankrob attempt."
            ))

        steal_pct    = random.uniform(0.10, 0.40)
        steal_amount = int(def_eco["bank"] * steal_pct)
        fine         = int(atk_eco["wallet"] * 0.50)

        e = ui.e(
            f"{emojis.HEIST} **{ctx.author.display_name}** is attempting to rob "
            f"**{member.display_name}**'s bank!\n\n"
            f"**{member.display_name}**: use 📱 **Call Police** within 45 seconds to stop the heist "
            f"(requires Cell Phone in inventory).\n\n"
            f"At risk: **{emojis.fmt_coin(steal_amount)}** ({int(steal_pct*100)}% of bank)",
            ui.C.ROB, title="🏦 Bank Robbery in Progress!"
        )
        view = BankrobView(ctx.author, member, steal_amount, timeout=45)
        msg  = await ctx.send(embed=e, view=view)

        await view.wait()
        for c in view.children: c.disabled = True

        if view.police_called:
            return  # already handled in button callback

        # Heist succeeded
        base_fail = 0.35
        if random.random() < base_fail:
            # Failed anyway (guard patrol, dye pack, etc.)
            await db.deduct_wallet(ctx.guild.id, ctx.author.id, fine)
            await db.set_cooldown(ctx.guild.id, ctx.author.id, "bankrob", 21600)
            fail_e = ui.e(
                f"🚨 A guard patrol caught you mid-heist.\n"
                f"Fine: **{emojis.fmt_coin(fine)}**",
                ui.C.LOSS, title="Bankrob Failed!"
            )
            await msg.edit(embed=fail_e, view=view)
            return

        # Transfer from bank
        async with db.pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    "UPDATE economy SET bank=bank-$3 WHERE guild_id=$1 AND user_id=$2 AND bank>=$3",
                    ctx.guild.id, member.id, steal_amount
                )
                await conn.execute(
                    "UPDATE economy SET wallet=wallet+$3, net_worth=net_worth+$3 "
                    "WHERE guild_id=$1 AND user_id=$2",
                    ctx.guild.id, ctx.author.id, steal_amount
                )

        await db.set_cooldown(ctx.guild.id, ctx.author.id, "bankrob", 21600)
        win_e = ui.e(
            f"✅ Heist complete! Walked out with **{emojis.fmt_coin(steal_amount)}**.",
            ui.C.WIN, title=f"{emojis.HEIST} Bankrob Success!"
        )
        await msg.edit(embed=win_e, view=view)

    # ── /scout ───────────────────────────────────────────────────────
    @commands.hybrid_command(name="scout", description="Spy on a user's wallet. Small fee.")
    @discord.app_commands.describe(member="Who to scout")
    async def scout(self, ctx, member: discord.Member):
        if not await check_channel(ctx): return
        if not await check_cooldown(ctx, "scout"): return
        await ctx.defer()

        FEE = 200
        ok  = await db.deduct_wallet(ctx.guild.id, ctx.author.id, FEE)
        if not ok:
            return await ctx.send(embed=ui.warn(f"Scout costs {emojis.fmt_coin(FEE)}."))

        def_eco = await db.get_economy(ctx.guild.id, member.id)
        has_fake_id = await db.get_effect(ctx.guild.id, member.id, "fake_id")

        if has_fake_id:
            e = ui.e(
                f"🆔 **{member.display_name}** has a Fake ID. Their information is hidden.",
                ui.C.WARN, title="🔍 Scout"
            )
            return await ctx.send(embed=e)

        padlock = await db.get_effect(ctx.guild.id, member.id, "padlock")
        passive = def_eco.get("passive", False)

        e = ui.e(
            f"**Wallet:** {emojis.fmt_coin(def_eco['wallet'])}\n"
            f"**Padlock:** {'✅ Equipped' if padlock else '❌ None'}\n"
            f"**Passive:** {'🛡️ Active' if passive else '❌ No'}",
            ui.C.INFO,
            title=f"🔍 Scout — {member.display_name}"
        )
        await db.set_cooldown(ctx.guild.id, ctx.author.id, "scout", 300)
        await ctx.send(embed=e)

    # ── /wishlist ───────────────────────────────────────────────────
    @commands.hybrid_command(name="wishlist",
                             description="Top 5 richest wallets. Who to rob.")
    async def wishlist(self, ctx):
        if not await check_channel(ctx): return
        await ctx.defer()

        rows = await db.pool.fetch(
            """SELECT e.user_id, e.wallet
               FROM economy e
               LEFT JOIN active_effects ae
                 ON e.guild_id=ae.guild_id AND e.user_id=ae.user_id AND ae.effect_type='fake_id'
               WHERE e.guild_id=$1
                 AND e.passive=FALSE
                 AND ae.user_id IS NULL
                 AND e.wallet >= $2
               ORDER BY e.wallet DESC
               LIMIT 5""",
            ctx.guild.id, config.ROB_MIN_WALLET
        )

        if not rows:
            return await ctx.send(embed=ui.warn("No eligible targets found."))

        medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣"]
        lines  = []
        for i, r in enumerate(rows):
            m = ctx.guild.get_member(r["user_id"])
            if not m: continue
            padlock = await db.get_effect(ctx.guild.id, r["user_id"], "padlock")
            lock_icon = " 🔒" if padlock else ""
            lines.append(f"{medals[i]} **{m.display_name}**{lock_icon} — {emojis.fmt_coin(r['wallet'])}")

        e = ui.e(
            "\n".join(lines) or "No targets found.",
            ui.C.ROB, title="🎯 Wishlist — Top Wallets"
        )
        e.set_footer(text="🔒 = Has padlock | Passive players and Fake ID holders are hidden")
        await ctx.send(embed=e)


async def setup(bot):
    await bot.add_cog(TheftCog(bot))
