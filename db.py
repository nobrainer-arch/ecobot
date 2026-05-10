import asyncpg
import config
from datetime import datetime, timezone

pool: asyncpg.Pool | None = None

MIGRATIONS = [
    """CREATE TABLE IF NOT EXISTS economy (
        guild_id    BIGINT NOT NULL,
        user_id     BIGINT NOT NULL,
        wallet      BIGINT NOT NULL DEFAULT 0,
        bank        BIGINT NOT NULL DEFAULT 0,
        bank_max    BIGINT NOT NULL DEFAULT 50000,
        gems        INT    NOT NULL DEFAULT 0,
        net_worth   BIGINT NOT NULL DEFAULT 0,
        passive     BOOLEAN NOT NULL DEFAULT FALSE,
        updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        PRIMARY KEY (guild_id, user_id)
    )""",
    """CREATE TABLE IF NOT EXISTS cooldowns (
        guild_id    BIGINT NOT NULL,
        user_id     BIGINT NOT NULL,
        command     TEXT NOT NULL,
        expires_at  TIMESTAMPTZ NOT NULL,
        PRIMARY KEY (guild_id, user_id, command)
    )""",
    """CREATE TABLE IF NOT EXISTS inventory (
        guild_id    BIGINT NOT NULL,
        user_id     BIGINT NOT NULL,
        item_key    TEXT NOT NULL,
        quantity    INT  NOT NULL DEFAULT 1,
        durability  INT  NOT NULL DEFAULT -1,
        acquired_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        PRIMARY KEY (guild_id, user_id, item_key)
    )""",
    """CREATE TABLE IF NOT EXISTS active_effects (
        guild_id    BIGINT NOT NULL,
        user_id     BIGINT NOT NULL,
        effect_type TEXT NOT NULL,
        value       FLOAT NOT NULL DEFAULT 1.0,
        expires_at  TIMESTAMPTZ,
        source_item TEXT,
        PRIMARY KEY (guild_id, user_id, effect_type)
    )""",
    """CREATE TABLE IF NOT EXISTS streaks (
        guild_id       BIGINT NOT NULL,
        user_id        BIGINT NOT NULL,
        daily_streak   INT NOT NULL DEFAULT 0,
        last_daily     TIMESTAMPTZ,
        longest_streak INT NOT NULL DEFAULT 0,
        PRIMARY KEY (guild_id, user_id)
    )""",
    """CREATE TABLE IF NOT EXISTS txn_log (
        id          BIGSERIAL PRIMARY KEY,
        guild_id    BIGINT NOT NULL,
        user_id     BIGINT NOT NULL,
        amount      BIGINT NOT NULL,
        type        TEXT NOT NULL,
        note        TEXT,
        created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )""",
    "CREATE INDEX IF NOT EXISTS txn_log_user ON txn_log (guild_id, user_id, created_at DESC)",
    """CREATE TABLE IF NOT EXISTS market (
        id          BIGSERIAL PRIMARY KEY,
        guild_id    BIGINT NOT NULL,
        seller_id   BIGINT NOT NULL,
        item_key    TEXT NOT NULL,
        quantity    INT NOT NULL DEFAULT 1,
        price       BIGINT NOT NULL,
        listed_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        expires_at  TIMESTAMPTZ NOT NULL,
        code        TEXT UNIQUE NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS user_badges (
        guild_id    BIGINT NOT NULL,
        user_id     BIGINT NOT NULL,
        badge_id    TEXT NOT NULL,
        earned_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        PRIMARY KEY (guild_id, user_id, badge_id)
    )""",
    """CREATE TABLE IF NOT EXISTS daily_quests (
        guild_id    BIGINT NOT NULL,
        user_id     BIGINT NOT NULL,
        quest_data  JSONB NOT NULL DEFAULT '{}',
        last_reset  DATE NOT NULL DEFAULT CURRENT_DATE,
        PRIMARY KEY (guild_id, user_id)
    )""",
    """CREATE TABLE IF NOT EXISTS prestige (
        guild_id        BIGINT NOT NULL,
        user_id         BIGINT NOT NULL,
        prestige_level  INT NOT NULL DEFAULT 0,
        last_prestige   TIMESTAMPTZ,
        total_earned    BIGINT NOT NULL DEFAULT 0,
        PRIMARY KEY (guild_id, user_id)
    )""",
    """CREATE TABLE IF NOT EXISTS server_config (
        guild_id         BIGINT PRIMARY KEY,
        economy_channel  BIGINT,
        rob_enabled      BOOLEAN DEFAULT TRUE,
        tax_rate         FLOAT DEFAULT 0.02,
        drop_rate_mult   FLOAT DEFAULT 1.0,
        created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )""",
    """CREATE TABLE IF NOT EXISTS economy_health (
        guild_id       BIGINT NOT NULL,
        snapshot_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        total_wallet   BIGINT NOT NULL,
        total_bank     BIGINT NOT NULL,
        total_supply   BIGINT NOT NULL,
        active_users   INT NOT NULL,
        PRIMARY KEY (guild_id, snapshot_at)
    )""",
    """CREATE TABLE IF NOT EXISTS pay_log (
        guild_id    BIGINT NOT NULL,
        user_id     BIGINT NOT NULL,
        count       INT NOT NULL DEFAULT 0,
        window_start TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        PRIMARY KEY (guild_id, user_id)
    )""",
]

