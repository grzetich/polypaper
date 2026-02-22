"""
Polybot Paper Trader - Market Scanner
Queries the Polymarket Gamma API for active 15-minute markets
(Bitcoin/Ethereum Up or Down) that are about to expire.

No authentication required. Read-only public data.
"""

import asyncio
import aiohttp
import logging
from datetime import datetime, timezone
import config

logger = logging.getLogger("polybot.scanner")


async def search_markets(session, query, closed=False):
    """Search Gamma API for markets matching a query."""
    url = f"{config.GAMMA_API}/markets"
    params = {
        "closed": str(closed).lower(),
        "limit": 50,
    }
    try:
        async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status != 200:
                logger.error(f"Gamma API returned {resp.status}")
                return []
            markets = await resp.json()
            # Filter by keywords in question
            filtered = []
            for m in markets:
                q = (m.get("question") or "").lower()
                if any(kw.lower() in q for kw in config.MARKET_KEYWORDS):
                    filtered.append(m)
            return filtered
    except Exception as e:
        logger.error(f"Error searching markets: {e}")
        return []


async def get_market_by_condition(session, condition_id):
    """Fetch a specific market by condition ID."""
    url = f"{config.GAMMA_API}/markets/{condition_id}"
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status == 200:
                return await resp.json()
    except Exception as e:
        logger.error(f"Error fetching market {condition_id}: {e}")
    return None


def parse_end_time(market):
    """Extract end time from market data. Returns datetime or None."""
    end_str = market.get("endDate") or market.get("end_date_iso")
    if not end_str:
        return None
    try:
        # Handle various ISO formats
        end_str = end_str.replace("Z", "+00:00")
        return datetime.fromisoformat(end_str)
    except (ValueError, TypeError):
        return None


def time_remaining_seconds(market):
    """Seconds until market closes. Negative means already closed."""
    end_time = parse_end_time(market)
    if end_time is None:
        return None
    now = datetime.now(timezone.utc)
    delta = (end_time - now).total_seconds()
    return delta


async def find_expiring_markets(session):
    """
    Find markets expiring within the configured time window.
    Returns list of dicts with market info and token IDs.
    """
    markets = await search_markets(session, "Bitcoin")
    markets += await search_markets(session, "Ethereum")

    # Deduplicate by condition_id
    seen = set()
    unique = []
    for m in markets:
        cid = m.get("conditionId") or m.get("condition_id")
        if cid and cid not in seen:
            seen.add(cid)
            unique.append(m)

    expiring = []
    for m in unique:
        remaining = time_remaining_seconds(m)
        if remaining is None:
            continue
        if config.MIN_TIME_REMAINING_SECONDS <= remaining <= config.MAX_TIME_REMAINING_SECONDS:
            tokens = m.get("tokens") or m.get("clobTokenIds") or []
            condition_id = m.get("conditionId") or m.get("condition_id")

            # Parse token IDs - could be list of dicts or list of strings
            yes_token = None
            no_token = None
            if tokens:
                if isinstance(tokens[0], dict):
                    for t in tokens:
                        outcome = t.get("outcome", "").upper()
                        if outcome == "YES":
                            yes_token = t.get("token_id")
                        elif outcome == "NO":
                            no_token = t.get("token_id")
                elif isinstance(tokens[0], str) and len(tokens) >= 2:
                    yes_token = tokens[0]
                    no_token = tokens[1]

            # Get current prices
            yes_price = None
            no_price = None
            prices = m.get("outcomePrices")
            if prices:
                if isinstance(prices, str):
                    import json
                    try:
                        prices = json.loads(prices)
                    except json.JSONDecodeError:
                        prices = []
                if len(prices) >= 2:
                    yes_price = float(prices[0])
                    no_price = float(prices[1])

            expiring.append({
                "question": m.get("question", "Unknown"),
                "condition_id": condition_id,
                "yes_token": yes_token,
                "no_token": no_token,
                "yes_price": yes_price,
                "no_price": no_price,
                "end_time": parse_end_time(m),
                "remaining_seconds": remaining,
                "volume": m.get("volume") or m.get("volumeNum") or 0,
            })

    expiring.sort(key=lambda x: x["remaining_seconds"])
    return expiring


async def scan_once():
    """Run a single scan and print results."""
    async with aiohttp.ClientSession() as session:
        markets = await find_expiring_markets(session)
        if not markets:
            logger.info("No expiring markets found")
            return []

        logger.info(f"Found {len(markets)} expiring market(s):")
        for m in markets:
            remaining = m["remaining_seconds"]
            mins, secs = divmod(int(remaining), 60)
            logger.info(
                f"  {m['question']} | "
                f"YES: {m['yes_price']:.4f} NO: {m['no_price']:.4f} | "
                f"Expires in {mins}m {secs}s"
            )
        return markets


async def scan_loop():
    """Continuously scan for expiring markets."""
    logger.info(f"Starting scanner (interval: {config.SCAN_INTERVAL}s)")
    logger.info(f"Keywords: {config.MARKET_KEYWORDS}")
    logger.info(f"Time window: {config.MIN_TIME_REMAINING_SECONDS}-{config.MAX_TIME_REMAINING_SECONDS}s")

    while True:
        try:
            markets = await scan_once()
            for m in markets:
                print(
                    f"[{datetime.now().strftime('%H:%M:%S')}] "
                    f"{m['question']} | "
                    f"YES={m['yes_price']:.4f} NO={m['no_price']:.4f} | "
                    f"{m['remaining_seconds']:.0f}s left"
                )
        except Exception as e:
            logger.error(f"Scan error: {e}")

        await asyncio.sleep(config.SCAN_INTERVAL)


if __name__ == "__main__":
    logging.basicConfig(
        level=getattr(logging, config.LOG_LEVEL),
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s"
    )
    print("Polybot Scanner - Watching for expiring markets...")
    print(f"Keywords: {config.MARKET_KEYWORDS}")
    print(f"Press Ctrl+C to stop\n")
    try:
        asyncio.run(scan_loop())
    except KeyboardInterrupt:
        print("\nScanner stopped.")
