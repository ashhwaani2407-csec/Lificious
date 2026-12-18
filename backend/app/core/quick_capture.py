"""Unified Quick Capture parser and router for Cmd+K bar and Bot webhook."""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.core.crypto import CryptoService
from app.database import local_today_iso
from app.modules.planner import service as planner_service
from app.modules.weird import service as weird_service

TAG_RE = re.compile(r"(?<!\w)#([A-Za-z0-9_-]+)")
PRIORITY_RE = re.compile(r"(?<!\w)!(high|med|medium|low)\b", re.IGNORECASE)
RECURRENCE_RE = re.compile(r"(?<!\w)\*(daily|weekly|monthly)\b", re.IGNORECASE)
AT_DATE_TIME_RE = re.compile(
    r"@(today|tomorrow|\d{4}-\d{2}-\d{2})(?:\s+(\d{1,2}:\d{2}))?\b",
    re.IGNORECASE,
)
RATING_RE = re.compile(r"\b([1-5])\s*/\s*5\b")
FOOD_KCAL_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:kcal|cal)\b", re.IGNORECASE)
MACRO_P_RE = re.compile(r"\bp(\d+(?:\.\d+)?)\b", re.IGNORECASE)
MACRO_C_RE = re.compile(r"\bc(\d+(?:\.\d+)?)\b", re.IGNORECASE)
MACRO_F_RE = re.compile(r"\bf(\d+(?:\.\d+)?)\b", re.IGNORECASE)
DURATION_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:m|min|mins)\b", re.IGNORECASE)
INV_TX_RE = re.compile(
    r"^(buy|sell)\s+([A-Za-z0-9._-]+)\s+(\d+(?:\.\d+)?)\s*@\s*(\d+(?:\.\d+)?)(?:\s+fee\s+(\d+(?:\.\d+)?))?$",
    re.IGNORECASE,
)
INV_DIV_RE = re.compile(
    r"^(div|dividend|interest)\s+([A-Za-z0-9._-]+)\s+(\d+(?:\.\d+)?)$",
    re.IGNORECASE,
)
EXP_CAT_RE = re.compile(r"@([A-Za-z0-9_-]+)")
EXP_AMT_RE = re.compile(r"\b(\d+(?:\.\d+)?)\b")


def parse_expense_text(body: str) -> dict[str, Any]:
    """Parse quick expense strings like 'x: coffee 180 @Cafe #morning'."""
    tags = [m for m in TAG_RE.findall(body)]
    cat_match = EXP_CAT_RE.search(body)
    category = cat_match.group(1) if cat_match else "General"
    stripped = _strip_matches(body, [TAG_RE, EXP_CAT_RE])
    amt_match = EXP_AMT_RE.search(stripped)
    if not amt_match:
        raise ValueError("Include an amount, e.g. 'x: coffee 180 @Food #morning'.")
    amount = float(amt_match.group(1))
    notes = (stripped[: amt_match.start()] + " " + stripped[amt_match.end() :]).strip()
    return {
        "spend_date": local_today_iso(),
        "amount": amount,
        "category": category,
        "tags": tags,
        "notes": notes,
    }