async def init():
    global pool

    dsn = config.DATABASE_URL

    # Render (and some other hosts) append ?sslmode=require to the URL.
    # asyncpg doesn't read that query param — it needs ssl= kwarg instead.
    ssl = None
    if "sslmode=require" in dsn:
        dsn = dsn.split("?")[0]   # strip everything after ?
        import ssl as _ssl
        ssl = _ssl.create_default_context()
        ssl.check_hostname = False
        ssl.verify_mode    = _ssl.CERT_NONE

    pool = await asyncpg.create_pool(
        dsn,
        min_size=2,
        max_size=10,
        ssl=ssl,
    )
    async with pool.acquire() as conn:
        for sql in MIGRATIONS:
            try:
                await conn.execute(sql)
            except Exception as e:
                print(f"Migration warning: {e}")
    print("✅ Database ready")

# ── Economy helpers ────────────────────────────────────────────────

async def ensure_economy(guild_id: int, user_id: int):
    await pool.execute(
        "INSERT INTO economy (guild_id, user_id) VALUES ($1,$2) ON CONFLICT DO NOTHING",
        guild_id, user_id
    )

async def get_economy(guild_id: int, user_id: int) -> dict:
    await ensure_economy(guild_id, user_id)
    row = await pool.fetchrow(
        "SELECT * FROM economy WHERE guild_id=$1 AND user_id=$2", guild_id, user_id
    )
    return dict(row)

async def add_wallet(guild_id: int, user_id: int, amount: int):
    await ensure_economy(guild_id, user_id)
    await pool.execute(
        """UPDATE economy SET wallet=wallet+$3, net_worth=net_worth+$3, updated_at=NOW()
           WHERE guild_id=$1 AND user_id=$2""",
        guild_id, user_id, amount
    )
    if amount > 0:
        await log_txn(guild_id, user_id, amount, "earn")

async def deduct_wallet(guild_id: int, user_id: int, amount: int) -> bool:
    """Returns False if insufficient funds."""
    await ensure_economy(guild_id, user_id)
    result = await pool.execute(
        """UPDATE economy SET wallet=wallet-$3, net_worth=GREATEST(net_worth-$3,0), updated_at=NOW()
           WHERE guild_id=$1 AND user_id=$2 AND wallet>=$3""",
        guild_id, user_id, amount
    )
    success = result.split()[-1] == "1"
    if success:
        await log_txn(guild_id, user_id, -amount, "spend")
    return success

async def get_wallet(guild_id: int, user_id: int) -> int:
    row = await pool.fetchrow(
        "SELECT wallet FROM economy WHERE guild_id=$1 AND user_id=$2", guild_id, user_id
    )
    return row["wallet"] if row else 0

