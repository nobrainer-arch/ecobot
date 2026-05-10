"""
core/ui.py — Single source of truth for every embed in the bot.
RULE: ctx.send(embed=discord.Embed(...)) NEVER appears in command files.
      Commands call ui.win(), ui.loss(), ui.balance_embed(), etc.
      Change something here → changes everywhere.
"""
import discord
from config import FOOTER_TXT
import emojis

# ── Colours ────────────────────────────────────────────────────────
class C:
    ECONOMY = 0x5865F2   # blurple
    WIN     = 0x57F287   # green
    LOSS    = 0xED4245   # red
    WARN    = 0xFEE75C   # yellow
    INFO    = 0x2B2D31   # dark neutral
    ROB     = 0xF6A832   # gold
    GRIND   = 0xEB459E   # pink
    GAMBLE  = 0x9B59B6   # purple
    MARKET  = 0x1ABC9C   # teal
    PRESTIGE= 0xFFD700   # gold

# ── Core builders ──────────────────────────────────────────────────

def e(desc: str, color: int = C.INFO, title: str = "",
      author: discord.Member | None = None) -> discord.Embed:
    """Base embed. Everything else calls this."""
    emb = discord.Embed(description=desc, color=color)
    if title:
        emb.title = title
    if author:
        emb.set_author(name=author.display_name,
                       icon_url=author.display_avatar.url)
    emb.set_footer(text=FOOTER_TXT)
    return emb

def coins(n: int) -> str:
    return emojis.fmt_coin(n)

def win(amount: int, cmd: str, note: str = "",
        author: discord.Member | None = None) -> discord.Embed:
    desc = f"{emojis.PLUS} **{coins(amount)}**"
    if note: desc += f"\n{note}"
    return e(desc, C.WIN, title=f"✅ {cmd}", author=author)

def loss(amount: int, cmd: str, note: str = "",
         author: discord.Member | None = None) -> discord.Embed:
    desc = f"{emojis.MINUS} **{coins(amount)}**"
    if note: desc += f"\n{note}"
    return e(desc, C.LOSS, title=f"❌ {cmd}", author=author)

def warn(msg: str) -> discord.Embed:
    return e(f"⚠️ {msg}", C.WARN)

def cooldown_embed(cmd: str, ready_unix: int) -> discord.Embed:
    """Live countdown — Discord updates this client-side, zero bot requests."""
    return e(f"⏱️ `/{cmd}` is on cooldown.\nReady <t:{ready_unix}:R>.", C.WARN)

# ── Balance embed ──────────────────────────────────────────────────

def balance_embed(member: discord.Member, wallet: int, bank: int,
                  bank_max: int, net_worth: int, rank: int,
                  passive: bool, streak: int = 0) -> discord.Embed:
    emb = discord.Embed(color=C.ECONOMY)
    emb.set_author(name=f"{member.display_name}'s balance",
                   icon_url=member.display_avatar.url)
    emb.add_field(name=f"{emojis.WALLET} Wallet",
                  value=coins(wallet), inline=True)
    emb.add_field(name=f"{emojis.BANK} Bank",
                  value=f"{coins(bank)}\n`{_bar(bank, bank_max, 8)}` {coins(bank_max)} max",
                  inline=True)
    emb.add_field(name=f"{emojis.NETWORTH} Net Worth",
                  value=coins(net_worth), inline=True)
    emb.add_field(name=f"{emojis.RANK} Server Rank",
                  value=f"#{rank:,}", inline=True)
    if streak > 0:
        emb.add_field(name=f"{emojis.STREAK} Daily Streak",
                      value=f"{streak} day{'s' if streak != 1 else ''}", inline=True)
    if passive:
        emb.add_field(name=f"{emojis.SHIELD} Passive",
                      value="Active — rob immune", inline=True)
    emb.set_footer(text=FOOTER_TXT)
    return emb

# ── Shop embed ─────────────────────────────────────────────────────

def shop_embed(items: list[dict]) -> discord.Embed:
    from items.item_db import ITEMS, RARITY_COLOR
    emb = discord.Embed(title="🛒 Shop", color=C.MARKET)
    emb.description = "Use `/buy <item>` to purchase. Stock rotates every 4h."
    for it in items:
        info = ITEMS.get(it["key"], {})
        icon = emojis.get_item(it["key"])
        rar  = emojis.get_rarity(info.get("rarity", "common"))
        emb.add_field(
            name=f"{icon} {info.get('name', it['key'])} {rar}",
            value=(
                f"**{coins(info.get('shop_price', 0))}**\n"
                f"*{info.get('desc','No description')}*"
            ),
            inline=True,
        )
    emb.set_footer(text=FOOTER_TXT)
    return emb

# ── Inventory embed ────────────────────────────────────────────────

