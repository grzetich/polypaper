"""
Polybot Paper Trader - Sniper
Connects to Polymarket WebSocket to monitor order books in real-time.
When a near-expiry market has mispriced shares, logs a paper trade.

This is DRY_RUN only. No real orders are ever placed.
No wallet, no private keys, no authentication needed.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone

import aiohttp
import websockets

import config
import ledger
import scanner

logger = logging.getLogger("polybot.sniper")

# Track active subscriptions and state
active_markets = {}  # condition_id -> market info
subscribed_tokens = set()


async def get_best_ask(session, token_id):
    """Get best ask price from CLOB REST API as fallback."""
    url = f"{config.CLOB_API}/book"
    params = {"token_id": token_id}
    try:
        async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status == 200:
                data = await resp.json()
                asks = data.get("asks", [])
                if asks:
                    return float(asks[0]["price"])
    except Exception as e:
        logger.debug(f"Error fetching book for {token_id}: {e}")
    return None


async def get_midpoint(session, token_id):
    """Get midpoint price from CLOB API."""
    url = f"{config.CLOB_API}/midpoint"
    params = {"token_id": token_id}
    try:
        async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status == 200:
                data = await resp.json()
                mid = data.get("mid")
                if mid:
                    return float(mid)
    except Exception as e:
        logger.debug(f"Error fetching midpoint for {token_id}: {e}")
    return None


def evaluate_opportunity(market):
    """
    Check if a market presents a paper trading opportunity.
    Returns (should_trade, side, token_id, price) or (False, ...).
    """
    yes_price = market.get("yes_price")
    no_price = market.get("no_price")
    remaining = market.get("remaining_seconds", 999)

    if yes_price is None or no_price is None:
        return False, None, None, None

    # Determine which side is "winning" (higher probability)
    if yes_price > config.MIN_WINNING_PRICE and yes_price >= no_price:
        winning_side = "YES"
        winning_price = yes_price
        winning_token = market.get("yes_token")
    elif no_price > config.MIN_WINNING_PRICE and no_price > yes_price:
        winning_side = "NO"
        winning_price = no_price
        winning_token = market.get("no_token")
    else:
        return False, None, None, None

    # The arbitrage: winning side is cheap enough to buy
    if winning_price <= config.ENTRY_THRESHOLD:
        # Price is at or below threshold, there's a gap to exploit
        logger.info(
            f"OPPORTUNITY: {market['question']} | "
            f"{winning_side} @ {winning_price:.4f} | "
            f"{remaining:.0f}s remaining"
        )
        return True, winning_side, winning_token, winning_price

    return False, None, None, None


async def paper_trade(market, side, token_id, price):
    """Log a paper trade to the spreadsheet. Returns None if out of money."""
    balance = ledger.get_balance()
    if balance < config.BET_SIZE:
        logger.warning(
            f"BANKROLL DEPLETED: ${balance:.2f} remaining, "
            f"need ${config.BET_SIZE:.2f} per trade. Stopping."
        )
        print(
            f"\n  *** OUT OF MONEY ***\n"
            f"  Balance: ${balance:.2f}\n"
            f"  Bet size: ${config.BET_SIZE:.2f}\n"
            f"  Bot will stop trading until resolved trades return funds.\n"
        )
        return None

    shares = config.BET_SIZE / price
    trade_id = ledger.log_trade(
        market_name=market["question"],
        condition_id=market["condition_id"],
        token_id=token_id,
        side=side,
        entry_price=price,
        shares=round(shares, 4),
    )

    cost = round(price * shares, 4)
    taker_fee = round(cost * config.TAKER_FEE_PCT, 4)
    gas_fee = config.GAS_FEE_PER_TRADE
    total_cost = round(cost + taker_fee + gas_fee, 4)
    potential_payout = round(1.0 * shares, 4)
    gross_profit = round(potential_payout - cost, 4)
    net_profit = round(potential_payout - total_cost, 4)

    msg = (
        f"\n{'='*60}\n"
        f"  PAPER TRADE #{trade_id}\n"
        f"  {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC\n"
        f"{'='*60}\n"
        f"  Market:    {market['question']}\n"
        f"  Side:      {side}\n"
        f"  Price:     ${price:.4f}\n"
        f"  Shares:    {shares:.4f}\n"
        f"  Cost:      ${cost:.4f}\n"
        f"  Fees:      ${taker_fee:.4f} taker + ${gas_fee:.4f} gas = ${taker_fee + gas_fee:.4f}\n"
        f"  Total:     ${total_cost:.4f}\n"
        f"  If wins:   ${potential_payout:.4f} (gross: ${gross_profit:+.4f}, net: ${net_profit:+.4f})\n"
        f"  Balance:   ${ledger.get_balance():.2f}\n"
        f"{'='*60}\n"
    )
    print(msg)
    logger.info(f"Paper trade #{trade_id}: {side} {market['question']} @ {price:.4f}")
    return trade_id


async def monitor_with_polling(session):
    """
    Main monitoring loop using REST API polling.
    Simpler and more reliable than WebSocket for paper trading.
    """
    logger.info("Starting polling-based monitor...")
    traded_conditions = set()  # Don't trade the same market twice

    while True:
        try:
            expiring = await scanner.find_expiring_markets(session)

            for market in expiring:
                cid = market["condition_id"]
                if cid in traded_conditions:
                    continue

                # Try to get fresh prices from the order book
                if market.get("yes_token"):
                    fresh_ask = await get_best_ask(session, market["yes_token"])
                    if fresh_ask is not None:
                        market["yes_price"] = fresh_ask

                if market.get("no_token"):
                    fresh_ask = await get_best_ask(session, market["no_token"])
                    if fresh_ask is not None:
                        market["no_price"] = fresh_ask

                should_trade, side, token_id, price = evaluate_opportunity(market)

                if should_trade:
                    result = await paper_trade(market, side, token_id, price)
                    traded_conditions.add(cid)
                    if result is None:
                        # Out of money, keep loop alive but skip trading
                        logger.info("Paused trading (bankroll depleted). Waiting for resolutions.")
                else:
                    remaining = market["remaining_seconds"]
                    logger.debug(
                        f"No opportunity: {market['question']} | "
                        f"YES={market['yes_price']:.4f} NO={market['no_price']:.4f} | "
                        f"{remaining:.0f}s left"
                    )

            # Clean up old condition IDs (older than 5 minutes)
            if len(traded_conditions) > 100:
                traded_conditions.clear()

        except Exception as e:
            logger.error(f"Monitor error: {e}")

        await asyncio.sleep(5)  # Poll every 5 seconds for near-expiry markets


async def monitor_with_websocket():
    """
    WebSocket-based monitor for real-time price updates.
    Falls back to polling if WebSocket fails.
    """
    logger.info("Attempting WebSocket connection...")

    async with aiohttp.ClientSession() as session:
        try:
            async with websockets.connect(
                config.CLOB_WS,
                ping_interval=30,
                ping_timeout=10,
            ) as ws:
                logger.info("WebSocket connected")
                traded_conditions = set()

                # Start scanner task to find markets and subscribe
                async def subscription_manager():
                    while True:
                        try:
                            expiring = await scanner.find_expiring_markets(session)
                            for market in expiring:
                                cid = market["condition_id"]
                                if cid not in active_markets:
                                    active_markets[cid] = market
                                    # Subscribe to token price feeds
                                    for token_key in ["yes_token", "no_token"]:
                                        tid = market.get(token_key)
                                        if tid and tid not in subscribed_tokens:
                                            sub_msg = {
                                                "type": "market",
                                                "assets_ids": [tid],
                                            }
                                            await ws.send(json.dumps(sub_msg))
                                            subscribed_tokens.add(tid)
                                            logger.info(f"Subscribed to {token_key}: {tid[:16]}...")
                        except Exception as e:
                            logger.error(f"Subscription manager error: {e}")
                        await asyncio.sleep(config.SCAN_INTERVAL)

                # Start subscription manager in background
                sub_task = asyncio.create_task(subscription_manager())

                # Process incoming WebSocket messages
                async for message in ws:
                    try:
                        data = json.loads(message)
                        # Update prices in active_markets based on WS data
                        # Message format varies, handle gracefully
                        asset_id = data.get("asset_id")
                        price = data.get("price") or data.get("best_ask")

                        if asset_id and price:
                            price = float(price)
                            for cid, market in active_markets.items():
                                if market.get("yes_token") == asset_id:
                                    market["yes_price"] = price
                                elif market.get("no_token") == asset_id:
                                    market["no_price"] = price

                                if cid not in traded_conditions:
                                    should_trade, side, token_id, p = evaluate_opportunity(market)
                                    if should_trade:
                                        result = await paper_trade(market, side, token_id, p)
                                        traded_conditions.add(cid)
                                        if result is None:
                                            logger.info("Paused trading (bankroll depleted).")

                    except json.JSONDecodeError:
                        pass
                    except Exception as e:
                        logger.debug(f"WS message handling error: {e}")

                sub_task.cancel()

        except Exception as e:
            logger.warning(f"WebSocket failed ({e}), falling back to polling")
            await monitor_with_polling(session)


async def run():
    """Main entry point. Try WebSocket first, fall back to polling."""
    logger.info("Polybot Sniper starting...")
    logger.info(f"Entry threshold: ${config.ENTRY_THRESHOLD}")
    logger.info(f"Min winning price: ${config.MIN_WINNING_PRICE}")
    logger.info(f"Bet size: ${config.BET_SIZE}")
    logger.info(f"DRY RUN MODE - No real trades will be placed\n")

    # Ensure the spreadsheet exists
    ledger.get_workbook()

    # Try WebSocket, fall back to polling
    try:
        await monitor_with_websocket()
    except Exception as e:
        logger.warning(f"WebSocket monitor failed: {e}")
        logger.info("Switching to polling mode...")
        async with aiohttp.ClientSession() as session:
            await monitor_with_polling(session)


if __name__ == "__main__":
    logging.basicConfig(
        level=getattr(logging, config.LOG_LEVEL),
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(config.LOG_FILE),
        ]
    )

    print("""
    ╔══════════════════════════════════════════╗
    ║   POLYBOT PAPER TRADER - SNIPER MODE     ║
    ║   DRY RUN - No real trades placed        ║
    ╚══════════════════════════════════════════╝
    """)
    print(f"  Threshold:  Buy winning side at <= ${config.ENTRY_THRESHOLD}")
    print(f"  Bet size:   ${config.BET_SIZE} per trade")
    print(f"  Bankroll:   ${config.SIMULATED_BANKROLL}")
    print(f"  Trades log: {config.TRADES_FILE}")
    print(f"  Press Ctrl+C to stop\n")

    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        print("\nSniper stopped.")
        ledger.print_summary()
