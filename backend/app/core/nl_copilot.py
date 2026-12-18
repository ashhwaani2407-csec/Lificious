"""Deterministic, safe natural-language query engine ('Ask Your Data' Copilot)."""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.core.snapshots import get_rolling_consistency
from app.database import get_conn, local_today_iso
from app.modules.expenses import service as expense_service
from app.modules.expenses.velocity import compute_safe_to_spend
from app.modules.fitness import service as fitness_service
from app.modules.intelligence.anomalies import detect_anomalies
from app.modules.intelligence.service import compute_correlations
from app.modules.investments import optimizer as inv_optimizer
from app.modules.investments import service as inv_service

SELL_QUERY_RE = re.compile(
    r"sell\s+(\d+(?:\.\d+)?)\s+(?:shares?\s+of\s+)?([A-Za-z0-9._-]+)(?:\s*(?:@|at)\s*(\d+(?:\.\d+)?))?",
    re.IGNORECASE,
)
LAST_N_MONTHS_RE = re.compile(r"last\s+(\d+)\s+months?", re.IGNORECASE)
LAST_N_DAYS_RE = re.compile(r"last\s+(\d+)\s+days?", re.IGNORECASE)


def _match_category(db_path: Path, query_low: str) -> str | None:
    cats = expense_service.list_categories(db_path)
    # Match longest category name first to avoid partial collisions
    for c in sorted(cats, key=lambda x: len(x["name"]), reverse=True):
        if re.search(rf"\b{re.escape(c['name'].lower())}\b", query_low):
            return c["name"]
    # Also check any distinct category recorded in expenses table
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT DISTINCT category FROM expenses WHERE deleted_at IS NULL").fetchall()
    for r in sorted((row["category"] for row in rows), key=len, reverse=True):
        if re.search(rf"\b{re.escape(r.lower())}\b", query_low):
            return r
    return None