def inventory_embed(member: discord.Member, items: list[dict],
                    page: int, total_pages: int) -> discord.Embed:
    from items.item_db import ITEMS
    emb = discord.Embed(
        title=f"{member.display_name}'s Inventory",
        color=C.ECONOMY
    )
    emb.set_thumbnail(url=member.display_avatar.url)
    if not items:
        emb.description = "Nothing here. Buy something from `/shop`!"
    else:
        for row in items:
            info = ITEMS.get(row["item_key"], {})
            icon = emojis.get_item(row["item_key"])
            rar  = emojis.get_rarity(info.get("rarity", "common"))
            dur  = f" `{row['durability']} uses`" if row["durability"] > 0 else ""
            emb.add_field(
                name=f"{icon} {info.get('name', row['item_key'])} {rar}",
                value=f"×{row['quantity']}{dur}",
                inline=True,
            )
    emb.set_footer(text=f"{FOOTER_TXT} • Page {page+1}/{total_pages}")
    return emb

# ── Profile embed ──────────────────────────────────────────────────

def profile_embed(member: discord.Member, eco: dict, streak: dict,
                  prestige: dict, badges: list[str], title_str: str = "") -> discord.Embed:
    emb = discord.Embed(color=C.PRESTIGE if prestige["prestige_level"] > 0 else C.ECONOMY)
    emb.set_author(name=member.display_name, icon_url=member.display_avatar.url)
    if title_str:
        emb.title = title_str
    stars = emojis.PRESTIGE * prestige["prestige_level"] if prestige["prestige_level"] > 0 else "—"
    emb.add_field(name=f"{emojis.WALLET} Wallet",
                  value=coins(eco["wallet"]), inline=True)
    emb.add_field(name=f"{emojis.NETWORTH} Net Worth",
                  value=coins(eco["net_worth"]), inline=True)
    emb.add_field(name=f"{emojis.PRESTIGE} Prestige",
                  value=stars, inline=True)
    emb.add_field(name=f"{emojis.STREAK} Best Streak",
                  value=f"{streak.get('longest_streak',0)} days", inline=True)
    emb.add_field(name=f"{emojis.BADGE} Badges",
                  value=f"{len(badges)} earned", inline=True)
    emb.add_field(name="💰 Lifetime Earned",
                  value=coins(prestige.get("total_earned", 0)), inline=True)
    if badges:
        emb.add_field(name="Recent Badges",
                      value=" ".join(badges[-6:]) if badges else "None", inline=False)
    emb.set_footer(text=FOOTER_TXT)
    return emb

# ── Leaderboard embed ──────────────────────────────────────────────

def leaderboard_embed(guild: discord.Guild, rows: list[dict],
                      sort_label: str = "Net Worth") -> discord.Embed:
    emb = discord.Embed(title=f"🏆 {guild.name} — {sort_label} Leaderboard",
                        color=C.PRESTIGE)
    medals = ["🥇", "🥈", "🥉"]
    lines  = []
    for i, r in enumerate(rows):
        m = guild.get_member(r["user_id"])
        if not m: continue
        medal = medals[i] if i < 3 else f"`#{i+1}`"
        val   = coins(r.get("net_worth", 0))
        lines.append(f"{medal} **{m.display_name}** — {val}")
    emb.description = "\n".join(lines) or "No data yet."
    emb.set_footer(text=FOOTER_TXT)
    return emb

# ── Quests embed ───────────────────────────────────────────────────

def quests_embed(member: discord.Member, quests: list[dict]) -> discord.Embed:
    emb = discord.Embed(title=f"{emojis.QUEST} Daily Quests", color=C.GRIND)
    emb.set_author(name=member.display_name, icon_url=member.display_avatar.url)
    for q in quests:
        done    = q.get("completed", False)
        claimed = q.get("claimed", False)
        prog    = q.get("progress", 0)
        tgt     = q.get("target", 1)
        bar     = _bar(prog, tgt, 8)
        icon    = "✅" if claimed else ("🔲" if not done else "🎁")
        rwd     = q.get("reward", {})
        rwd_str = f"+{coins(rwd.get('coins', 0))}"
        if rwd.get("xp"): rwd_str += f" · +{rwd['xp']} XP"
        emb.add_field(
            name=f"{icon} {q['name']}",
            value=f"{q['desc']}\n`{bar}` {prog}/{tgt}\n*{rwd_str}*",
            inline=False,
        )
    done_count = sum(1 for q in quests if q.get("completed"))
    emb.set_footer(text=f"{FOOTER_TXT} • {done_count}/{len(quests)} completed today")
    return emb

# ── Market embeds ──────────────────────────────────────────────────

