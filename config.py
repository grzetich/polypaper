"""
Polybot Paper Trader - Configuration
"""

# Polymarket API endpoints (public, no auth required)
GAMMA_API = "https://gamma-api.polymarket.com"
CLOB_API = "https://clob.polymarket.com"
CLOB_WS = "wss://ws-subscriptions-clob.polymarket.com/ws/market"

# Scanner settings
MARKET_KEYWORDS = ["Bitcoin", "BTC", "Ethereum", "ETH"]
MAX_TIME_REMAINING_SECONDS = 60  # Only look at markets expiring within this window
MIN_TIME_REMAINING_SECONDS = 0

# Sniper settings
# With Polymarket's real fee curve, fees at p=0.98 are essentially $0.
# The fee formula punishes trades near 50/50, but rewards trading at extremes.
# This means the latency arbitrage strategy is MUCH more viable than flat 2% fees.
ENTRY_THRESHOLD = 0.98       # Max price to "buy" (fees are near-zero here)
MIN_WINNING_PRICE = 0.50     # Winning side must be above this to be "obvious"
SIMULATED_BANKROLL = 10.0    # Starting paper money
BET_SIZE = 1.0               # Dollars per paper trade

# Fees (Polymarket's actual fee curve for 15-min crypto markets)
# Formula: fee = C * 0.25 * (p * (1-p))^2
# At p=0.98: fee per share = 0.25 * (0.98 * 0.02)^2 = 0.0000001 (basically zero)
# At p=0.94: fee per share = 0.25 * (0.94 * 0.06)^2 = 0.0000794
# At p=0.90: fee per share = 0.25 * (0.90 * 0.10)^2 = 0.002025
# At p=0.50: fee per share = 0.25 * (0.50 * 0.50)^2 = 0.015625 (maximum)
# Fees are nearly zero at the extremes where this strategy trades!
USE_REAL_FEE_CURVE = True     # Use Polymarket's actual fee formula
FEE_RATE = 0.25               # Polymarket's feeRate parameter
FEE_EXPONENT = 2              # Polymarket's exponent parameter
GAS_FEE_PER_TRADE = 0.01     # Polygon gas (conservative estimate)

# Spreadsheet
TRADES_FILE = "trades.xlsx"

# Logging
LOG_FILE = "polybot.log"
LOG_LEVEL = "INFO"

# Scanner poll interval (seconds)
SCAN_INTERVAL = 30
