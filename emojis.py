# emojis.py — Replace IDs after uploading to your server
# Format: <:name:ID> for static, <a:name:ID> for animated
# Get ID: right-click emoji in Discord → Copy Emoji ID
# Or in chat type \:emoji_name: and send

# ── Currency ──────────────────────────────────────────────────────
COIN      = "<:eco_coin:REPLACE_ID>"
BILL      = "<:eco_cash:REPLACE_ID>"
GEM       = "<:eco_gem:REPLACE_ID>"
WALLET    = "<:eco_wallet:REPLACE_ID>"
BANK      = "<:eco_bank:REPLACE_ID>"
NETWORTH  = "<:eco_networth:REPLACE_ID>"
RANK      = "<:eco_rank:REPLACE_ID>"
GROWTH    = "<:eco_growth:REPLACE_ID>"

# ── Transaction ───────────────────────────────────────────────────
PLUS      = "<:eco_plus:REPLACE_ID>"
MINUS     = "<:eco_minus:REPLACE_ID>"
TAX       = "<:eco_tax:REPLACE_ID>"
PASSIVE   = "<:eco_passive:REPLACE_ID>"
STREAK    = "<:eco_streak:REPLACE_ID>"

# ── Grind commands ────────────────────────────────────────────────
WORK      = "<:eco_work:REPLACE_ID>"
DAILY     = "<:eco_daily:REPLACE_ID>"
BEG       = "<:eco_beg:REPLACE_ID>"
SEARCH    = "<:eco_search:REPLACE_ID>"
CRIME     = "<:eco_crime:REPLACE_ID>"
FISH      = "<:eco_fish:REPLACE_ID>"
DIG       = "<:eco_dig:REPLACE_ID>"
HUNT      = "<:eco_hunt:REPLACE_ID>"
POSTMEMES = "<:eco_postmemes:REPLACE_ID>"
WEEKLY    = "<:eco_weekly:REPLACE_ID>"

# ── Theft system ──────────────────────────────────────────────────
ROB       = "<:eco_rob:REPLACE_ID>"
CAUGHT    = "<:eco_caught:REPLACE_ID>"
PADLOCK   = "<:eco_padlock:REPLACE_ID>"
LANDMINE  = "<:eco_landmine:REPLACE_ID>"
HEIST     = "<:eco_heist:REPLACE_ID>"
SHIELD    = "<:eco_passive:REPLACE_ID>"

# ── Gambling ──────────────────────────────────────────────────────
BLACKJACK = "<:eco_blackjack:REPLACE_ID>"
SLOTS     = "<:eco_slots:REPLACE_ID>"
COINFLIP  = "<:eco_coinflip:REPLACE_ID>"
DICE      = "<:eco_dice_6:REPLACE_ID>"
LOTTERY   = "<:eco_lottery:REPLACE_ID>"
COIN_H    = "<:eco_coin_heads:REPLACE_ID>"
COIN_T    = "<:eco_coin_tails:REPLACE_ID>"

DICE_FACES = {
    1: "<:eco_dice_1:REPLACE_ID>",
    2: "<:eco_dice_2:REPLACE_ID>",
    3: "<:eco_dice_3:REPLACE_ID>",
    4: "<:eco_dice_4:REPLACE_ID>",
    5: "<:eco_dice_5:REPLACE_ID>",
    6: "<:eco_dice_6:REPLACE_ID>",
}

# ── Rarity ────────────────────────────────────────────────────────
RARITY = {
    "common":    "<:rarity_common:REPLACE_ID>",
    "uncommon":  "<:rarity_uncommon:REPLACE_ID>",
    "rare":      "<:rarity_rare:REPLACE_ID>",
    "epic":      "<:rarity_epic:REPLACE_ID>",
    "legendary": "<:rarity_legendary:REPLACE_ID>",
    "mythic":    "<:rarity_mythic:REPLACE_ID>",
}

# ── Progression ───────────────────────────────────────────────────
BADGE     = "<:eco_badge:REPLACE_ID>"
PRESTIGE  = "<:eco_prestige:REPLACE_ID>"
QUEST     = "<:eco_quest:REPLACE_ID>"
XP_BAR    = "<:eco_xp:REPLACE_ID>"

# ── Item icons ────────────────────────────────────────────────────
ITEM = {
    "padlock":       "<:item_padlock:REPLACE_ID>",
    "landmine":      "<:item_landmine:REPLACE_ID>",
    "bolt_cutters":  "<:item_boltcutters:REPLACE_ID>",
    "whiskey":       "<:item_whiskey:REPLACE_ID>",
    "alcohol":       "<:item_alcohol:REPLACE_ID>",
    "lifesaver":     "<:item_lifesaver:REPLACE_ID>",
    "fishing_rod":   "<:item_fishing_rod:REPLACE_ID>",
    "shovel":        "<:item_shovel:REPLACE_ID>",
    "hunting_rifle": "<:item_rifle:REPLACE_ID>",
    "ammo":          "<:item_boltcutters:REPLACE_ID>",
    "laptop":        "<:item_laptop:REPLACE_ID>",
    "lifesaver":     "<:item_lifesaver:REPLACE_ID>",
    "cd_remover":    "<:item_cdremover:REPLACE_ID>",
    "lucky_clover":  "<:item_luckyclover:REPLACE_ID>",
    "mystery_box":   "<:item_mystery_box:REPLACE_ID>",
    "fake_id":       "<:item_fakeid:REPLACE_ID>",
    "cell_phone":    "<:item_cellphone:REPLACE_ID>",
    "coin_bomb":     "<:item_coinbomb:REPLACE_ID>",
}

def get_item(key: str) -> str:
    return ITEM.get(key, "📦")

def get_rarity(tier: str) -> str:
    return RARITY.get(tier, "⬜")

def fmt_coin(n: int) -> str:
    """Format coins with custom emoji. Falls back to 🪙 if not uploaded yet."""
    emoji = COIN if "REPLACE_ID" not in COIN else "🪙"
    return f"{n:,} {emoji}"
