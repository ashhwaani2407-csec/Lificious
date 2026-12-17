"""Pure FIFO lot matching, STCG/LTCG tax estimator, harvesting detector, and CSV export."""

from __future__ import annotations

import calendar
import csv
import io
from collections import defaultdict, deque
from datetime import date
from typing import Any


def _add_months_to_iso(start_iso: str, months: int) -> str:
    src = date.fromisoformat(start_iso)
    idx = src.month - 1 + months
    year = src.year + idx // 12
    month = idx % 12 + 1
    day = min(src.day, calendar.monthrange(year, month)[1])
    return date(year, month, day).isoformat()


def compute_fd_projection(
    principal: float,
    rate_pct: float,
    tenure_months: int,
    compounding: str = "quarterly",
    deposit_date: str | None = None,
    as_of_date: date | None = None,
) -> dict[str, Any]:
    """Compute Fixed Deposit returns using A = P * (1 + r/n)^(n*t)."""
    p = max(0.0, float(principal))
    r = max(0.0, float(rate_pct)) / 100.0
    comp_norm = (compounding or "quarterly").lower()
    n = 4 if comp_norm == "quarterly" else 1
    months = max(1, int(tenure_months))
    t_maturity = months / 12.0

    maturity_amount = round(p * ((1.0 + r / n) ** (n * t_maturity)), 2)
    maturity_interest = round(maturity_amount - p, 2)

    start_iso = deposit_date or date.today().isoformat()
    maturity_date = _add_months_to_iso(start_iso, months)
    ref_dt = as_of_date or date.today()
    elapsed_days = max(0, (ref_dt - date.fromisoformat(start_iso)).days)
    t_elapsed = min(t_maturity, elapsed_days / 365.0)
    accrued_amount = round(p * ((1.0 + r / n) ** (n * t_elapsed)), 2)
    accrued_interest = round(accrued_amount - p, 2)

    return {
        "principal": round(p, 2),
        "interest_rate_pct": round(float(rate_pct), 4),
        "tenure_months": months,
        "compounding": "quarterly" if n == 4 else "annually",
        "compounding_n": n,
        "deposit_date": start_iso,
        "maturity_date": maturity_date,
        "accrued_amount": accrued_amount,
        "accrued_interest": accrued_interest,
        "maturity_amount": maturity_amount,
        "maturity_interest": maturity_interest,
    }


def fiscal_year_bounds(fiscal_year: int, start_month: int) -> tuple[str, str]:
    """Return inclusive (start_date, end_date) ISO bounds for a fiscal year starting in start_month."""
    start_dt = date(fiscal_year, start_month, 1)
    if start_month == 1:
        end_dt = date(fiscal_year, 12, 31)
    else:
        # Day before next year's start_month
        from datetime import timedelta

        end_dt = date(fiscal_year + 1, start_month, 1) - timedelta(days=1)
    return start_dt.isoformat(), end_dt.isoformat()


def default_fiscal_year_for_date(d: date, start_month: int) -> int:
    """Return fiscal year label (start year) containing date d."""
    return d.year if d.month >= start_month else d.year - 1