async def transfer(guild_id: int, from_id: int, to_id: int, amount: int) -> bool:
    """Atomic wallet transfer."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            ok = await conn.fetchrow(
                "UPDATE economy SET wallet=wallet-$3, updated_at=NOW() "
                "WHERE guild_id=$1 AND user_id=$2 AND wallet>=$3 RETURNING user_id",
                guild_id, from_id, amount
            )
            if not ok:
                return False
            await conn.execute(
                "INSERT INTO economy (guild_id, user_id, wallet, net_worth) VALUES ($1,$2,$3,$3) "
                "ON CONFLICT (guild_id, user_id) DO UPDATE SET wallet=economy.wallet+$3, "
                "net_worth=economy.net_worth+$3, updated_at=NOW()",
                guild_id, to_id, amount
            )
    return True

# ── Cooldown helpers ───────────────────────────────────────────────

async def get_cooldown(guild_id: int, user_id: int, command: str) -> int | None:
    """Returns seconds remaining, or None if not on cooldown."""
    row = await pool.fetchrow(
        "SELECT expires_at FROM cooldowns WHERE guild_id=$1 AND user_id=$2 AND command=$3",
        guild_id, user_id, command
    )
    if not row:
        return None
    now  = datetime.now(timezone.utc)
    exp  = row["expires_at"]
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    rem  = (exp - now).total_seconds()
    if rem <= 0:
        await pool.execute(
            "DELETE FROM cooldowns WHERE guild_id=$1 AND user_id=$2 AND command=$3",
            guild_id, user_id, command
        )
        return None
    return int(rem)

async def set_cooldown(guild_id: int, user_id: int, command: str, seconds: int):
    from datetime import timedelta
    exp = datetime.now(timezone.utc) + timedelta(seconds=seconds)
    await pool.execute(
        """INSERT INTO cooldowns (guild_id, user_id, command, expires_at)
           VALUES ($1,$2,$3,$4)
           ON CONFLICT (guild_id, user_id, command) DO UPDATE SET expires_at=$4""",
        guild_id, user_id, command, exp
    )

async def cooldown_expiry_unix(guild_id: int, user_id: int, command: str) -> int | None:
    """Returns the Unix timestamp when cooldown expires, for <t:X:R> formatting."""
    row = await pool.fetchrow(
        "SELECT expires_at FROM cooldowns WHERE guild_id=$1 AND user_id=$2 AND command=$3",
        guild_id, user_id, command
    )
    if not row:
        return None
    exp = row["expires_at"]
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    return int(exp.timestamp())

# ── Inventory helpers ──────────────────────────────────────────────

async def has_item(guild_id: int, user_id: int, item_key: str) -> bool:
    qty = await pool.fetchval(
        "SELECT quantity FROM inventory WHERE guild_id=$1 AND user_id=$2 AND item_key=$3",
        guild_id, user_id, item_key
    )
    return (qty or 0) > 0

async def get_item_qty(guild_id: int, user_id: int, item_key: str) -> int:
    return await pool.fetchval(
        "SELECT quantity FROM inventory WHERE guild_id=$1 AND user_id=$2 AND item_key=$3",
        guild_id, user_id, item_key
    ) or 0

async def add_item(guild_id: int, user_id: int, item_key: str, qty: int = 1):
    await pool.execute(
        """INSERT INTO inventory (guild_id, user_id, item_key, quantity)
           VALUES ($1,$2,$3,$4)
           ON CONFLICT (guild_id, user_id, item_key)
           DO UPDATE SET quantity=inventory.quantity+$4""",
        guild_id, user_id, item_key, qty
    )

async def remove_item(guild_id: int, user_id: int, item_key: str, qty: int = 1) -> bool:
    result = await pool.execute(
        """UPDATE inventory SET quantity=quantity-$4
           WHERE guild_id=$1 AND user_id=$2 AND item_key=$3 AND quantity>=$4""",
        guild_id, user_id, item_key, qty
    )
    if result.split()[-1] == "1":
        await pool.execute(
            "DELETE FROM inventory WHERE guild_id=$1 AND user_id=$2 AND item_key=$3 AND quantity<=0",
            guild_id, user_id, item_key
        )
        return True
    return False

async def get_inventory(guild_id: int, user_id: int) -> list[dict]:
    rows = await pool.fetch(
        "SELECT item_key, quantity, durability, acquired_at FROM inventory "
        "WHERE guild_id=$1 AND user_id=$2 ORDER BY acquired_at DESC",
        guild_id, user_id
    )
    return [dict(r) for r in rows]

# ── Effects helpers ────────────────────────────────────────────────

async def get_effect(guild_id: int, user_id: int, effect_type: str) -> dict | None:
    row = await pool.fetchrow(
        "SELECT * FROM active_effects WHERE guild_id=$1 AND user_id=$2 AND effect_type=$3",
        guild_id, user_id, effect_type
    )
    if not row:
        return None
    r = dict(row)
    # Check expiry
    if r.get("expires_at"):
        exp = r["expires_at"]
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < datetime.now(timezone.utc):
            await remove_effect(guild_id, user_id, effect_type)
            return None
    return r

async def set_effect(guild_id: int, user_id: int, effect_type: str,
                     value: float = 1.0, expires_at=None, source_item: str = ""):
    await pool.execute(
        """INSERT INTO active_effects (guild_id, user_id, effect_type, value, expires_at, source_item)
           VALUES ($1,$2,$3,$4,$5,$6)
           ON CONFLICT (guild_id, user_id, effect_type)
           DO UPDATE SET value=$4, expires_at=$5, source_item=$6""",
        guild_id, user_id, effect_type, value, expires_at, source_item
    )

async def remove_effect(guild_id: int, user_id: int, effect_type: str):
    await pool.execute(
        "DELETE FROM active_effects WHERE guild_id=$1 AND user_id=$2 AND effect_type=$3",
        guild_id, user_id, effect_type
    )

async def get_luck_mult(guild_id: int, user_id: int) -> float:
    """Aggregate luck from all active luck-boost effects."""
    rows = await pool.fetch(
        "SELECT value, expires_at FROM active_effects "
        "WHERE guild_id=$1 AND user_id=$2 AND effect_type='luck_boost'",
        guild_id, user_id
    )
    mult = 1.0
    now  = datetime.now(timezone.utc)
    for r in rows:
        exp = r["expires_at"]
        if exp:
            if exp.tzinfo is None: exp = exp.replace(tzinfo=timezone.utc)
            if exp < now: continue
        mult *= r["value"]
    return mult

# ── Prestige helpers ───────────────────────────────────────────────

async def get_prestige(guild_id: int, user_id: int) -> dict:
    row = await pool.fetchrow(
        "SELECT * FROM prestige WHERE guild_id=$1 AND user_id=$2", guild_id, user_id
    )
    if not row:
        return {"prestige_level": 0, "total_earned": 0}
    return dict(row)

async def get_prestige_mult(guild_id: int, user_id: int) -> float:
    p = await get_prestige(guild_id, user_id)
    return 1.0 + (p["prestige_level"] * 0.05)

# ── Transaction log ────────────────────────────────────────────────

async def log_txn(guild_id: int, user_id: int, amount: int, txn_type: str, note: str = ""):
    await pool.execute(
        "INSERT INTO txn_log (guild_id, user_id, amount, type, note) VALUES ($1,$2,$3,$4,$5)",
        guild_id, user_id, amount, txn_type, note
    )
    # Prune old entries (keep 200 per user)
    await pool.execute(
        """DELETE FROM txn_log WHERE id IN (
            SELECT id FROM txn_log WHERE guild_id=$1 AND user_id=$2
            ORDER BY created_at DESC OFFSET 200
        )""",
        guild_id, user_id
    )

# ── Server config ──────────────────────────────────────────────────

async def get_server_config(guild_id: int) -> dict:
    row = await pool.fetchrow(
        "SELECT * FROM server_config WHERE guild_id=$1", guild_id
    )
    if not row:
        return {"rob_enabled": True, "tax_rate": 0.02,
                "drop_rate_mult": 1.0, "economy_channel": None}
    return dict(row)

# ── Streak helpers ─────────────────────────────────────────────────

async def get_streak(guild_id: int, user_id: int) -> dict:
    row = await pool.fetchrow(
        "SELECT * FROM streaks WHERE guild_id=$1 AND user_id=$2", guild_id, user_id
    )
    if not row:
        return {"daily_streak": 0, "last_daily": None, "longest_streak": 0}
    return dict(row)

async def update_streak(guild_id: int, user_id: int, new_streak: int, last_daily):
    await pool.execute(
        """INSERT INTO streaks (guild_id, user_id, daily_streak, last_daily, longest_streak)
           VALUES ($1,$2,$3,$4,$3)
           ON CONFLICT (guild_id, user_id) DO UPDATE SET
               daily_streak=$3, last_daily=$4,
               longest_streak=GREATEST(streaks.longest_streak, $3)""",
        guild_id, user_id, new_streak, last_daily
    )

# ── Leaderboard ────────────────────────────────────────────────────

async def get_leaderboard(guild_id: int, sort_by: str = "net_worth", limit: int = 10) -> list[dict]:
    col = sort_by if sort_by in ("wallet", "bank", "net_worth", "gems") else "net_worth"
    rows = await pool.fetch(
        f"SELECT user_id, wallet, bank, net_worth, gems FROM economy "
        f"WHERE guild_id=$1 ORDER BY {col} DESC LIMIT $2",
        guild_id, limit
    )
    return [dict(r) for r in rows]
