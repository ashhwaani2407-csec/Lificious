"""Tax-aware What-If Sell simulator and zero-tax Allocation Drift Rebalance optimizer."""

from __future__ import annotations

import json
from collections import deque
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.database import get_conn, local_today_iso
from app.modules.investments.service import get_portfolio_and_tax_report
from app.modules.investments.tax_engine import (
    compute_portfolio_and_taxes,
    default_fiscal_year_for_date,
)


def _estimate_slices_tax(
    slices: list[dict[str, Any]],
    cat_rule: dict[str, Any],
    exemption_available: float,
    force_ltcg: bool = False,
) -> tuple[float, float, float]:
    """Compute (stcg_gain, ltcg_gain, estimated_tax) for simulated lot slices."""
    no_offset = bool(cat_rule.get("no_loss_offset", False))
    stcg_rate = float(cat_rule.get("stcg_rate", 0.20))
    ltcg_rate = float(cat_rule.get("ltcg_rate", 0.125))

    stcg_net = 0.0
    ltcg_net = 0.0
    for s in slices:
        g = float(s["gain"])
        if no_offset and g < 0:
            continue
        is_ltcg = force_ltcg and s["can_become_ltcg"] or (not force_ltcg and s["gain_type"] == "LTCG")
        if is_ltcg:
            ltcg_net += g
        else:
            stcg_net += g

    stcg_taxable = max(0.0, stcg_net)
    ltcg_taxable = max(0.0, max(0.0, ltcg_net) - max(0.0, exemption_available))
    tax = round(stcg_taxable * stcg_rate + ltcg_taxable * ltcg_rate, 2)
    return round(stcg_net, 2), round(ltcg_net, 2), tax