def compute_portfolio_and_taxes(
    assets: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
    tax_rule_config: dict[str, Any],
    fiscal_year: int,
    as_of_date: date | None = None,
) -> dict[str, Any]:
    """Compute FIFO holdings, realized STCG/LTCG events, tax estimate, and harvesting alerts."""
    start_month = int(tax_rule_config.get("fiscal_year_start_month", 4))
    fy_start, fy_end = fiscal_year_bounds(fiscal_year, start_month)
    categories_cfg = tax_rule_config.get("categories") or {}
    dividend_rate = float(tax_rule_config.get("dividend_rate", 0.30))

    assets_by_id = {a["id"]: a for a in assets}
    tx_by_asset: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for tx in sorted(transactions, key=lambda x: (x["tx_date"], x["created_at"])):
        if tx["asset_id"] in assets_by_id:
            tx_by_asset[tx["asset_id"]].append(tx)

    holdings: list[dict[str, Any]] = []
    realized_events: list[dict[str, Any]] = []
    income_events: list[dict[str, Any]] = []
    harvesting_alerts: list[dict[str, Any]] = []

    for asset_id, asset in assets_by_id.items():
        lots: deque[dict[str, Any]] = deque()
        cat = asset.get("tax_category", "equity")
        cat_rule = categories_cfg.get(cat, {"ltcg_holding_days": 366, "stcg_rate": 0.20, "ltcg_rate": 0.125, "ltcg_exemption": 0.0})
        ltcg_days = int(cat_rule.get("ltcg_holding_days", 366))
        last_tx_price: float | None = None

        for tx in tx_by_asset.get(asset_id, []):
            tx_type = tx["tx_type"]
            qty = float(tx["quantity"])
            unit_price = float(tx["unit_price"])
            fees = float(tx.get("fees") or 0.0)
            tds = float(tx.get("tds_withheld") or 0.0)
            tx_date = tx["tx_date"]

            if tx_type == "buy" and qty > 0:
                last_tx_price = unit_price
                unit_cost = unit_price + (fees / qty)
                lots.append({"qty": qty, "unit_cost": unit_cost, "buy_date": tx_date})

            elif tx_type == "sell" and qty > 0:
                last_tx_price = unit_price
                remaining_to_sell = qty
                fee_per_unit = fees / qty
                sell_dt = date.fromisoformat(tx_date)

                while remaining_to_sell > 1e-9 and lots:
                    lot = lots[0]
                    matched = min(remaining_to_sell, lot["qty"])
                    cost_basis = matched * lot["unit_cost"]
                    proceeds = matched * (unit_price - fee_per_unit)
                    gain = proceeds - cost_basis
                    holding_days = (sell_dt - date.fromisoformat(lot["buy_date"])).days
                    gain_type = "LTCG" if holding_days >= ltcg_days else "STCG"

                    if fy_start <= tx_date <= fy_end:
                        realized_events.append({
                            "symbol": asset["symbol"],
                            "tax_category": cat,
                            "buy_date": lot["buy_date"],
                            "sell_date": tx_date,
                            "holding_days": holding_days,
                            "gain_type": gain_type,
                            "quantity": round(matched, 6),
                            "cost_basis": round(cost_basis, 2),
                            "proceeds": round(proceeds, 2),
                            "gain": round(gain, 2),
                        })

                    lot["qty"] -= matched
                    remaining_to_sell -= matched
                    if lot["qty"] <= 1e-9:
                        lots.popleft()

            elif tx_type in {"dividend", "interest"}:
                gross = qty * unit_price
                if fy_start <= tx_date <= fy_end:
                    income_events.append({
                        "symbol": asset["symbol"],
                        "income_type": tx_type,
                        "tx_date": tx_date,
                        "gross_amount": round(gross, 2),
                        "tds_withheld": round(tds, 2),
                    })

        open_qty = sum(l["qty"] for l in lots)
        open_cost = sum(l["qty"] * l["unit_cost"] for l in lots)
        if open_qty > 1e-9:
            avg_cost = open_cost / open_qty
            fd_details: dict[str, Any] | None = None
            if (
                cat == "fd"
                and asset.get("manual_price") is None
                and asset.get("fd_interest_rate") is not None
                and asset.get("fd_tenure_months") is not None
            ):
                fd_details = compute_fd_projection(
                    principal=open_cost,
                    rate_pct=float(asset["fd_interest_rate"]),
                    tenure_months=int(asset["fd_tenure_months"]),
                    compounding=asset.get("fd_compounding") or "quarterly",
                    deposit_date=lots[0]["buy_date"],
                    as_of_date=as_of_date,
                )
                market_value = fd_details["accrued_amount"]
                current_price = market_value / open_qty
                price_source = "fd_formula"
            else:
                if asset.get("manual_price") is not None:
                    current_price = float(asset["manual_price"])
                    price_source = "manual"
                elif asset.get("last_price") is not None:
                    current_price = float(asset["last_price"])
                    price_source = "live"
                else:
                    current_price = last_tx_price or avg_cost
                    price_source = "last_tx"
                market_value = open_qty * current_price

            unrealized_pnl = market_value - open_cost
            unrealized_pct = (unrealized_pnl / open_cost * 100.0) if open_cost > 0 else 0.0

            holdings.append({
                "asset_id": asset_id,
                "symbol": asset["symbol"],
                "name": asset["name"],
                "tax_category": cat,
                "quantity": round(open_qty, 6),
                "avg_cost": round(avg_cost, 2),
                "cost_basis": round(open_cost, 2),
                "current_price": round(current_price, 2),
                "price_source": price_source,
                "last_price_at": asset.get("last_price_at"),
                "needs_price_update": price_source == "last_tx",
                "fd_details": fd_details,
                "fd_interest_rate": asset.get("fd_interest_rate"),
                "fd_tenure_months": asset.get("fd_tenure_months"),
                "fd_compounding": asset.get("fd_compounding"),
                "market_value": round(market_value, 2),
                "unrealized_pnl": round(unrealized_pnl, 2),
                "unrealized_pnl_pct": round(unrealized_pct, 2),
            })

            if unrealized_pnl < -1.0:
                harvesting_alerts.append({
                    "symbol": asset["symbol"],
                    "tax_category": cat,
                    "quantity": round(open_qty, 6),
                    "avg_cost": round(avg_cost, 2),
                    "current_price": round(current_price, 2),
                    "unrealized_loss": round(abs(unrealized_pnl), 2),
                })

    # Aggregate realized gains & tax estimation per category
    by_cat: dict[str, dict[str, float]] = defaultdict(lambda: {"stcg_net": 0.0, "ltcg_net": 0.0})
    for ev in realized_events:
        cat = ev["tax_category"]
        cat_rule = categories_cfg.get(cat, {})
        no_offset = bool(cat_rule.get("no_loss_offset", False))
        val = ev["gain"]
        if no_offset and val < 0:
            continue
        if ev["gain_type"] == "STCG":
            by_cat[cat]["stcg_net"] += val
        else:
            by_cat[cat]["ltcg_net"] += val

    total_stcg_tax = 0.0
    total_ltcg_tax = 0.0
    category_breakdown: list[dict[str, Any]] = []

    # Shared LTCG exemption bucket across equity + mutual_fund if configured
    equity_exemption_remaining = float(
        (categories_cfg.get("equity") or {}).get("ltcg_exemption", 0.0)
    )

    for cat, vals in sorted(by_cat.items()):
        cat_rule = categories_cfg.get(cat, {"stcg_rate": 0.20, "ltcg_rate": 0.125, "ltcg_exemption": 0.0})
        stcg_taxable = max(0.0, vals["stcg_net"])
        ltcg_raw = max(0.0, vals["ltcg_net"])

        if cat in {"equity", "mutual_fund"}:
            used_ex = min(ltcg_raw, equity_exemption_remaining)
            equity_exemption_remaining -= used_ex
            ltcg_taxable = max(0.0, ltcg_raw - used_ex)
        else:
            ltcg_taxable = max(0.0, ltcg_raw - float(cat_rule.get("ltcg_exemption", 0.0)))

        stcg_tax = stcg_taxable * float(cat_rule.get("stcg_rate", 0.20))
        ltcg_tax = ltcg_taxable * float(cat_rule.get("ltcg_rate", 0.125))
        total_stcg_tax += stcg_tax
        total_ltcg_tax += ltcg_tax

        category_breakdown.append({
            "tax_category": cat,
            "stcg_net": round(vals["stcg_net"], 2),
            "ltcg_net": round(vals["ltcg_net"], 2),
            "stcg_taxable": round(stcg_taxable, 2),
            "ltcg_taxable": round(ltcg_taxable, 2),
            "estimated_tax": round(stcg_tax + ltcg_tax, 2),
        })

    total_div_income = sum(i["gross_amount"] for i in income_events)
    total_tds = sum(i["tds_withheld"] for i in income_events)
    estimated_income_tax = total_div_income * dividend_rate
    gross_tax = total_stcg_tax + total_ltcg_tax + estimated_income_tax
    net_tax_payable = max(0.0, gross_tax - total_tds)

    total_value = round(sum(h["market_value"] for h in holdings), 2)
    total_cost = round(sum(h["cost_basis"] for h in holdings), 2)

    # Asset-class value distribution (allocation %)
    class_totals: dict[str, dict[str, float]] = defaultdict(
        lambda: {"market_value": 0.0, "cost_basis": 0.0, "unrealized_pnl": 0.0, "count": 0}
    )
    for h in holdings:
        bucket = class_totals[h["tax_category"]]
        bucket["market_value"] += h["market_value"]
        bucket["cost_basis"] += h["cost_basis"]
        bucket["unrealized_pnl"] += h["unrealized_pnl"]
        bucket["count"] += 1

    allocation_by_class = [
        {
            "tax_category": cat_name,
            "market_value": round(vals["market_value"], 2),
            "cost_basis": round(vals["cost_basis"], 2),
            "unrealized_pnl": round(vals["unrealized_pnl"], 2),
            "holdings_count": int(vals["count"]),
            "allocation_pct": round((vals["market_value"] / total_value * 100.0) if total_value > 0 else 0.0, 2),
        }
        for cat_name, vals in sorted(class_totals.items(), key=lambda kv: kv[1]["market_value"], reverse=True)
    ]

    return {
        "fiscal_year": fiscal_year,
        "fy_start": fy_start,
        "fy_end": fy_end,
        "portfolio": {
            "total_market_value": total_value,
            "total_cost_basis": total_cost,
            "total_unrealized_pnl": round(total_value - total_cost, 2),
            "holdings": holdings,
            "allocation_by_class": allocation_by_class,
            "harvesting_alerts": harvesting_alerts,
            "prices_needed": [h["symbol"] for h in holdings if h["needs_price_update"]],
        },
        "tax_summary": {
            "disclaimer": "Informational estimate based on configurable rules; consult a tax professional before filing.",
            "realized_stcg": round(sum(e["gain"] for e in realized_events if e["gain_type"] == "STCG"), 2),
            "realized_ltcg": round(sum(e["gain"] for e in realized_events if e["gain_type"] == "LTCG"), 2),
            "dividend_and_interest": round(total_div_income, 2),
            "tds_withheld": round(total_tds, 2),
            "estimated_stcg_tax": round(total_stcg_tax, 2),
            "estimated_ltcg_tax": round(total_ltcg_tax, 2),
            "estimated_income_tax": round(estimated_income_tax, 2),
            "net_estimated_tax": round(net_tax_payable, 2),
            "category_breakdown": category_breakdown,
            "realized_events": realized_events,
            "income_events": income_events,
        },
    }