def answer_query(db_path: Path, raw_query: str, ref_date_str: str | None = None) -> dict[str, Any]:
    """Answer analytical lifestyle & finance questions safely from local SQLite state."""
    q = raw_query.lstrip("?").strip()
    if not q:
        raise ValueError("Ask a question, e.g. '? dining weekends vs weekdays' or '? sell 10 INFY'.")

    low = q.lower()
    ref_iso = ref_date_str or local_today_iso()
    ref_dt = date.fromisoformat(ref_iso)

    with get_conn(db_path) as conn:
        prof = dict(conn.execute("SELECT currency FROM user_profile WHERE id = 'default'").fetchone() or {"currency": "INR"})
        ccy = prof.get("currency") or "INR"

    # 1. What-If Sell Tax Query
    sell_match = SELL_QUERY_RE.search(q)
    if sell_match:
        qty = float(sell_match.group(1))
        sym = sell_match.group(2).upper()
        explicit_price = float(sell_match.group(3)) if sell_match.group(3) else None
        rep = inv_service.get_portfolio_and_tax_report(db_path)
        holding = next((h for h in rep["portfolio"]["holdings"] if h["symbol"].upper() == sym), None)
        if not holding:
            return {
                "intent": "what_if_sell",
                "query": q,
                "answer": f"No open position found for {sym}. Add a buy transaction first.",
                "metrics": [],
                "chart": [],
            }
        price = explicit_price if explicit_price is not None else float(holding["current_price"])
        sim = inv_optimizer.simulate_sell(db_path, holding["asset_id"], qty, price, sell_date_str=ref_iso)
        wait_note = (
            f" Waiting {sim['days_to_wait']}d until {sim['recommended_wait_date']} saves {ccy} {sim['tax_savings_if_waited']:,.2f}!"
            if sim["tax_savings_if_waited"] > 0 and sim["recommended_wait_date"]
            else ""
        )
        return {
            "intent": "what_if_sell",
            "query": q,
            "answer": (
                f"Selling {qty:g} {sym} @ {ccy} {price:,.2f} realizes {ccy} {sim['total_gain']:,.2f} gain "
                f"(Est. Tax today: {ccy} {sim['estimated_tax_today']:,.2f}).{wait_note}"
            ),
            "metrics": [
                {"label": "Gain/Loss", "value": f"{ccy} {sim['total_gain']:,.2f}"},
                {"label": "STCG", "value": f"{ccy} {sim['stcg_gain']:,.2f}"},
                {"label": "LTCG", "value": f"{ccy} {sim['ltcg_gain']:,.2f}"},
                {"label": "Tax Today", "value": f"{ccy} {sim['estimated_tax_today']:,.2f}"},
                {"label": "Wait Savings", "value": f"{ccy} {sim['tax_savings_if_waited']:,.2f}"},
            ],
            "chart": [
                {"label": "Tax Today", "value": sim["estimated_tax_today"]},
                {"label": "Tax If Held", "value": sim["estimated_tax_if_waited"]},
            ],
        }

    # 2. Weekends vs Weekdays Spend Comparison
    if "weekend" in low and "weekday" in low:
        matched_cat = _match_category(db_path, low)
        m_days = 90
        if LAST_N_DAYS_RE.search(low):
            m_days = int(LAST_N_DAYS_RE.search(low).group(1))
        elif LAST_N_MONTHS_RE.search(low):
            m_days = int(LAST_N_MONTHS_RE.search(low).group(1)) * 30
        start_iso = (ref_dt - timedelta(days=m_days - 1)).isoformat()
        exps = expense_service.list_expenses(db_path, start_date=start_iso, end_date=ref_iso, category=matched_cat)

        wd_sum = 0.0
        we_sum = 0.0
        wd_days: set[str] = set()
        we_days: set[str] = set()
        for e in exps:
            d = e["spend_date"]
            amt = float(e["amount"])
            if date.fromisoformat(d).weekday() >= 5:
                we_sum += amt
                we_days.add(d)
            else:
                wd_sum += amt
                wd_days.add(d)

        wd_avg = round(wd_sum / max(1, len(wd_days)), 2) if wd_days else 0.0
        we_avg = round(we_sum / max(1, len(we_days)), 2) if we_days else 0.0
        scope = matched_cat or "All Categories"
        return {
            "intent": "weekend_vs_weekday",
            "query": q,
            "answer": (
                f"{scope} (last {m_days}d): Weekends total {ccy} {we_sum:,.2f} (avg {ccy} {we_avg:,.2f}/active day) "
                f"vs Weekdays {ccy} {wd_sum:,.2f} (avg {ccy} {wd_avg:,.2f}/active day)."
            ),
            "metrics": [
                {"label": "Scope", "value": scope},
                {"label": "Weekend Total", "value": f"{ccy} {we_sum:,.2f}"},
                {"label": "Weekday Total", "value": f"{ccy} {wd_sum:,.2f}"},
                {"label": "Weekend Avg", "value": f"{ccy} {we_avg:,.2f}"},
                {"label": "Weekday Avg", "value": f"{ccy} {wd_avg:,.2f}"},
            ],
            "chart": [
                {"label": "Weekday Avg", "value": wd_avg},
                {"label": "Weekend Avg", "value": we_avg},
            ],
        }

    # 3. Net Worth / Wealth / Loans Query
    if any(k in low for k in ["net worth", "networth", "wealth", "loan", "debt", "asset"]):
        rep = inv_service.get_portfolio_and_tax_report(db_path)
        port_val = float(rep["portfolio"]["total_market_value"])
        with get_conn(db_path) as conn:
            cash = float((conn.execute("SELECT cash_balance FROM user_profile WHERE id = 'default'").fetchone() or {"cash_balance": 0})["cash_balance"] or 0.0)
            loans = float((conn.execute("SELECT COALESCE(SUM(outstanding_amount), 0.0) AS s FROM loans WHERE deleted_at IS NULL").fetchone())["s"] or 0.0)
            snaps = conn.execute(
                "SELECT snapshot_date, net_worth FROM daily_snapshots WHERE deleted_at IS NULL ORDER BY snapshot_date DESC LIMIT 12"
            ).fetchall()
        nw = round(port_val + cash - loans, 2)
        chart = [{"label": r["snapshot_date"][5:], "value": float(r["net_worth"])} for r in reversed(snaps)]
        return {
            "intent": "net_worth",
            "query": q,
            "answer": f"Net Worth is {ccy} {nw:,.2f} (Portfolio {ccy} {port_val:,.2f} + Cash {ccy} {cash:,.2f} − Loans {ccy} {loans:,.2f}).",
            "metrics": [
                {"label": "Net Worth", "value": f"{ccy} {nw:,.2f}"},
                {"label": "Portfolio", "value": f"{ccy} {port_val:,.2f}"},
                {"label": "Cash", "value": f"{ccy} {cash:,.2f}"},
                {"label": "Loans", "value": f"{ccy} {loans:,.2f}"},
            ],
            "chart": chart,
        }

    # 4. Safe-to-Spend / Expense / Budget / Top Categories
    if any(k in low for k in ["safe", "spend", "spent", "expense", "budget", "limit", "top", "dining", "category"]):
        tf = "yearly" if "year" in low else ("weekly" if "week" in low else "monthly")
        matched_cat = _match_category(db_path, low)
        summary = expense_service.get_expense_summary(db_path, timeframe=tf, anchor_date=ref_iso)
        vel = compute_safe_to_spend(db_path, ref_iso)

        if matched_cat:
            cat_info = next((c for c in summary["by_category"] if c["category"].lower() == matched_cat.lower()), None)
            cat_amt = cat_info["total_amount"] if cat_info else 0.0
            share = cat_info["share_pct"] if cat_info else 0.0
            return {
                "intent": "category_spend",
                "query": q,
                "answer": f"Spent {ccy} {cat_amt:,.2f} on {matched_cat} ({tf}), representing {share}% of total {tf} spend.",
                "metrics": [
                    {"label": matched_cat, "value": f"{ccy} {cat_amt:,.2f}"},
                    {"label": "Share", "value": f"{share}%"},
                    {"label": "Safe Today", "value": f"{ccy} {vel['safe_today']:,.2f}" if vel["configured"] else "Unset"},
                ],
                "chart": [{"label": c["category"], "value": c["total_amount"]} for c in summary["by_category"][:5]],
            }

        top_text = ", ".join(f"{c['category']} ({ccy} {c['total_amount']:,.0f})" for c in summary["top_categories"]) or "none"
        safe_txt = f" Safe today: {ccy} {vel['safe_today']:,.2f}." if vel["configured"] else ""
        return {
            "intent": "spend_summary",
            "query": q,
            "answer": f"Total {tf} spend is {ccy} {summary['total_spent']:,.2f}. Top drivers: {top_text}.{safe_txt}",
            "metrics": [
                {"label": f"Spent ({tf})", "value": f"{ccy} {summary['total_spent']:,.2f}"},
                {"label": "Safe Today", "value": f"{ccy} {vel['safe_today']:,.2f}" if vel["configured"] else "Unset"},
                {"label": "Headroom", "value": f"{ccy} {vel['headroom']:,.2f}" if vel["configured"] else "Unset"},
            ],
            "chart": [{"label": c["category"], "value": c["total_amount"]} for c in summary["by_category"][:6]],
        }

    # 5. Anomalies / Leakage / Subscriptions / Correlations
    if any(k in low for k in ["anomal", "leak", "subscription", "drift", "habit", "correlat"]):
        anom = detect_anomalies(db_path, days=90, end_date=ref_iso)
        corr = compute_correlations(db_path, days=30, end_date=ref_iso)
        findings = [a["title"] for a in anom["anomalies"]] + [i["title"] for i in corr["insights"]]
        ans = "Detected patterns: " + "; ".join(findings[:4]) + "." if findings else "No major spend anomalies or behavioral drift detected yet."
        return {
            "intent": "anomalies_correlations",
            "query": q,
            "answer": ans,
            "metrics": [
                {"label": "Anomalies", "value": str(len(anom["anomalies"]))},
                {"label": "Subscriptions", "value": str(len(anom["repeating_charges"]))},
                {"label": "Correlations", "value": str(len(corr["insights"]))},
            ],
            "chart": [{"label": a["title"][:14], "value": float(a["metric_value"])} for a in anom["anomalies"][:5]],
        }

    # 6. Fitness / Calories / Consistency
    if any(k in low for k in ["calorie", "kcal", "fitness", "protein", "consistency", "workout"]):
        fit = fitness_service.get_daily_summary(db_path, ref_iso)
        cons = get_rolling_consistency(db_path, days=30, end_date=ref_iso)
        return {
            "intent": "fitness_consistency",
            "query": q,
            "answer": (
                f"Today: {fit['remaining_calories']} kcal remaining (In {fit['calories_in']} / Target {fit['targets']['required_calories']}). "
                f"30-day consistency is {cons['overall_consistency_pct']}%."
            ),
            "metrics": [
                {"label": "Kcal Left", "value": f"{fit['remaining_calories']} kcal"},
                {"label": "Protein In", "value": f"{fit['macros_in']['protein_g']}g"},
                {"label": "30d Consistency", "value": f"{cons['overall_consistency_pct']}%"},
            ],
            "chart": [
                {"label": "Fit %", "value": cons["fitness_consistency_pct"]},
                {"label": "Tasks %", "value": cons["planner_consistency_pct"]},
                {"label": "Overall %", "value": cons["overall_consistency_pct"]},
            ],
        }

    return {
        "intent": "help",
        "query": q,
        "answer": "Try asking about 'weekends vs weekdays', 'net worth', 'safe to spend', 'sell 10 INFY', 'anomalies', or 'calories & consistency'.",
        "metrics": [],
        "chart": [],
    }
