"""
Polybot Paper Trader - Spreadsheet Manager
Creates and manages the paper trading ledger in xlsx format.
"""

import os
from datetime import datetime
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side, numbers
from openpyxl.utils import get_column_letter
import config


def create_workbook():
    """Create a new trades workbook with formatted headers."""
    wb = Workbook()

    # --- Trades sheet ---
    ws = wb.active
    ws.title = "Trades"

    headers = [
        "Trade ID", "Timestamp", "Market", "Condition ID", "Token ID",
        "Side", "Entry Price", "Shares", "Cost", "Taker Fee",
        "Gas Fee", "Total Cost", "Current Price", "Resolution",
        "Payout", "Gross P&L", "Net P&L", "Status"
    ]

    header_font = Font(name="Arial", bold=True, color="FFFFFF", size=11)
    header_fill = PatternFill("solid", fgColor="2F5496")
    header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin_border = Border(
        bottom=Side(style="thin", color="2F5496")
    )

    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        cell.border = thin_border

    col_widths = {
        "A": 10, "B": 20, "C": 40, "D": 18, "E": 18,
        "F": 8, "G": 12, "H": 10, "I": 12, "J": 12,
        "K": 10, "L": 12, "M": 13, "N": 12,
        "O": 12, "P": 12, "Q": 12, "R": 12
    }
    for col_letter, width in col_widths.items():
        ws.column_dimensions[col_letter].width = width

    ws.auto_filter.ref = "A1:R1"
    ws.freeze_panes = "A2"

    # --- Summary sheet ---
    summary = wb.create_sheet("Summary")
    summary_headers = [
        ("A1", "Metric"), ("B1", "Value")
    ]
    for cell_ref, val in summary_headers:
        cell = summary[cell_ref]
        cell.value = val
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align

    metrics = [
        ("A2", "Starting Bankroll"),
        ("A3", "Total Trades"),
        ("A4", "Open Trades"),
        ("A5", "Resolved Trades"),
        ("A6", "Wins"),
        ("A7", "Losses"),
        ("A8", "Win Rate"),
        ("A9", "Total Cost (before fees)"),
        ("A10", "Total Fees"),
        ("A11", "Total Cost (after fees)"),
        ("A12", "Total Payout"),
        ("A13", "Realized Gross P&L"),
        ("A14", "Realized Net P&L"),
        ("A15", "Unrealized P&L"),
        ("A16", "Net P&L"),
        ("A17", "ROI"),
        ("A18", "Current Bankroll"),
        ("A19", "Taker Fee Rate"),
        ("A20", "Gas Fee Per Trade"),
        ("A21", "Break-Even Spread"),
    ]
    metric_font = Font(name="Arial", size=11)
    for cell_ref, label in metrics:
        cell = summary[cell_ref]
        cell.value = label
        cell.font = Font(name="Arial", size=11, bold=True)

    summary["B2"] = config.SIMULATED_BANKROLL
    summary["B2"].number_format = '$#,##0.00'

    # Formulas referencing the Trades sheet (Status is now col R)
    summary["B3"] = '=COUNTA(Trades!A:A)-1'
    summary["B4"] = '=COUNTIF(Trades!R:R,"open")'
    summary["B5"] = '=COUNTIF(Trades!R:R,"resolved")'
    summary["B6"] = '=COUNTIFS(Trades!R:R,"resolved",Trades!Q:Q,">"&0)'
    summary["B7"] = '=COUNTIFS(Trades!R:R,"resolved",Trades!Q:Q,"<="&0)'
    summary["B8"] = '=IF(B5>0,B6/B5,0)'
    summary["B8"].number_format = '0.0%'
    # Total cost before fees (col I)
    summary["B9"] = '=SUMIF(Trades!R:R,"<>",Trades!I:I)'
    summary["B9"].number_format = '$#,##0.00'
    # Total fees (col J taker + col K gas)
    summary["B10"] = '=SUMIF(Trades!R:R,"<>",Trades!J:J)+SUMIF(Trades!R:R,"<>",Trades!K:K)'
    summary["B10"].number_format = '$#,##0.00'
    # Total cost after fees (col L)
    summary["B11"] = '=SUMIF(Trades!R:R,"<>",Trades!L:L)'
    summary["B11"].number_format = '$#,##0.00'
    # Total payout (col O)
    summary["B12"] = '=SUMIF(Trades!R:R,"resolved",Trades!O:O)'
    summary["B12"].number_format = '$#,##0.00'
    # Realized gross P&L (col P)
    summary["B13"] = '=SUMIF(Trades!R:R,"resolved",Trades!P:P)'
    summary["B13"].number_format = '$#,##0.00;($#,##0.00);"-"'
    # Realized net P&L (col Q)
    summary["B14"] = '=SUMIF(Trades!R:R,"resolved",Trades!Q:Q)'
    summary["B14"].number_format = '$#,##0.00;($#,##0.00);"-"'
    # Unrealized P&L (open trades, current price vs entry price, minus fees)
    summary["B15"] = '=SUMPRODUCT((Trades!R2:R1000="open")*((Trades!M2:M1000-Trades!G2:G1000)*Trades!H2:H1000-Trades!J2:J1000-Trades!K2:K1000))'
    summary["B15"].number_format = '$#,##0.00;($#,##0.00);"-"'
    summary["B16"] = '=B14+B15'
    summary["B16"].number_format = '$#,##0.00;($#,##0.00);"-"'
    summary["B17"] = '=IF(B2>0,B16/B2,0)'
    summary["B17"].number_format = '0.00%'
    summary["B18"] = '=B2+B16'
    summary["B18"].number_format = '$#,##0.00'

    # Fee settings (for reference)
    summary["B19"] = "Curve-based (see config)"
    summary["B19"].font = Font(name="Arial", size=10, italic=True)
    summary["B20"] = config.GAS_FEE_PER_TRADE
    summary["B20"].number_format = '$#,##0.00'
    # Break-even: at p=0.98, fee ≈ $0.0000, so spread only needs to cover gas
    summary["B21"] = f'=B20/{config.BET_SIZE}'
    summary["B21"].number_format = '0.00%'

    # Highlight the break-even cell
    summary["B21"].font = Font(name="Arial", size=11, bold=True, color="FF0000")
    summary["A21"].font = Font(name="Arial", size=11, bold=True, color="FF0000")

    summary.column_dimensions["A"].width = 22
    summary.column_dimensions["B"].width = 18

    wb.save(config.TRADES_FILE)
    return wb


