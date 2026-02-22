# Polybot Paper Trader

Paper trade Polymarket's 15-minute Bitcoin/Ethereum expiration markets without risking real money. The bot monitors markets approaching expiry, identifies mispriced shares (winning side available below $0.98-0.99), and logs simulated trades to a spreadsheet with full P&L tracking.

**No wallet. No private keys. No real money. No VPN needed.**

The bot only reads public market data from Polymarket's API, which is available globally without authentication.

---

## What It Does

The strategy is latency arbitrage on 15-minute expiration markets:

1. **Scanner** finds active BTC/ETH markets expiring within 60 seconds
2. **Sniper** monitors order book prices in real-time via WebSocket (falls back to REST polling)
3. When the winning side is available below $0.98, it logs a paper trade
4. **Tracker** checks resolved markets and calculates final P&L
5. Everything is written to `trades.xlsx` with formulas for summary stats

If the winning side of an expiring market is priced at $0.98 and resolves to $1.00, that is $0.02 profit per share. The bot tracks whether these opportunities actually exist and what the P&L would be over a week.

---

## VPS Setup (Hetzner, ~€4/month)

### 1. Create the Server

1. Sign up at [hetzner.com/cloud](https://www.hetzner.com/cloud/)
2. Create a new project, click **Add Server**
3. Settings:
   - **Location:** Helsinki or Falkenstein (EU, outside US)
   - **Image:** Ubuntu 24.04
   - **Type:** CX22 (2 vCPU, 4GB RAM) or even CX11 (cheapest)
   - **SSH Key:** Add your public key (recommended) or use a password
4. Click **Create & Buy Now**
5. Note the IP address

### 2. Connect via SSH

```bash
ssh root@YOUR_IP_ADDRESS
```

If you used a password instead of SSH key, enter it when prompted.

### 3. Set Up the Environment

```bash
# Update system
apt update && apt upgrade -y

# Install Python and tmux
apt install -y python3 python3-pip python3-venv tmux git

# Create a non-root user (optional but recommended)
adduser polybot
usermod -aG sudo polybot
su - polybot
```

### 4. Clone and Install

```bash
# Clone your repo
git clone https://github.com/grzetich/polybot.git
cd polybot

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 5. Configure (Optional)

Edit `config.py` to adjust settings:

```bash
nano config.py
```

Key settings to review:

- `ENTRY_THRESHOLD` - Max price to paper-buy (default: 0.98)
- `BET_SIZE` - Simulated dollars per trade (default: 10.0)
- `SIMULATED_BANKROLL` - Starting paper money (default: 1000.0)
- `MARKET_KEYWORDS` - Which markets to watch (default: BTC and ETH)
- `MAX_TIME_REMAINING_SECONDS` - How close to expiry to start watching (default: 60)

### 6. Run in tmux

tmux lets the bot keep running after you disconnect from SSH.

```bash
# Start a tmux session
tmux new -s polybot

# Activate the venv and run
source venv/bin/activate
python run.py
```

To detach from tmux (bot keeps running):
- Press `Ctrl+B`, then `D`

To reattach later:
```bash
tmux attach -t polybot
```

To check the log without reattaching:
```bash
tail -f ~/polybot/polybot.log
```

### 7. Download the Spreadsheet

From your local machine:

```bash
scp root@YOUR_IP_ADDRESS:~/polybot/trades.xlsx ./trades.xlsx
```

Or if you created the polybot user:

```bash
scp polybot@YOUR_IP_ADDRESS:~/polybot/trades.xlsx ./trades.xlsx
```

---

## Running Locally (Alternative)

If you'd rather run on your own machine:

```bash
git clone https://github.com/grzetich/polybot.git
cd polybot
python3 -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

**Note:** Your computer must stay awake. On Windows, set power settings to "Never sleep." On Mac, use `caffeinate -i python run.py`.

---

## Files

| File | Purpose |
|------|---------|
| `run.py` | Main entry point, runs sniper + tracker together |
| `sniper.py` | Monitors prices, logs paper trades when opportunities appear |
| `scanner.py` | Finds expiring 15-minute markets via Gamma API |
| `tracker.py` | Resolves completed trades, updates P&L |
| `ledger.py` | Spreadsheet manager, reads/writes trades.xlsx |
| `config.py` | All configurable settings |
| `trades.xlsx` | Auto-generated trade ledger (created on first run) |
| `polybot.log` | Runtime log file |

---

## Individual Scripts

You can also run components separately:

```bash
# Just scan for markets (no trading)
python scanner.py

# Just run the sniper
python sniper.py

# Resolve open trades once
python tracker.py

# Run tracker in a loop (check every 60s)
python tracker.py --loop 60

# View P&L summary
python ledger.py
```

---

## The Spreadsheet

`trades.xlsx` has two sheets:

**Trades sheet** - Every paper trade logged with:
- Trade ID, Timestamp, Market question
- Side (YES/NO), Entry price, Shares, Cost
- Current price (updated by tracker), Resolution price
- Payout, P&L (formula), Status (open/resolved)

**Summary sheet** - Auto-calculated via Excel formulas:
- Total trades, open/resolved counts
- Win rate, total cost, total payout
- Realized P&L, unrealized P&L, net P&L
- ROI percentage, current bankroll

---

## Do I Need a VPN?

**No.** Polymarket restricts US persons from *trading* (placing real orders). Reading public market data is available globally. This bot only reads data, it never touches the CLOB trading endpoints, never sends orders, and never needs a wallet or API keys.

The read-only endpoints used:
- `https://gamma-api.polymarket.com/markets` (market discovery)
- `https://clob.polymarket.com/book` (order book prices)
- `https://clob.polymarket.com/midpoint` (mid prices)
- `wss://ws-subscriptions-clob.polymarket.com/ws/market` (live price stream)

If you want extra peace of mind, pick a European VPS datacenter (Helsinki, Falkenstein, Amsterdam). Requests originate from the EU.

---

## After the Week

1. Download `trades.xlsx`
2. Open it in Excel or Google Sheets to review
3. Destroy the VPS (Hetzner bills hourly, so ~€1 for a week)
4. Decide if the strategy is worth pursuing with real money

---

## Troubleshooting

**"No expiring markets found"** - The 15-minute BTC/ETH markets may not be active 24/7. They tend to run during trading hours. Leave the bot running, it will catch them.

**WebSocket disconnects** - The bot automatically falls back to REST polling. You will see a log message about the fallback. Polling works fine for paper trading.

**Spreadsheet is locked** - Don't have the xlsx open in Excel while the bot is running. Close it first, or copy it before opening.

**Want to reset** - Delete `trades.xlsx` and the bot will create a fresh one on next run.
