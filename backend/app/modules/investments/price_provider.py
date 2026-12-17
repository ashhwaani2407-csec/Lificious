"""Market price adapter with exchange suffix resolution and currency validation."""

from __future__ import annotations

import httpx


class MarketPriceProvider:
    """Fetches currency-matched spot prices from Yahoo Finance chart API with safe fallback."""

    YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"

    @classmethod
    def _query_yahoo(cls, client: httpx.Client, symbol: str) -> tuple[float, str] | None:
        try:
            resp = client.get(
                cls.YAHOO_CHART_URL.format(symbol=symbol),
                params={"interval": "1d", "range": "1d"},
            )
            resp.raise_for_status()
            meta = resp.json()["chart"]["result"][0]["meta"]
            price = meta.get("regularMarketPrice") or meta.get("previousClose")
            quote_ccy = (meta.get("currency") or "").upper()
            if price is None:
                return None
            return float(price), quote_ccy
        except Exception:
            return None

    @classmethod
    def _candidate_symbols(cls, symbol: str, tax_category: str, currency: str, country_code: str) -> list[str]:
        sym = symbol.strip().upper()
        if not sym or any(ch in sym for ch in ("!", " ")):
            return []
        if "." in sym or "=" in sym or "-" in sym:
            return [sym]
        if tax_category == "crypto":
            return [f"{sym}-USD", sym]
        if tax_category in {"fd", "real_estate", "commodity"}:
            return []
        if tax_category == "equity" and (currency.upper() == "INR" or country_code.upper() == "IN"):
            # Try NSE and BSE before global ticker so INFY resolves to INFY.NS (INR) rather than US ADR (USD).
            return [f"{sym}.NS", f"{sym}.BO", sym]
        if tax_category == "equity":
            return [sym]
        return []

    @classmethod
    def fetch_price(
        cls,
        symbol: str,
        currency: str = "INR",
        tax_category: str = "equity",
        country_code: str = "IN",
    ) -> float | None:
        """Fetch latest spot price converted/validated to target currency, or None."""
        candidates = cls._candidate_symbols(symbol, tax_category, currency, country_code)
        if not candidates:
            return None

        target_ccy = currency.strip().upper()
        try:
            with httpx.Client(timeout=4.0, headers={"User-Agent": "LifeOS/0.1"}) as client:
                for cand in candidates:
                    hit = cls._query_yahoo(client, cand)
                    if not hit:
                        continue
                    raw_price, quote_ccy = hit
                    if not quote_ccy or quote_ccy == target_ccy:
                        return round(raw_price, 4)
                    if quote_ccy == "USD" and target_ccy == "INR":
                        fx = cls._query_yahoo(client, "USDINR=X")
                        if fx:
                            return round(raw_price * fx[0], 4)
                    if quote_ccy == "INR" and target_ccy == "USD":
                        fx = cls._query_yahoo(client, "USDINR=X")
                        if fx and fx[0] > 0:
                            return round(raw_price / fx[0], 4)
        except Exception:
            return None
        return None