def simulate_sell(
    db_path: Path,
    asset_id: str,
    quantity: float,
    sell_price: float,
    sell_date_str: str | None = None,
    fees: float = 0.0,
) -> dict[str, Any]:
    """Simulate FIFO lot matching and STCG/LTCG tax impact before selling."""
    if quantity <= 0:
        raise ValueError("Sell quantity must be positive.")
    if sell_price < 0:
        raise ValueError("Sell price cannot be negative.")

    sell_iso = sell_date_str or local_today_iso()
    sell_dt = date.fromisoformat(sell_iso)

    with get_conn(db_path) as conn:
        prof = dict(conn.execute("SELECT * FROM user_profile WHERE id = 'default'").fetchone())
        code = (prof.get("tax_country") or "IN").upper()
        rule_row = conn.execute(
            "SELECT * FROM tax_rules WHERE country_code = ? AND deleted_at IS NULL",
            (code,),
        ).fetchone()
        rule_cfg = json.loads(rule_row["rules_json"]) if rule_row else {"fiscal_year_start_month": 4, "categories": {}}

        asset_row = conn.execute("SELECT * FROM assets WHERE id = ? AND deleted_at IS NULL", (asset_id,)).fetchone()
        if not asset_row:
            raise KeyError("Asset not found")
        asset = dict(asset_row)

        all_assets = [dict(r) for r in conn.execute("SELECT * FROM assets WHERE deleted_at IS NULL").fetchall()]
        all_txs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM investment_transactions WHERE deleted_at IS NULL ORDER BY tx_date ASC, created_at ASC"
            ).fetchall()
        ]

    start_month = int(rule_cfg.get("fiscal_year_start_month", 4))
    fy = default_fiscal_year_for_date(sell_dt, start_month)
    existing_report = compute_portfolio_and_taxes(all_assets, all_txs, rule_cfg, fy)

    cat = asset.get("tax_category", "equity")
    cat_rule = (rule_cfg.get("categories") or {}).get(
        cat,
        {"ltcg_holding_days": 366, "stcg_rate": 0.20, "ltcg_rate": 0.125, "ltcg_exemption": 0.0},
    )
    ltcg_days = int(cat_rule.get("ltcg_holding_days", 366))
    can_ltcg_category = ltcg_days < 90000

    # Remaining LTCG exemption for this fiscal year
    base_exemption = float(cat_rule.get("ltcg_exemption", 0.0))
    already_used_ltcg = 0.0
    if cat in {"equity", "mutual_fund"}:
        already_used_ltcg = sum(
            max(0.0, float(b["ltcg_net"]))
            for b in existing_report["tax_summary"]["category_breakdown"]
            if b["tax_category"] in {"equity", "mutual_fund"}
        )
    else:
        for b in existing_report["tax_summary"]["category_breakdown"]:
            if b["tax_category"] == cat:
                already_used_ltcg = max(0.0, float(b["ltcg_net"]))
    exemption_remaining = max(0.0, base_exemption - already_used_ltcg)

    # Reconstruct open FIFO lots up to sell_iso
    lots: deque[dict[str, Any]] = deque()
    for tx in all_txs:
        if tx["asset_id"] != asset_id or tx["tx_date"] > sell_iso:
            continue
        q = float(tx["quantity"])
        up = float(tx["unit_price"])
        tx_fee = float(tx.get("fees") or 0.0)
        if tx["tx_type"] == "buy" and q > 0:
            lots.append({"qty": q, "unit_cost": up + (tx_fee / q), "buy_date": tx["tx_date"]})
        elif tx["tx_type"] == "sell" and q > 0:
            rem = q
            while rem > 1e-9 and lots:
                lot = lots[0]
                used = min(rem, lot["qty"])
                lot["qty"] -= used
                rem -= used
                if lot["qty"] <= 1e-9:
                    lots.popleft()

    open_qty = round(sum(l["qty"] for l in lots), 6)
    if quantity > open_qty + 1e-6:
        raise ValueError(f"Only {open_qty} units of {asset['symbol']} available to sell on {sell_iso}.")

    rem_sell = float(quantity)
    fee_per_unit = float(fees) / float(quantity)
    slices: list[dict[str, Any]] = []

    while rem_sell > 1e-9 and lots:
        lot = lots[0]
        matched = min(rem_sell, lot["qty"])
        buy_dt = date.fromisoformat(lot["buy_date"])
        holding_days = max(0, (sell_dt - buy_dt).days)
        gain_type = "LTCG" if holding_days >= ltcg_days else "STCG"
        days_until_ltcg = max(0, ltcg_days - holding_days) if can_ltcg_category else None
        unlock_date = (buy_dt + timedelta(days=ltcg_days)).isoformat() if (days_until_ltcg and days_until_ltcg > 0) else None

        cost_basis = matched * lot["unit_cost"]
        proceeds = matched * (sell_price - fee_per_unit)
        gain = proceeds - cost_basis

        slices.append({
            "buy_date": lot["buy_date"],
            "quantity": round(matched, 6),
            "unit_cost": round(lot["unit_cost"], 2),
            "cost_basis": round(cost_basis, 2),
            "proceeds": round(proceeds, 2),
            "gain": round(gain, 2),
            "holding_days": holding_days,
            "gain_type": gain_type,
            "days_until_ltcg": days_until_ltcg,
            "ltcg_unlock_date": unlock_date,
            "can_become_ltcg": can_ltcg_category,
        })

        lot["qty"] -= matched
        rem_sell -= matched
        if lot["qty"] <= 1e-9:
            lots.popleft()

    stcg_today, ltcg_today, tax_today = _estimate_slices_tax(slices, cat_rule, exemption_remaining, force_ltcg=False)

    wait_dates = [s["ltcg_unlock_date"] for s in slices if s["ltcg_unlock_date"]]
    max_wait_date = max(wait_dates) if wait_dates else None
    days_to_wait = (date.fromisoformat(max_wait_date) - sell_dt).days if max_wait_date else 0

    if max_wait_date and can_ltcg_category:
        _, _, tax_if_waited = _estimate_slices_tax(slices, cat_rule, exemption_remaining, force_ltcg=True)
    else:
        tax_if_waited = tax_today

    tax_savings = round(max(0.0, tax_today - tax_if_waited), 2)
    total_proceeds = round(sum(s["proceeds"] for s in slices), 2)
    total_cost = round(sum(s["cost_basis"] for s in slices), 2)
    total_gain = round(total_proceeds - total_cost, 2)

    return {
        "symbol": asset["symbol"],
        "tax_category": cat,
        "country_code": code,
        "sell_date": sell_iso,
        "quantity": quantity,
        "sell_price": sell_price,
        "total_proceeds": total_proceeds,
        "total_cost_basis": total_cost,
        "total_gain": total_gain,
        "stcg_gain": stcg_today,
        "ltcg_gain": ltcg_today,
        "exemption_remaining": round(exemption_remaining, 2),
        "estimated_tax_today": tax_today,
        "estimated_tax_if_waited": tax_if_waited,
        "tax_savings_if_waited": tax_savings,
        "recommended_wait_date": max_wait_date,
        "days_to_wait": days_to_wait,
        "lots": slices,
    }


