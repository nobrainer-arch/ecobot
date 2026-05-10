"""
progression/quests.py — Daily and weekly quest system.
3 daily quests + 1 weekly. Claim inline. Scales with activity.
"""
import discord
from discord.ext import commands
from datetime import date, datetime, timezone
import json, random

import db
import core.ui as ui
import emojis
from core.checks import check_channel

DAILY_POOL = [
    {"id":"work3",      "name":"Hard Worker",     "desc":"Use /work 3 times.",             "type":"work",          "target":3,  "reward":{"coins":800,  "xp":50}},
    {"id":"daily1",     "name":"Consistent",      "desc":"Claim your /daily.",             "type":"daily",         "target":1,  "reward":{"coins":500,  "xp":30}},
    {"id":"beg5",       "name":"Humble Pie",       "desc":"Use /beg 5 times.",              "type":"beg",           "target":5,  "reward":{"coins":300,  "xp":20}},
    {"id":"rob1",       "name":"Five Finger Discount","desc":"Successfully rob someone.",   "type":"rob_success",   "target":1,  "reward":{"coins":1200, "xp":80}},
    {"id":"search3",    "name":"Explorer",         "desc":"/search 3 times.",              "type":"search",        "target":3,  "reward":{"coins":600,  "xp":40}},
    {"id":"crime2",     "name":"Petty Criminal",   "desc":"Attempt /crime 2 times.",        "type":"crime",         "target":2,  "reward":{"coins":900,  "xp":60}},
    {"id":"gamble2",    "name":"Risk Taker",       "desc":"Gamble 2 times (any game).",    "type":"gamble",        "target":2,  "reward":{"coins":700,  "xp":50}},
    {"id":"deposit1",   "name":"Saver",            "desc":"Deposit coins into the bank.",   "type":"deposit",       "target":1,  "reward":{"coins":400,  "xp":25}},
    {"id":"fish3",      "name":"Fisher",           "desc":"/fish 3 times.",                "type":"fish",          "target":3,  "reward":{"coins":600,  "xp":40}},
    {"id":"hunt2",      "name":"Hunter",           "desc":"/hunt 2 times.",                "type":"hunt",          "target":2,  "reward":{"coins":700,  "xp":45}},
    {"id":"sell1",      "name":"Merchant",         "desc":"Sell an item.",                 "type":"sell",          "target":1,  "reward":{"coins":500,  "xp":30}},
    {"id":"dig3",       "name":"Digger",           "desc":"/dig 3 times.",                 "type":"dig",           "target":3,  "reward":{"coins":550,  "xp":35}},
]

WEEKLY_POOL = [
    {"id":"work20",     "name":"Workaholic",       "desc":"Use /work 20 times this week.",   "type":"work",        "target":20, "reward":{"coins":15000,"xp":500,"item":"mystery_box_gold"}},
    {"id":"rob5",       "name":"Seasoned Robber",  "desc":"Successfully rob 5 times.",       "type":"rob_success", "target":5,  "reward":{"coins":20000,"xp":600,"item":"lucky_clover"}},
    {"id":"crime10",    "name":"Career Criminal",  "desc":"Attempt crime 10 times.",         "type":"crime",       "target":10, "reward":{"coins":18000,"xp":550,"item":"mystery_box"}},
    {"id":"gamble10",   "name":"High Roller",      "desc":"Gamble 10 times.",                "type":"gamble",      "target":10, "reward":{"coins":12000,"xp":400,"item":"mystery_box"}},
    {"id":"fish15",     "name":"Master Fisher",    "desc":"/fish 15 times this week.",       "type":"fish",        "target":15, "reward":{"coins":14000,"xp":450,"item":"cd_remover"}},
]


def _today_seed() -> int:
    today = date.today()
    return int(today.strftime("%Y%m%d"))

def _week_seed() -> int:
    today = date.today()
    week  = today.isocalendar()[1]
    return int(f"{today.year}{week:02d}")


async def _load_quests(guild_id: int, user_id: int) -> dict:
    row = await db.pool.fetchrow(
        "SELECT quest_data, last_reset FROM daily_quests WHERE guild_id=$1 AND user_id=$2",
        guild_id, user_id
    )
    today = date.today()
    if not row or row["last_reset"] != today:
        return {"quests": [], "weekly": [], "last_reset": str(today)}
    try:
        return json.loads(row["quest_data"])
    except Exception:
        return {"quests": [], "weekly": [], "last_reset": str(today)}


async def _save_quests(guild_id: int, user_id: int, data: dict):
    await db.pool.execute(
        """INSERT INTO daily_quests (guild_id, user_id, quest_data, last_reset)
           VALUES ($1,$2,$3,$4)
           ON CONFLICT (guild_id, user_id) DO UPDATE SET quest_data=$3, last_reset=$4""",
        guild_id, user_id, json.dumps(data), date.today()
    )


def _assign_quests(data: dict) -> dict:
    today = date.today()

    if not data.get("quests"):
        rng    = random.Random(_today_seed())
        pool   = rng.sample(DAILY_POOL, min(3, len(DAILY_POOL)))
        data["quests"] = [
            {"id": q["id"], "name": q["name"], "desc": q["desc"],
             "type": q["type"], "target": q["target"],
             "reward": q["reward"], "progress": 0,
             "completed": False, "claimed": False}
            for q in pool
        ]

    if not data.get("weekly"):
        rng     = random.Random(_week_seed())
        weekly  = rng.choice(WEEKLY_POOL)
        data["weekly"] = [{
            "id": weekly["id"], "name": weekly["name"],
            "desc": weekly["desc"], "type": weekly["type"],
            "target": weekly["target"], "reward": weekly["reward"],
            "progress": 0, "completed": False, "claimed": False
        }]

    return data


