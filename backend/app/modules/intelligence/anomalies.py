"""Behavioral spend leakage, Z-score drift, and repeating subscription detector."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.database import get_conn, local_today_iso


def _mean_std(vals: list[float]) -> tuple[float, float]:
    if not vals:
        return 0.0, 0.0
    m = sum(vals) / len(vals)
    if len(vals) < 2:
        return m, 0.0
    var = sum((v - m) ** 2 for v in vals) / (len(vals) - 1)
    return m, math.sqrt(var)


def detect_anomalies(
    db_path: Path,
    days: int = 90,
    end_date: str | None = None,
) -> dict[str, Any]:
    """Analyze trailing expense & weird-tag logs for spend drift, subscriptions, and leakage."""
    end_dt = date.fromisoformat(end_date or local_today_iso())
    start_dt = end_dt - timedelta(days=max(30, days) - 1)
    recent_start = end_dt - timedelta(days=29)
    sub_start = end_dt - timedelta(days=120)

    with get_conn(db_path) as conn:
        exp_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT * FROM expenses
                WHERE deleted_at IS NULL AND spend_date BETWEEN ? AND ?
                ORDER BY spend_date ASC
                """,
                (sub_start.isoformat(), end_dt.isoformat()),
            ).fetchall()
        ]
        snap_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT snapshot_date, weird_tags_json FROM daily_snapshots
                WHERE deleted_at IS NULL AND snapshot_date BETWEEN ? AND ?
                """,
                (start_dt.isoformat(), end_dt.isoformat()),
            ).fetchall()
        ]

    window_exps = [e for e in exp_rows if e["spend_date"] >= start_dt.isoformat()]
    anomalies: list[dict[str, Any]] = []

    # 1. Category Spend Drift (Recent 30d vs Prior 60d normalized to 30d + weekly Z-score)
    recent_by_cat: dict[str, float] = defaultdict(float)
    base_by_cat: dict[str, float] = defaultdict(float)
    base_weeks_cat: dict[str, list[float]] = defaultdict(lambda: [0.0] * 8)

    for e in window_exps:
        cat = e["category"]
        amt = float(e["amount"])
        d_str = e["spend_date"]
        if d_str >= recent_start.isoformat():
            recent_by_cat[cat] += amt
        else:
            base_by_cat[cat] += amt
            days_before_recent = (recent_start - date.fromisoformat(d_str)).days - 1
            week_idx = min(7, max(0, days_before_recent // 7))
            base_weeks_cat[cat][week_idx] += amt

    for cat, recent_tot in sorted(recent_by_cat.items(), key=lambda kv: kv[1], reverse=True):
        base_tot = base_by_cat.get(cat, 0.0)
        baseline_30d = base_tot / 2.0
        if baseline_30d <= 0:
            continue
        delta = recent_tot - baseline_30d
        pct_jump = (delta / baseline_30d) * 100.0
        weekly_mean, weekly_std = _mean_std(base_weeks_cat[cat])
        recent_weekly_avg = recent_tot / 4.28
        z_score = round((recent_weekly_avg - weekly_mean) / weekly_std, 2) if weekly_std > 0 else 0.0

        if pct_jump >= 25.0 and delta >= 300.0:
            anomalies.append({
                "id": f"drift-{cat.lower()}",
                "kind": "spend_drift",
                "severity": "high" if (pct_jump >= 50.0 or z_score >= 2.0) else "medium",
                "title": f"{cat} Spend Drift (+{round(pct_jump, 1)}%)",
                "detail": (
                    f"Last 30d {cat} spend ({round(recent_tot, 2):,.2f}) is +{round(pct_jump, 1)}% above "
                    f"your prior 60d monthly pace ({round(baseline_30d, 2):,.2f})"
                    + (f" (z={z_score})." if z_score > 0 else ".")
                ),
                "metric_value": round(delta, 2),
            })

    # 2. Repeating Drain / Subscription Audit across >= 2 distinct calendar months
    repeat_groups: dict[tuple[str, float, str], list[str]] = defaultdict(list)
    for e in exp_rows:
        key = (e["category"].strip(), round(float(e["amount"]), 2), e["notes"].strip())
        repeat_groups[key].append(e["spend_date"])

    repeating_charges: list[dict[str, Any]] = []
    for (cat, amt, notes), dates_list in repeat_groups.items():
        if amt <= 0 or len(dates_list) < 2:
            continue
        distinct_months = {d[:7] for d in dates_list}
        span_days = (date.fromisoformat(max(dates_list)) - date.fromisoformat(min(dates_list))).days
        if len(distinct_months) >= 2 and span_days >= 20:
            repeating_charges.append({
                "category": cat,
                "notes": notes or cat,
                "amount": amt,
                "occurrences": len(dates_list),
                "months_count": len(distinct_months),
                "last_date": max(dates_list),
                "annualized_cost": round(amt * 12.0, 2),
            })

    repeating_charges.sort(key=lambda r: r["annualized_cost"], reverse=True)
    if repeating_charges:
        total_annual_subs = round(sum(r["annualized_cost"] for r in repeating_charges), 2)
        anomalies.append({
            "id": "repeating-drains",
            "kind": "subscription_audit",
            "severity": "medium",
            "title": f"{len(repeating_charges)} Repeating Expense(s) Detected",
            "detail": (
                f"Detected recurring charges across multiple months totaling ~{total_annual_subs:,.2f}/year "
                f"(top: {repeating_charges[0]['notes']} @ {repeating_charges[0]['amount']:,.2f})."
            ),
            "metric_value": total_annual_subs,
        })

    # 3. Weekend vs Weekday Leakage & Weird-Tag Spend Leakage
    day_spend: dict[str, float] = defaultdict(float)
    for e in window_exps:
        day_spend[e["spend_date"]] += float(e["amount"])

    wd_vals = [amt for d, amt in day_spend.items() if date.fromisoformat(d).weekday() < 5]
    we_vals = [amt for d, amt in day_spend.items() if date.fromisoformat(d).weekday() >= 5]
    if len(wd_vals) >= 4 and len(we_vals) >= 2:
        avg_wd = sum(wd_vals) / len(wd_vals)
        avg_we = sum(we_vals) / len(we_vals)
        if avg_wd > 0 and avg_we >= avg_wd * 1.35:
            spike_pct = round(((avg_we - avg_wd) / avg_wd) * 100.0, 1)
            anomalies.append({
                "id": "weekend-leakage",
                "kind": "weekend_spike",
                "severity": "high" if spike_pct >= 65.0 else "medium",
                "title": f"Weekend Spend Spike (+{spike_pct}%)",
                "detail": (
                    f"Weekend spend averages {round(avg_we, 2):,.2f}/day vs weekday average "
                    f"{round(avg_wd, 2):,.2f}/day over {len(we_vals)} weekend days."
                ),
                "metric_value": round(avg_we - avg_wd, 2),
            })

    tags_by_day = {
        s["snapshot_date"]: {t.lower() for t in json.loads(s["weird_tags_json"] or "[]")}
        for s in snap_rows
    }
    tag_spend_days: dict[str, list[float]] = defaultdict(list)
    for d, amt in day_spend.items():
        for tag in tags_by_day.get(d, set()):
            tag_spend_days[tag].append(amt)

    for tag, tagged_amts in sorted(tag_spend_days.items()):
        if len(tagged_amts) < 2:
            continue
        untagged_amts = [amt for d, amt in day_spend.items() if tag not in tags_by_day.get(d, set())]
        if len(untagged_amts) < 2:
            continue
        avg_tagged = sum(tagged_amts) / len(tagged_amts)
        avg_untagged = sum(untagged_amts) / len(untagged_amts)
        if avg_untagged > 0 and avg_tagged >= avg_untagged * 1.30 and (avg_tagged - avg_untagged) >= 200.0:
            pct = round(((avg_tagged - avg_untagged) / avg_untagged) * 100.0, 1)
            anomalies.append({
                "id": f"tag-leakage-{tag}",
                "kind": "tag_leakage",
                "severity": "medium",
                "title": f"#{tag} Days Spend Leakage (+{pct}%)",
                "detail": (
                    f"On days tagged #{tag}, daily spend averages {round(avg_tagged, 2):,.2f} vs "
                    f"{round(avg_untagged, 2):,.2f} on other days."
                ),
                "metric_value": round(avg_tagged - avg_untagged, 2),
            })

    return {
        "window_days": days,
        "tracked_expenses": len(window_exps),
        "anomalies": anomalies,
        "repeating_charges": repeating_charges,
    }
