"""
Polybot Paper Trader - Trade Tracker
Checks resolved markets and updates the spreadsheet with final P&L.
Run this periodically or on-demand to settle completed trades.
"""

import asyncio
import aiohttp
import logging
from datetime import datetime, timezone

import config
import ledger
import scanner

logger = logging.getLogger("polybot.tracker")


async def check_market_resolution(session, condition_id):
    """
    Check if a market has resolved and what the outcome was.
    Returns (is_resolved, winning_outcome) or (False, None).
    """
    url = f"{config.GAMMA_API}/markets/{condition_id}"
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status != 200:
                # Try alternate endpoint
                url2 = f"{config.GAMMA_API}/markets"
                params = {"condition_id": condition_id}
                async with session.get(url2, params=params, timeout=aiohttp.ClientTimeout(total=15)) as resp2:
                    if resp2.status != 200:
                        return False, None
                    markets = await resp2.json()
                    if not markets:
                        return False, None
                    market = markets[0] if isinstance(markets, list) else markets
            else:
                market = await resp.json()

        # Check resolution status
        resolved = market.get("resolved", False)
        closed = market.get("closed", False)
        end_date = scanner.parse_end_time(market)

        if not resolved and not closed:
            # Check if end time has passed (market should be resolved)
            if end_date:
                now = datetime.now(timezone.utc)
                if (now - end_date).total_seconds() > 300:  # 5 min past end
                    # Market should be resolved, check prices
                    prices = market.get("outcomePrices")
                    if prices:
                        if isinstance(prices, str):
                            import json
                            prices = json.loads(prices)
                        if len(prices) >= 2:
                            yes_p = float(prices[0])
                            no_p = float(prices[1])
                            # If one side is ~1.0, it resolved
                            if yes_p >= 0.95:
                                return True, "YES"
                            elif no_p >= 0.95:
                                return True, "NO"
            return False, None

        # Market is resolved - determine winner
        winner = market.get("winner") or market.get("resolved_to")
        if winner:
            return True, winner.upper()

        # Check final prices
        prices = market.get("outcomePrices")
        if prices:
            if isinstance(prices, str):
                import json
                prices = json.loads(prices)
            if len(prices) >= 2:
                yes_p = float(prices[0])
                no_p = float(prices[1])
                if yes_p >= 0.95:
                    return True, "YES"
                elif no_p >= 0.95:
                    return True, "NO"

        return resolved or closed, None

    except Exception as e:
        logger.error(f"Error checking resolution for {condition_id}: {e}")
        return False, None


async def resolve_open_trades():
    """Check all open trades and resolve any that have completed."""
    open_trades = ledger.get_open_trades()
    if not open_trades:
        print("No open trades to resolve.")
        return

    print(f"Checking {len(open_trades)} open trade(s)...\n")
    resolved_count = 0

    async with aiohttp.ClientSession() as session:
        for trade in open_trades:
            cid = trade["condition_id"]
            is_resolved, winner = await check_market_resolution(session, cid)

            if is_resolved:
                if winner and trade["side"] == winner:
                    # Won: payout is $1.00 per share
                    resolution_price = 1.0
                    result = "WIN"
                elif winner:
                    # Lost: payout is $0.00
                    resolution_price = 0.0
                    result = "LOSS"
                else:
                    # Resolved but can't determine winner, skip
                    logger.warning(f"Trade #{trade['trade_id']}: resolved but winner unknown")
                    continue

                ledger.resolve_trade(trade["trade_id"], resolution_price)
                payout = resolution_price * trade["shares"]
                gross_pl = payout - trade["cost"]
                total_cost = trade.get("total_cost") or trade["cost"]
                net_pl = payout - total_cost

                print(
                    f"  Trade #{trade['trade_id']}: {result} | "
                    f"{trade['market']} | {trade['side']} @ ${trade['entry_price']:.4f} | "
                    f"Gross: ${gross_pl:+.4f} | Net: ${net_pl:+.4f}"
                )
                resolved_count += 1
            else:
                # Update current price if possible
                token_id = trade["token_id"]
                if token_id:
                    try:
                        url = f"{config.CLOB_API}/midpoint"
                        params = {"token_id": token_id}
                        async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                            if resp.status == 200:
                                data = await resp.json()
                                mid = data.get("mid")
                                if mid:
                                    ledger.update_trade_price(trade["trade_id"], float(mid))
                    except Exception:
                        pass

                print(f"  Trade #{trade['trade_id']}: OPEN | {trade['market']}")

    print(f"\nResolved {resolved_count} trade(s).")
    ledger.print_summary()


async def track_loop(interval=60):
    """Continuously check for resolutions."""
    logger.info(f"Starting tracker (interval: {interval}s)")
    while True:
        await resolve_open_trades()
        await asyncio.sleep(interval)


if __name__ == "__main__":
    logging.basicConfig(
        level=getattr(logging, config.LOG_LEVEL),
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s"
    )

    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "--loop":
        interval = int(sys.argv[2]) if len(sys.argv) > 2 else 60
        print(f"Tracker running in loop mode (every {interval}s)")
        print("Press Ctrl+C to stop\n")
        try:
            asyncio.run(track_loop(interval))
        except KeyboardInterrupt:
            print("\nTracker stopped.")
    else:
        print("Polybot Tracker - Resolving open trades...\n")
        asyncio.run(resolve_open_trades())