async def award_quest_progress(guild_id: int, user_id: int, event: str, value: int = 1):
    """Called by other cogs when game events happen."""
    data = await _load_quests(guild_id, user_id)
    data = _assign_quests(data)

    changed = False
    for q in data.get("quests", []) + data.get("weekly", []):
        if q.get("completed"): continue
        if q["type"] == event:
            q["progress"] = min(q["target"], q.get("progress", 0) + value)
            if q["progress"] >= q["target"]:
                q["completed"] = True
            changed = True

    if changed:
        await _save_quests(guild_id, user_id, data)


class QuestClaimView(discord.ui.View):
    def __init__(self, ctx, data: dict):
        super().__init__(timeout=60)
        self.ctx  = ctx
        self.data = data

    @discord.ui.button(label="🎁 Claim Rewards", style=discord.ButtonStyle.success)
    async def claim(self, inter: discord.Interaction, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not your quests.", ephemeral=True)

        all_q = self.data.get("quests", []) + self.data.get("weekly", [])
        claimable = [q for q in all_q if q.get("completed") and not q.get("claimed")]

        if not claimable:
            return await inter.response.send_message("Nothing to claim yet.", ephemeral=True)

        total_coins = 0
        items_earned = []
        names = []

        for q in claimable:
            q["claimed"] = True
            rwd = q.get("reward", {})
            total_coins += rwd.get("coins", 0)
            if rwd.get("item"):
                items_earned.append(rwd["item"])
            names.append(q["name"])

        await _save_quests(inter.guild.id, inter.user.id, self.data)
        if total_coins:
            await db.add_wallet(inter.guild.id, inter.user.id, total_coins)
        for item in items_earned:
            await db.add_item(inter.guild.id, inter.user.id, item)

        items_str = ""
        if items_earned:
            from items.item_db import ITEMS as ITEM_DB
            items_str = "\n🎁 " + ", ".join(
                ITEM_DB.get(k, {}).get("name", k) for k in items_earned
            )

        await inter.response.send_message(
            embed=ui.e(
                "✅ " + "\n✅ ".join(names) + f"\n\n"
                f"**+{emojis.fmt_coin(total_coins)}**{items_str}",
                ui.C.WIN, title="🎁 Rewards Claimed!"
            ), ephemeral=True
        )

    @discord.ui.button(label="🔄", style=discord.ButtonStyle.secondary)
    async def refresh(self, inter: discord.Interaction, btn):
        if inter.user.id != self.ctx.author.id:
            return await inter.response.send_message("Not yours.", ephemeral=True)
        data = await _load_quests(inter.guild.id, inter.user.id)
        data = _assign_quests(data)
        e    = _build_quest_embed(inter.user, data)
        self.data = data
        await inter.response.edit_message(embed=e, view=self)


def _build_quest_embed(member: discord.Member, data: dict) -> discord.Embed:
    all_q  = data.get("quests", []) + data.get("weekly", [])
    e      = discord.Embed(title=f"{emojis.QUEST} Quests", color=ui.C.GRIND)
    e.set_author(name=member.display_name, icon_url=member.display_avatar.url)
    e.description = "Complete quests for bonus coins and items.\nDaily quests reset at midnight UTC."
    for q in all_q:
        done    = q.get("completed", False)
        claimed = q.get("claimed", False)
        prog    = q.get("progress", 0)
        tgt     = q.get("target", 1)
        bar     = ui._bar(prog, tgt, 8)
        icon    = "✅" if claimed else ("🎁" if done else "🔲")
        rwd     = q.get("reward", {})
        rwd_str = f"+{emojis.fmt_coin(rwd.get('coins', 0))}"
        if rwd.get("item"):
            from items.item_db import ITEMS as ITEM_DB
            rwd_str += f" + {ITEM_DB.get(rwd['item'],{}).get('name', rwd['item'])}"
        tag     = "📅 WEEKLY" if q in data.get("weekly", []) else "📆 Daily"
        e.add_field(
            name=f"{icon} {q['name']} [{tag}]",
            value=f"{q['desc']}\n`{bar}` {prog}/{tgt}\n*{rwd_str}*",
            inline=False
        )
    done_count = sum(1 for q in all_q if q.get("completed"))
    e.set_footer(text=f"Quests • {done_count}/{len(all_q)} completed")
    return e


class QuestCog(commands.Cog, name="Quests"):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="quests", description="View and claim your daily and weekly quests.")
    async def quests(self, ctx):
        if not await check_channel(ctx): return
        await ctx.defer()

        data = await _load_quests(ctx.guild.id, ctx.author.id)
        data = _assign_quests(data)
        await _save_quests(ctx.guild.id, ctx.author.id, data)

        e    = _build_quest_embed(ctx.author, data)
        view = QuestClaimView(ctx, data)
        await ctx.send(embed=e, view=view)


async def setup(bot):
    await bot.add_cog(QuestCog(bot))
