"""
Polybot Paper Trader - Main Runner
Runs the sniper and tracker concurrently.
This is the main entry point for the paper trading bot.
"""

import asyncio
import logging
import signal
import sys

import config
import ledger
import sniper
import tracker

logger = logging.getLogger("polybot")


async def main():
    """Run sniper and tracker concurrently."""
    # Create the spreadsheet if it doesn't exist
    ledger.get_workbook()

    print("""
    ╔══════════════════════════════════════════════╗
    ║   POLYBOT PAPER TRADER                       ║
    ║   Latency arbitrage on Polymarket            ║
    ║   DRY RUN - No real money involved           ║
    ╚══════════════════════════════════════════════╝
    """)
    print(f"  Strategy:   Buy winning side at <= ${config.ENTRY_THRESHOLD} near expiry")
    print(f"  Bet size:   ${config.BET_SIZE} per trade")
    print(f"  Bankroll:   ${config.SIMULATED_BANKROLL}")
    print(f"  Markets:    {', '.join(config.MARKET_KEYWORDS)}")
    print(f"  Trades log: {config.TRADES_FILE}")
    print(f"  Log file:   {config.LOG_FILE}")
    print()
    print("  Running sniper + tracker concurrently...")
    print("  Press Ctrl+C to stop\n")

    # Run sniper and tracker as concurrent tasks
    sniper_task = asyncio.create_task(sniper.run())
    tracker_task = asyncio.create_task(tracker.track_loop(interval=120))

    try:
        await asyncio.gather(sniper_task, tracker_task)
    except asyncio.CancelledError:
        pass


def shutdown(signum, frame):
    """Handle graceful shutdown."""
    print("\n\nShutting down...")
    ledger.print_summary()
    sys.exit(0)


if __name__ == "__main__":
    logging.basicConfig(
        level=getattr(logging, config.LOG_LEVEL),
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(config.LOG_FILE),
        ]
    )

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        shutdown(None, None)
