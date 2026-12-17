"""Food lookup adapter interface with offline preset priority and OpenFoodFacts support."""

from __future__ import annotations

from typing import Any

import httpx


class OpenFoodFactsAdapter:
    """Optional external food search adapter with strict timeout and graceful fallback."""

    SEARCH_URL = "https://world.openfoodfacts.org/cgi/search.pl"

    @classmethod
    def search(cls, query: str, limit: int = 5) -> list[dict[str, Any]]:
        if not query.strip():
            return []
        try:
            with httpx.Client(timeout=3.5) as client:
                resp = client.get(
                    cls.SEARCH_URL,
                    params={
                        "search_terms": query,
                        "search_simple": 1,
                        "action": "process",
                        "json": 1,
                        "page_size": limit,
                    },
                )
                resp.raise_for_status()
                products = resp.json().get("products") or []
        except Exception:
            return []

        results: list[dict[str, Any]] = []
        for prod in products:
            nutr = prod.get("nutriments") or {}
            kcal = nutr.get("energy-kcal_100g") or nutr.get("energy-kcal")
            name = (prod.get("product_name") or "").strip()
            if not name or kcal is None:
                continue
            results.append({
                "source": "openfoodfacts",
                "name": name,
                "calories": round(float(kcal), 1),
                "protein_g": round(float(nutr.get("proteins_100g") or 0.0), 1),
                "carbs_g": round(float(nutr.get("carbohydrates_100g") or 0.0), 1),
                "fat_g": round(float(nutr.get("fat_100g") or 0.0), 1),
                "serving_label": "100g",
            })
        return results