def get_workbook():
    """Load existing workbook or create a new one."""
    if os.path.exists(config.TRADES_FILE):
        return load_workbook(config.TRADES_FILE)
    return create_workbook()


def get_next_trade_id(ws):
    """Get the next sequential trade ID."""
    max_row = ws.max_row
    if max_row <= 1:
        return 1
    last_id = ws.cell(row=max_row, column=1).value
    if last_id is None:
        return 1
    return int(last_id) + 1


def calculate_taker_fee(price, shares):
    """Calculate taker fee using Polymarket's actual fee curve.
    fee = C * feeRate * (p * (1-p))^exponent
    """
    if config.USE_REAL_FEE_CURVE:
        fee = shares * config.FEE_RATE * (price * (1 - price)) ** config.FEE_EXPONENT
        return round(fee, 4)
    return 0.0


def log_trade(market_name, condition_id, token_id, side, entry_price, shares):
    """Log a new paper trade to the spreadsheet with fee estimates."""
    wb = get_workbook()
    ws = wb["Trades"]

    trade_id = get_next_trade_id(ws)
    cost = round(entry_price * shares, 4)
    taker_fee = calculate_taker_fee(entry_price, shares)
    gas_fee = config.GAS_FEE_PER_TRADE
    total_cost = round(cost + taker_fee + gas_fee, 4)
    row = ws.max_row + 1

    data_font = Font(name="Arial", size=10)
    money_fmt = '$#,##0.0000'
    price_fmt = '0.0000'

    # Columns: A-R
    # A: Trade ID, B: Timestamp, C: Market, D: Condition ID, E: Token ID,
    # F: Side, G: Entry Price, H: Shares, I: Cost, J: Taker Fee,
    # K: Gas Fee, L: Total Cost, M: Current Price, N: Resolution,
    # O: Payout, P: Gross P&L, Q: Net P&L, R: Status
    values = [
        (trade_id, None),
        (datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"), None),
        (market_name, None),
        (condition_id, None),
        (token_id, None),
        (side, None),
        (entry_price, price_fmt),
        (shares, '0.00'),
        (cost, money_fmt),
        (taker_fee, money_fmt),
        (gas_fee, money_fmt),
        (total_cost, money_fmt),
        (None, price_fmt),       # Current Price - updated by tracker
        (None, None),            # Resolution
        (None, money_fmt),       # Payout
        (None, money_fmt),       # Gross P&L
        (None, money_fmt),       # Net P&L
        ("open", None),          # Status
    ]

    for col, (val, fmt) in enumerate(values, 1):
        cell = ws.cell(row=row, column=col, value=val)
        cell.font = data_font
        if fmt:
            cell.number_format = fmt

    # Gross P&L formula (col P): =IF(R{row}="resolved", O{row}-I{row}, "")
    gross_pl = ws.cell(row=row, column=16)
    gross_pl.value = f'=IF(R{row}="resolved",O{row}-I{row},"")'
    gross_pl.number_format = '$#,##0.0000;($#,##0.0000);"-"'

    # Net P&L formula (col Q): =IF(R{row}="resolved", O{row}-L{row}, "")
    net_pl = ws.cell(row=row, column=17)
    net_pl.value = f'=IF(R{row}="resolved",O{row}-L{row},"")'
    net_pl.number_format = '$#,##0.0000;($#,##0.0000);"-"'

    wb.save(config.TRADES_FILE)
    return trade_id


def update_trade_price(trade_id, current_price):
    """Update the current price for an open trade."""
    wb = get_workbook()
    ws = wb["Trades"]

    for row in range(2, ws.max_row + 1):
        if ws.cell(row=row, column=1).value == trade_id:
            ws.cell(row=row, column=13, value=current_price)  # Col M
            wb.save(config.TRADES_FILE)
            return True
    return False


def resolve_trade(trade_id, resolution_price):
    """Resolve a trade: set final price, payout, and status."""
    wb = get_workbook()
    ws = wb["Trades"]

    for row in range(2, ws.max_row + 1):
        if ws.cell(row=row, column=1).value == trade_id:
            shares = ws.cell(row=row, column=8).value   # Col H
            payout = round(resolution_price * shares, 4)

            ws.cell(row=row, column=13, value=resolution_price)  # Col M: Current Price
            ws.cell(row=row, column=14, value=resolution_price)  # Col N: Resolution
            ws.cell(row=row, column=15, value=payout)            # Col O: Payout
            ws.cell(row=row, column=18, value="resolved")        # Col R: Status
            wb.save(config.TRADES_FILE)
            return True
    return False


def get_open_trades():
    """Return list of open trades as dicts."""
    wb = get_workbook()
    ws = wb["Trades"]
    trades = []

    for row in range(2, ws.max_row + 1):
        if ws.cell(row=row, column=18).value == "open":  # Col R: Status
            trades.append({
                "trade_id": ws.cell(row=row, column=1).value,
                "market": ws.cell(row=row, column=3).value,
                "condition_id": ws.cell(row=row, column=4).value,
                "token_id": ws.cell(row=row, column=5).value,
                "side": ws.cell(row=row, column=6).value,
                "entry_price": ws.cell(row=row, column=7).value,
                "shares": ws.cell(row=row, column=8).value,
                "cost": ws.cell(row=row, column=9).value,
                "total_cost": ws.cell(row=row, column=12).value,  # Col L: Total Cost (with fees)
            })
    return trades


def get_balance():
    """Calculate remaining bankroll using total cost (including fees) and resolved payouts."""
    wb = get_workbook()
    ws = wb["Trades"]

    total_cost = 0.0
    total_payout = 0.0

    for row in range(2, ws.max_row + 1):
        if ws.cell(row=row, column=1).value is None:
            break
        cost = ws.cell(row=row, column=12).value or 0  # Col L: Total Cost (with fees)
        total_cost += cost
        status = ws.cell(row=row, column=18).value      # Col R: Status
        if status == "resolved":
            payout = ws.cell(row=row, column=15).value or 0  # Col O: Payout
            total_payout += payout

    return config.SIMULATED_BANKROLL - total_cost + total_payout


def print_summary():
    """Print a text summary of the current state."""
    wb = get_workbook()
    ws = wb["Trades"]

    total = resolved = wins = 0
    total_cost = total_fees = total_payout = 0.0

    for row in range(2, ws.max_row + 1):
        if ws.cell(row=row, column=1).value is None:
            break
        total += 1
        status = ws.cell(row=row, column=18).value   # Col R
        cost = ws.cell(row=row, column=9).value or 0  # Col I: raw cost
        taker = ws.cell(row=row, column=10).value or 0  # Col J
        gas = ws.cell(row=row, column=11).value or 0    # Col K
        total_cost += cost
        total_fees += taker + gas

        if status == "resolved":
            resolved += 1
            payout = ws.cell(row=row, column=15).value or 0  # Col O
            total_payout += payout
            total_with_fees = ws.cell(row=row, column=12).value or 0  # Col L
            if payout > total_with_fees:
                wins += 1

    gross_pl = total_payout - total_cost if resolved > 0 else 0
    net_pl = total_payout - total_cost - total_fees if resolved > 0 else 0
    open_trades = total - resolved
    win_rate = (wins / resolved * 100) if resolved > 0 else 0
    # At p=0.98, fee per share is basically 0, so break-even is just gas
    breakeven_gas = config.GAS_FEE_PER_TRADE / config.BET_SIZE

    print("\n" + "=" * 50)
    print("  POLYBOT PAPER TRADER - SUMMARY")
    print("=" * 50)
    print(f"  Bankroll:       ${config.SIMULATED_BANKROLL:,.2f}")
    print(f"  Total Trades:   {total}")
    print(f"  Open:           {open_trades}")
    print(f"  Resolved:       {resolved}")
    print(f"  Wins (net):     {wins}  ({win_rate:.1f}%)")
    print(f"  Total Cost:     ${total_cost:,.4f}")
    print(f"  Total Fees:     ${total_fees:,.4f}")
    print(f"  Total Payout:   ${total_payout:,.4f}")
    print(f"  Gross P&L:      ${gross_pl:,.4f}")
    print(f"  Net P&L:        ${net_pl:,.4f}")
    print(f"  Fee model:      Curve-based (near $0 at extremes)")
    print(f"  Break-even:     {breakeven_gas:.1%} spread (gas only)")
    print("=" * 50 + "\n")


if __name__ == "__main__":
    if not os.path.exists(config.TRADES_FILE):
        print("Creating new trades workbook...")
        create_workbook()
        print(f"Created {config.TRADES_FILE}")
    else:
        print_summary()