def _strip_matches(text: str, patterns: list[re.Pattern[str]]) -> str:
    cleaned = text
    for pat in patterns:
        cleaned = pat.sub("", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def _resolve_date_token(token: str) -> str:
    low = token.lower()
    today = date.fromisoformat(local_today_iso())
    if low == "today":
        return today.isoformat()
    if low == "tomorrow":
        return (today + timedelta(days=1)).isoformat()
    return token


def _parse_planner(body: str, is_event: bool) -> dict[str, Any]:
    tags = [m.lower() for m in TAG_RE.findall(body)]
    prio_match = PRIORITY_RE.search(body)
    priority = "medium"
    if prio_match:
        raw_p = prio_match.group(1).lower()
        priority = "medium" if raw_p == "med" else raw_p

    rec_match = RECURRENCE_RE.search(body)
    recurrence_rule = rec_match.group(1).lower() if rec_match else None

    due_date: str | None = local_today_iso() if is_event else None
    start_at: str | None = None
    dt_match = AT_DATE_TIME_RE.search(body)
    if dt_match:
        due_date = _resolve_date_token(dt_match.group(1))
        if dt_match.group(2):
            hh, mm = dt_match.group(2).split(":")
            start_at = f"{due_date}T{int(hh):02d}:{int(mm):02d}:00"

    title = _strip_matches(body, [TAG_RE, PRIORITY_RE, RECURRENCE_RE, AT_DATE_TIME_RE])
    if not title:
        raise ValueError("Task/event title cannot be empty.")

    return {
        "title": title,
        "priority": priority,
        "due_date": due_date,
        "start_at": start_at,
        "is_event": is_event,
        "recurrence_rule": recurrence_rule,
        "tags": tags,
    }


def _parse_weird(body: str) -> dict[str, Any]:
    tags = sorted({m.lower() for m in TAG_RE.findall(body)})
    rating_match = RATING_RE.search(body)
    rating = int(rating_match.group(1)) if rating_match else None
    cleaned = _strip_matches(body, [TAG_RE])
    if not cleaned:
        raise ValueError("Weird entry cannot be empty.")

    payload: dict[str, Any] = {"note": cleaned}
    if rating is not None:
        payload["rating"] = rating

    return {
        "entry_date": local_today_iso(),
        "title": cleaned[:60],
        "payload": payload,
        "tags": tags,
    }


def parse_fitness_text(body: str, log_type: str) -> dict[str, Any]:
    """Parse quick food or workout strings like 'chicken bowl 550 kcal p35'."""
    kcal_match = FOOD_KCAL_RE.search(body)
    calories: float | None = float(kcal_match.group(1)) if kcal_match else None

    if calories is None:
        # Fallback: trailing standalone number, e.g. 'coffee 120'
        tail_num = re.search(r"\b(\d+(?:\.\d+)?)\s*$", body)
        if tail_num:
            calories = float(tail_num.group(1))
            body = body[: tail_num.start()].strip()

    if calories is None:
        raise ValueError("Include calories, e.g. 'f: chicken bowl 550 kcal p35' or 'wo: run 320 kcal 30m'.")

    p_m = MACRO_P_RE.search(body)
    c_m = MACRO_C_RE.search(body)
    f_m = MACRO_F_RE.search(body)
    d_m = DURATION_RE.search(body)

    name = _strip_matches(body, [FOOD_KCAL_RE, MACRO_P_RE, MACRO_C_RE, MACRO_F_RE, DURATION_RE])
    if not name:
        name = "Workout" if log_type == "workout" else "Quick Meal"

    return {
        "log_date": local_today_iso(),
        "log_type": log_type,
        "name": name,
        "calories": calories,
        "protein_g": float(p_m.group(1)) if p_m else 0.0,
        "carbs_g": float(c_m.group(1)) if c_m else 0.0,
        "fat_g": float(f_m.group(1)) if f_m else 0.0,
        "duration_min": float(d_m.group(1)) if d_m else 0.0,
    }


def parse_investment_text(body: str) -> dict[str, Any]:
    """Parse quick investment strings like 'buy AAPL 2@190' or 'div INFY 500'."""
    cleaned = body.strip()
    m_tx = INV_TX_RE.match(cleaned)
    if m_tx:
        return {
            "tx_type": m_tx.group(1).lower(),
            "symbol": m_tx.group(2).upper(),
            "quantity": float(m_tx.group(3)),
            "unit_price": float(m_tx.group(4)),
            "fees": float(m_tx.group(5) or 0.0),
            "tx_date": local_today_iso(),
        }
    m_div = INV_DIV_RE.match(cleaned)
    if m_div:
        raw_kind = m_div.group(1).lower()
        tx_type = "dividend" if raw_kind.startswith("div") else "interest"
        return {
            "tx_type": tx_type,
            "symbol": m_div.group(2).upper(),
            "quantity": 1.0,
            "unit_price": float(m_div.group(3)),
            "fees": 0.0,
            "tx_date": local_today_iso(),
        }
    raise ValueError("Format: 'i: buy AAPL 2@190', 'i: sell AAPL 1@210 fee 5', or 'i: div AAPL 25'.")


class QuickCaptureRouter:
    """Routes single-line natural/prefixed quick input to the target domain service."""

    def __init__(self, db_path: Path, crypto: CryptoService) -> None:
        self.db_path = db_path
        self.crypto = crypto

    def capture(self, raw_text: str, source: str = "app") -> dict[str, Any]:
        text = raw_text.strip()
        if not text:
            raise ValueError("Capture text cannot be empty.")

        if text.startswith("?"):
            from app.core.nl_copilot import answer_query

            res = answer_query(self.db_path, text)
            return {"module": "copilot", "action": res["intent"], "source": source, "record": res}

        prefix_match = re.match(r"^([a-zA-Z]+)\s*:\s*(.+)$", text)
        prefix = prefix_match.group(1).lower() if prefix_match else ""
        body = prefix_match.group(2).strip() if prefix_match else text

        if prefix in {"t", "todo", "task"}:
            item = planner_service.create_planner_item(self.db_path, _parse_planner(body, is_event=False))
            return {"module": "planner", "action": "created_task", "source": source, "record": item}

        if prefix in {"e", "event"}:
            item = planner_service.create_planner_item(self.db_path, _parse_planner(body, is_event=True))
            return {"module": "planner", "action": "created_event", "source": source, "record": item}

        if prefix in {"f", "food", "meal"}:
            from app.modules.fitness import service as fitness_service

            parsed = parse_fitness_text(body, log_type="intake")
            item = fitness_service.create_log(self.db_path, parsed)
            return {"module": "fitness", "action": "logged_intake", "source": source, "record": item}

        if prefix in {"wo", "workout", "ex"}:
            from app.modules.fitness import service as fitness_service

            parsed = parse_fitness_text(body, log_type="workout")
            item = fitness_service.create_log(self.db_path, parsed)
            return {"module": "fitness", "action": "logged_workout", "source": source, "record": item}

        if prefix in {"i", "inv", "invest"}:
            from app.modules.investments import service as inv_service

            parsed = parse_investment_text(body)
            item = inv_service.quick_record_transaction(self.db_path, parsed)
            return {"module": "investments", "action": f"recorded_{parsed['tx_type']}", "source": source, "record": item}

        if prefix in {"x", "exp", "spend"}:
            from app.modules.expenses import service as expense_service

            parsed = parse_expense_text(body)
            item = expense_service.create_expense(self.db_path, parsed)
            return {"module": "expenses", "action": "logged_expense", "source": source, "record": item}

        if prefix in {"stock", "watch", "watchlist", "alert"}:
            from app.modules.wishlist import stocks_service

            tags = [m.lower() for m in TAG_RE.findall(body)]
            cond = "above" if (">=" in body or ">" in body) else "below"
            cleaned_body = re.sub(r"[<>]=?\s*", " ", body)
            stripped = _strip_matches(cleaned_body, [TAG_RE, EXP_CAT_RE, PRIORITY_RE])
            amt_match = EXP_AMT_RE.search(stripped)
            alert_price = float(amt_match.group(1)) if amt_match else None
            name_part = (
                (stripped[: amt_match.start()] + " " + stripped[amt_match.end() :]).strip()
                if amt_match
                else stripped
            )
            if not name_part:
                raise ValueError("Provide a ticker symbol, e.g. 'stock: INFY <1550'.")
            symbol = name_part.split()[0].upper()
            stock_rec = stocks_service.add_stock_to_watchlist(
                self.db_path,
                {
                    "symbol": symbol,
                    "company_name": name_part,
                    "alert_condition": cond,
                    "alert_price": alert_price,
                    "tags": tags,
                },
            )
            return {"module": "stock-watchlists", "action": "added_stock_alert", "source": source, "record": stock_rec}

        if prefix in {"wish", "wl", "goal"}:
            from app.modules.wishlist import service as wish_service

            tags = [m.lower() for m in TAG_RE.findall(body)]
            cat_match = EXP_CAT_RE.search(body)
            raw_cat = cat_match.group(1).lower() if cat_match else "purchase"
            cat_map = {
                "purchase": "purchase",
                "shop": "purchase",
                "trip": "trip",
                "travel": "trip",
                "stock": "stock",
                "stocks": "stock",
                "experience": "experience",
                "other": "other",
            }
            cat = cat_map.get(raw_cat, "purchase")
            prio_match = PRIORITY_RE.search(body)
            prio = "medium" if not prio_match else ("medium" if prio_match.group(1).lower() == "med" else prio_match.group(1).lower())
            stripped = _strip_matches(body, [TAG_RE, EXP_CAT_RE, PRIORITY_RE])
            amt_match = EXP_AMT_RE.search(stripped)
            est = float(amt_match.group(1)) if amt_match else 0.0
            title = (
                (stripped[: amt_match.start()] + " " + stripped[amt_match.end() :]).strip()
                if amt_match
                else stripped
            )
            if not title:
                raise ValueError("Wish title cannot be empty.")
            symbol = title.split()[0].upper() if cat == "stock" else ""
            if cat == "stock":
                from app.modules.wishlist import stocks_service

                stock_rec = stocks_service.add_stock_to_watchlist(
                    self.db_path,
                    {
                        "symbol": symbol,
                        "company_name": title,
                        "alert_condition": "below",
                        "alert_price": est if est > 0 else None,
                        "tags": tags,
                    },
                )
                return {"module": "stock-watchlists", "action": "added_stock_alert", "source": source, "record": stock_rec}
            item = wish_service.create_wish(
                self.db_path,
                {
                    "title": title,
                    "category": cat,
                    "priority": prio,
                    "estimated_cost": est,
                    "symbol": symbol,
                    "target_buy_price": est if (cat == "stock" and est > 0) else None,
                    "tags": tags,
                },
            )
            return {"module": "wishlist", "action": "added_wish", "source": source, "record": item}

        # Explicit w:/weird: OR default fallback -> Weird Section brain dump
        weird_body = body if prefix in {"w", "weird", "note"} else text
        entry = weird_service.create_entry(self.db_path, self.crypto, _parse_weird(weird_body))
        return {"module": "weird", "action": "created_entry", "source": source, "record": entry}
