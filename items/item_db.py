# items/item_db.py — Every item defined once. Shop, inventory, market, use all read from here.

ITEMS: dict[str, dict] = {

    # ── Protection ─────────────────────────────────────────────────
    "padlock": {
        "name": "🔒 Padlock", "rarity": "common", "tradable": True,
        "shop_price": 3_500, "sell_price": 1_200,
        "desc": "Blocks /rob attempts. Robbers pay a fine. Lasts 30 days.",
        "effect": {"type": "padlock", "duration_days": 30},
        "stackable": False, "in_shop": True,
    },
    "landmine": {
        "name": "💣 Landmine", "rarity": "uncommon", "tradable": True,
        "shop_price": 6_000, "sell_price": 2_500,
        "desc": "Hidden trap. Triggers on rob — robber pays a massive fine.",
        "effect": {"type": "passive_trap"},
        "stackable": False, "in_shop": True,
    },
    "fake_id": {
        "name": "🆔 Fake ID", "rarity": "uncommon", "tradable": True,
        "shop_price": 8_000, "sell_price": 3_000,
        "desc": "Hides you from /wishlist. Harder to find via /scout. 30 days.",
        "effect": {"type": "fake_id", "duration_days": 30},
        "stackable": False, "in_shop": True,
    },
    "cell_phone": {
        "name": "📱 Cell Phone", "rarity": "common", "tradable": True,
        "shop_price": 4_000, "sell_price": 1_500,
        "desc": "Call police during a /bankrob to stop it. Robbers compensate you.",
        "effect": {"type": "active_interrupt"},
        "stackable": False, "in_shop": True,
    },

    # ── Attack / Rob ────────────────────────────────────────────────
    "bolt_cutters": {
        "name": "🔧 Bolt Cutters", "rarity": "common", "tradable": True,
        "shop_price": 2_000, "sell_price": 800,
        "desc": "Bypass target's padlock on /rob. Consumed on use.",
        "effect": {"type": "bypass_padlock"},
        "stackable": True, "in_shop": True,
    },
    "whiskey": {
        "name": "🥃 Whiskey", "rarity": "common", "tradable": True,
        "shop_price": 1_500, "sell_price": 600,
        "desc": "+25% rob luck on next /rob attempt. No downside.",
        "effect": {"type": "rob_luck", "value": 1.25},
        "stackable": True, "in_shop": True,
    },
    "alcohol": {
        "name": "🍺 Alcohol", "rarity": "common", "tradable": True,
        "shop_price": 1_200, "sell_price": 500,
        "desc": "+45% rob luck, but 10% chance you die instead.",
        "effect": {"type": "rob_luck", "value": 1.45, "death_chance": 0.10},
        "stackable": True, "in_shop": True,
    },

    # ── Grind tools ─────────────────────────────────────────────────
    "fishing_rod": {
        "name": "🎣 Fishing Rod", "rarity": "common", "tradable": True,
        "shop_price": 12_000, "sell_price": 4_000,
        "desc": "Required for /fish. 50 uses before it breaks.",
        "effect": {"type": "tool", "command": "fish", "max_durability": 50},
        "stackable": False, "has_durability": True, "in_shop": True,
    },
    "shovel": {
        "name": "⛏️ Shovel", "rarity": "common", "tradable": True,
        "shop_price": 8_000, "sell_price": 2_800,
        "desc": "Required for /dig. 40 uses before it breaks.",
        "effect": {"type": "tool", "command": "dig", "max_durability": 40},
        "stackable": False, "has_durability": True, "in_shop": True,
    },
    "hunting_rifle": {
        "name": "🔫 Hunting Rifle", "rarity": "uncommon", "tradable": True,
        "shop_price": 18_000, "sell_price": 7_000,
        "desc": "Required for /hunt. Uses ammo packs separately.",
        "effect": {"type": "tool", "command": "hunt"},
        "stackable": False, "in_shop": True,
    },
    "ammo": {
        "name": "🔴 Ammo Pack", "rarity": "common", "tradable": True,
        "shop_price": 800, "sell_price": 300,
        "desc": "20 shots for /hunt. Consumed per use.",
        "effect": {"type": "consumable_charge", "command": "hunt", "charges": 20},
        "stackable": True, "in_shop": True,
    },
    "laptop": {
        "name": "💻 Laptop", "rarity": "rare", "tradable": True,
        "shop_price": 25_000, "sell_price": 10_000,
        "desc": "Required for /postmemes. 20% chance to break per use.",
        "effect": {"type": "tool", "command": "postmemes", "break_chance": 0.20},
        "stackable": False, "in_shop": True,
    },

    # ── Consumables ─────────────────────────────────────────────────
    "lifesaver": {
        "name": "💊 Lifesaver", "rarity": "rare", "tradable": True,
        "shop_price": 7_500, "sell_price": 3_000,
        "desc": "Survive one death event. Keeps your wallet coins.",
        "effect": {"type": "death_prevention"},
        "stackable": False, "in_shop": True,
    },
    "cd_remover": {
        "name": "⏩ CD Remover", "rarity": "epic", "tradable": True,
        "shop_price": None,
        "sell_price": 8_000,
        "desc": "Skip any one command cooldown instantly. Drop only.",
        "effect": {"type": "skip_cooldown"},
        "stackable": True, "in_shop": False,
    },
    "lucky_clover": {
        "name": "🍀 Lucky Clover", "rarity": "uncommon", "tradable": True,
        "shop_price": 2_500, "sell_price": 1_000,
        "desc": "+15% luck on your next command.",
        "effect": {"type": "luck_boost", "value": 1.15, "uses": 1},
        "stackable": True, "in_shop": True,
    },
    "mystery_box": {
        "name": "📦 Mystery Box", "rarity": "uncommon", "tradable": True,
        "shop_price": 5_000, "sell_price": 1_500,
        "desc": "Random item inside. Common to rare.",
        "effect": {"type": "loot_box", "rarity_weights": [50, 35, 12, 3, 0]},
        "stackable": True, "in_shop": True,
    },
    "mystery_box_gold": {
        "name": "📦✨ Golden Box", "rarity": "rare", "tradable": True,
        "shop_price": None, "sell_price": 5_000,
        "desc": "Rare loot box. Uncommon to legendary.",
        "effect": {"type": "loot_box", "rarity_weights": [0, 40, 40, 17, 3]},
        "stackable": True, "in_shop": False,
    },
    "coin_bomb": {
        "name": "🎰 Coin Bomb", "rarity": "legendary", "tradable": True,
        "shop_price": None, "sell_price": 15_000,
        "desc": "Drop in a server. 5–10 random members each receive coins.",
        "effect": {"type": "server_event", "recipients": (5, 10), "total_coins": 50_000},
        "stackable": True, "in_shop": False,
    },

    # ── Catch items (from fishing/digging/hunting) ──────────────────
    "common_fish":   {"name": "🐟 Fish",          "rarity": "common",  "tradable": True,
                      "shop_price": None, "sell_price": 120,
                      "desc": "A plain fish. Sellable.", "stackable": True, "in_shop": False},
    "rare_fish":     {"name": "🐠 Rare Fish",      "rarity": "rare",    "tradable": True,
                      "shop_price": None, "sell_price": 750,
                      "desc": "A rare catch.", "stackable": True, "in_shop": False},
    "treasure":      {"name": "💰 Treasure Chest", "rarity": "rare",    "tradable": True,
                      "shop_price": None, "sell_price": 2_000,
                      "desc": "Found buried. Contains coins.", "stackable": True, "in_shop": False},
    "dirt":          {"name": "🪨 Dirt Clump",     "rarity": "common",  "tradable": False,
                      "shop_price": None, "sell_price": 15,
                      "desc": "Just dirt. Worth almost nothing.", "stackable": True, "in_shop": False},
    "rabbit":        {"name": "🐇 Rabbit",         "rarity": "common",  "tradable": True,
                      "shop_price": None, "sell_price": 250,
                      "desc": "Hunted rabbit.", "stackable": True, "in_shop": False},
    "deer":          {"name": "🦌 Deer",           "rarity": "uncommon","tradable": True,
                      "shop_price": None, "sell_price": 900,
                      "desc": "A large catch.", "stackable": True, "in_shop": False},
}