def render_tax_csv(report: dict[str, Any]) -> str:
    """Render realized capital gains & income events into a CA-ready CSV string."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Fiscal Year", f"{report['fy_start']} to {report['fy_end']}"])
    writer.writerow([])
    writer.writerow(["REALIZED CAPITAL GAINS"])
    writer.writerow(["Symbol", "Category", "Buy Date", "Sell Date", "Holding Days", "Type", "Qty", "Cost Basis", "Proceeds", "Gain/Loss"])
    for ev in report["tax_summary"]["realized_events"]:
        writer.writerow([
            ev["symbol"],
            ev["tax_category"],
            ev["buy_date"],
            ev["sell_date"],
            ev["holding_days"],
            ev["gain_type"],
            ev["quantity"],
            ev["cost_basis"],
            ev["proceeds"],
            ev["gain"],
        ])

    writer.writerow([])
    writer.writerow(["DIVIDEND & INTEREST INCOME"])
    writer.writerow(["Symbol", "Type", "Date", "Gross Amount", "TDS Withheld"])
    for inc in report["tax_summary"]["income_events"]:
        writer.writerow([inc["symbol"], inc["income_type"], inc["tx_date"], inc["gross_amount"], inc["tds_withheld"]])

    writer.writerow([])
    ts = report["tax_summary"]
    writer.writerow(["SUMMARY"])
    writer.writerow(["Realized STCG", ts["realized_stcg"]])
    writer.writerow(["Realized LTCG", ts["realized_ltcg"]])
    writer.writerow(["Dividend/Interest", ts["dividend_and_interest"]])
    writer.writerow(["TDS Withheld", ts["tds_withheld"]])
    writer.writerow(["Net Estimated Tax", ts["net_estimated_tax"]])
    return buf.getvalue()