def market_listing_embed(listing: dict, seller: discord.Member | None,
                         item_info: dict) -> discord.Embed:
    emb = discord.Embed(
        title=f"🏷️ {item_info.get('name', listing['item_key'])}",
        color=C.MARKET
    )
    icon    = emojis.get_item(listing["item_key"])
    rar     = emojis.get_rarity(item_info.get("rarity", "common"))
    emb.description = (
        f"{icon} {rar} ×{listing['quantity']}\n"
        f"**Price:** {coins(listing['price'])} each\n"
        f"**Total:** {coins(listing['price'] * listing['quantity'])}\n"
        f"**Code:** `{listing['code']}`\n"
        f"**Seller:** {seller.mention if seller else 'Unknown'}\n"
        f"**Expires:** <t:{int(listing['expires_at'].timestamp())}:R>"
    )
    emb.set_footer(text=f"{FOOTER_TXT} • /market buy {listing['code']}")
    return emb

# ── Blackjack embed ────────────────────────────────────────────────

def bj_embed(player_cards: list, dealer_show: list,
             player_total: int, bet: int,
             state: str = "playing") -> discord.Embed:
    def _card_row(cards: list) -> str:
        return "  ".join(f"`{c}`" for c in cards)

    dealer_hidden = "  `?`" if state == "playing" else ""
    color = {
        "playing": C.GAMBLE, "win": C.WIN, "loss": C.LOSS,
        "push": C.WARN, "blackjack": C.PRESTIGE
    }.get(state, C.GAMBLE)

    emb = discord.Embed(title=f"{emojis.BLACKJACK} Blackjack — Bet: {coins(bet)}", color=color)
    emb.add_field(
        name="🃏 Dealer",
        value=_card_row(dealer_show) + dealer_hidden,
        inline=False
    )
    emb.add_field(
        name=f"👤 You ({player_total})",
        value=_card_row(player_cards),
        inline=False
    )
    status_map = {
        "playing":   "Your turn — Hit, Stand, or Double?",
        "win":       f"✅ You win! +{coins(bet)}",
        "loss":      f"❌ You lose. -{coins(bet)}",
        "push":      "🤝 Push — bet returned.",
        "blackjack": f"🌟 BLACKJACK! +{coins(int(bet * 1.5))}",
        "bust":      f"💥 Bust! >{21} — -{coins(bet)}",
        "dealer_bust": f"✅ Dealer busts! +{coins(bet)}",
    }
    emb.add_field(name="Status", value=status_map.get(state, ""), inline=False)
    emb.set_footer(text=FOOTER_TXT)
    return emb

# ── Slots embed ────────────────────────────────────────────────────

def slots_embed(reels: list[str], result: str,
                bet: int, payout: int) -> discord.Embed:
    color = C.WIN if payout > 0 else C.LOSS
    emb   = discord.Embed(title=f"{emojis.SLOTS} Slots", color=color)
    emb.description = (
        f"```\n"
        f"┌─────────────┐\n"
        f"│  {reels[0]}  {reels[1]}  {reels[2]}  │\n"
        f"└─────────────┘\n"
        f"```"
        + (f"\n{emojis.PLUS} **{coins(payout)}** — {result}!" if payout > 0
           else f"\n{emojis.MINUS} **{coins(bet)}** — {result}.")
    )
    emb.set_footer(text=FOOTER_TXT)
    return emb

# ── Economy health (admin) ─────────────────────────────────────────

def health_embed(guild: discord.Guild, snap: dict, growth: float) -> discord.Embed:
    status = "🟢 Healthy" if growth < 0.10 else ("🟡 Elevated" if growth < 0.20 else "🔴 Inflating")
    emb = discord.Embed(title=f"📊 Economy Health — {guild.name}", color=C.INFO)
    emb.add_field(name="💰 Total Supply",
                  value=coins(snap["total_supply"]), inline=True)
    emb.add_field(name="👛 In Wallets",
                  value=coins(snap["total_wallet"]), inline=True)
    emb.add_field(name="🏦 In Banks",
                  value=coins(snap["total_bank"]), inline=True)
    emb.add_field(name="📈 7-Day Growth",
                  value=f"{growth*100:.1f}%", inline=True)
    emb.add_field(name="👥 Active Users (7d)",
                  value=str(snap["active_users"]), inline=True)
    emb.add_field(name="Status", value=status, inline=True)
    emb.set_footer(text=FOOTER_TXT)
    return emb

# ── Utilities ──────────────────────────────────────────────────────

def _bar(current: int, maximum: int, length: int = 10) -> str:
    if maximum <= 0: return "░" * length
    filled = min(length, int((current / maximum) * length))
    return "█" * filled + "░" * (length - filled)

def progress_bar(current: int, maximum: int, length: int = 10) -> str:
    bar = _bar(current, maximum, length)
    pct = int((current / max(maximum, 1)) * 100)
    return f"`{bar}` {pct}%"