RARITY_ORDER  = ["common", "uncommon", "rare", "epic", "legendary", "mythic"]
RARITY_COLOR  = {
    "common":    0x95A5A6,
    "uncommon":  0x57F287,
    "rare":      0x5865F2,
    "epic":      0x9B59B6,
    "legendary": 0xF6A832,
    "mythic":    0xFF0000,
}

SHOP_ROTATION = [
    "padlock", "bolt_cutters", "whiskey", "alcohol",
    "lucky_clover", "mystery_box", "lifesaver",
    "fishing_rod", "shovel", "hunting_rifle", "ammo", "laptop",
    "landmine", "fake_id", "cell_phone",
]

def get_item(key: str) -> dict:
    return ITEMS.get(key, {})

def get_shop_items(seed: int | None = None) -> list[dict]:
    """Return 8 shop items. Rotates based on the hour seed."""
    import random, time
    rng = random.Random(seed or int(time.time() // 14400))  # changes every 4h
    keys = [k for k in SHOP_ROTATION if ITEMS.get(k, {}).get("in_shop")]
    rng.shuffle(keys)
    return [{"key": k, **ITEMS[k]} for k in keys[:8]]

def loot_box_result(rarity_weights: list[int]) -> str:
    """Pick a random item based on rarity weights [common, uncommon, rare, epic, legendary]."""
    import random
    pool_by_rarity = {}
    for key, info in ITEMS.items():
        rar = info.get("rarity", "common")
        pool_by_rarity.setdefault(rar, []).append(key)

    tier = random.choices(RARITY_ORDER[:5], weights=rarity_weights, k=1)[0]
    pool = pool_by_rarity.get(tier, pool_by_rarity.get("common", ["dirt"]))
    return random.choice(pool)