def compute_rebalance_plan(
    db_path: Path,
    target_weights: dict[str, float],
    new_surplus: float = 0.0,
) -> dict[str, Any]:
    """Compute portfolio allocation drift and tax-free new-surplus buy plan."""
    clean_targets = {k.strip().lower(): max(0.0, float(v)) for k, v in target_weights.items() if float(v) > 0}
    weight_sum = sum(clean_targets.values())
    if weight_sum <= 0:
        raise ValueError("Provide at least one target asset class weight > 0.")

    normalized_targets = {k: (v / weight_sum) * 100.0 for k, v in clean_targets.items()}

    report = get_portfolio_and_tax_report(db_path)
    portfolio = report["portfolio"]
    total_value = float(portfolio["total_market_value"])
    current_map = {a["tax_category"]: a for a in portfolio["allocation_by_class"]}

    surplus = max(0.0, float(new_surplus))
    projected_total = round(total_value + surplus, 2)

    all_cats = sorted(set(current_map.keys()) | set(normalized_targets.keys()))
    raw_rows: list[dict[str, Any]] = []
    total_shortfall = 0.0

    for cat in all_cats:
        cur_val = float(current_map[cat]["market_value"]) if cat in current_map else 0.0
        cur_pct = round((cur_val / total_value * 100.0) if total_value > 0 else 0.0, 2)
        tgt_pct = round(normalized_targets.get(cat, 0.0), 2)
        drift_pct = round(cur_pct - tgt_pct, 2)
        target_val_after = projected_total * (tgt_pct / 100.0)
        shortfall = max(0.0, target_val_after - cur_val)
        total_shortfall += shortfall
        raw_rows.append({
            "tax_category": cat,
            "current_value": round(cur_val, 2),
            "current_pct": cur_pct,
            "target_pct": tgt_pct,
            "drift_pct": drift_pct,
            "shortfall": shortfall,
        })

    rows: list[dict[str, Any]] = []
    for row in raw_rows:
        if surplus > 0:
            if total_shortfall > 0:
                buy_amt = round(surplus * (row["shortfall"] / total_shortfall), 2)
            else:
                buy_amt = round(surplus * (row["target_pct"] / 100.0), 2)
        else:
            buy_amt = 0.0

        post_val = round(row["current_value"] + buy_amt, 2)
        post_pct = round((post_val / projected_total * 100.0) if projected_total > 0 else 0.0, 2)
        rows.append({
            "tax_category": row["tax_category"],
            "current_value": row["current_value"],
            "current_pct": row["current_pct"],
            "target_pct": row["target_pct"],
            "drift_pct": row["drift_pct"],
            "recommended_buy": buy_amt,
            "post_rebalance_value": post_val,
            "post_rebalance_pct": post_pct,
            "status": "underweight" if row["drift_pct"] <= -2.0 else ("overweight" if row["drift_pct"] >= 2.0 else "on_target"),
        })

    rows.sort(key=lambda x: x["drift_pct"])
    return {
        "current_total": round(total_value, 2),
        "new_surplus": round(surplus, 2),
        "projected_total": projected_total,
        "rows": rows,
    }
