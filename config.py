import os
from dotenv import load_dotenv
load_dotenv()

TOKEN        = os.getenv("DISCORD_TOKEN", "")
DATABASE_URL = os.getenv("DATABASE_URL", "")
ENV          = os.getenv("ENVIRONMENT", "development")

# ── Economy constants ──────────────────────────────────────────────
WORK_CD      = 3600          # 1 hour
DAILY_CD     = 86400         # 24 hours
BEG_CD       = 30
SEARCH_CD    = 60
CRIME_CD     = 1800          # 30 min
WEEKLY_CD    = 604800        # 7 days
ROB_CD_WIN   = 3600
ROB_CD_FAIL  = 2700          # 45 min

ROB_MIN_WALLET = 10_000      # attacker needs this to rob
DEPOSIT_TAX    = 0.02        # 2% bank deposit tax
BANK_START_MAX = 50_000      # starting bank cap
PASSIVE_TOGGLE_CD = 1800     # 30min cooldown after leaving passive

# ── Prestige ───────────────────────────────────────────────────────
PRESTIGE_MULT_PER_STAR = 0.05   # +5% income per prestige star

# ── Market ─────────────────────────────────────────────────────────
MARKET_LISTING_FEE     = 500
MARKET_SALE_TAX        = 0.05   # 5%
MARKET_EXPIRY_DAYS     = 7
MARKET_CODE_CHARS      = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

# ── Anti-exploit ───────────────────────────────────────────────────
PAY_RATE_LIMIT         = 3      # per hour
MIN_ACCOUNT_AGE_DAYS   = 7      # to receive /pay or /give

# ── Gambling ───────────────────────────────────────────────────────
BJ_MIN_BET    = 100
SLOTS_MIN_BET = 50
CF_MIN_BET    = 100
CF_HOUSE_CUT  = 0.05

# ── Footer ─────────────────────────────────────────────────────────
BOT_NAME   = "EcoBot"
FOOTER_TXT = f"{BOT_NAME} • /help for commands"
INVITE_URL = "https://discord.gg/your_support_server"   # fill in
