#!/usr/bin/env python3
"""
Update legal-pages/data/prices.json from public, keyless grocery price sources
(currently Open Food Facts Open Prices API) for deployment on Cloudflare Pages.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import statistics
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional

OPEN_PRICES_API = "https://prices.openfoodfacts.org/api/v1/prices"
USER_AGENT = "SavorPriceCatalogUpdater/1.0 (+https://kosions.com)"
OUTPUT_PATH = Path(os.environ.get("PRICE_CATALOG_OUTPUT", "legal-pages/data/prices.json"))
REQUEST_TIMEOUT = 15

CATEGORY_QUERIES: Dict[str, List[str]] = {
    "milk": ["en:milks", "en:whole-milks"],
    "eggs": ["en:eggs"],
    "yogurt": ["en:yogurts"],
    "cheese_butter": ["en:butters", "en:cheeses"],
    "bread_toast": ["en:breads", "en:sliced-breads"],
    "noodles_pasta": ["en:pastas", "en:noodles"],
    "rice": ["en:rices"],
    "cereal_oats": ["en:oat-flakes", "en:breakfast-cereals"],
    "chicken_breast": ["en:chicken-breasts", "en:chickens"],
    "pork": ["en:pork"],
    "beef": ["en:beef"],
    "salmon": ["en:salmons"],
    "shrimp": ["en:shrimps"],
    "tofu": ["en:tofu"],
    "tomato": ["en:tomatoes"],
    "potato": ["en:potatoes"],
    "carrot": ["en:carrots"],
    "onion": ["en:onions"],
    "apple": ["en:apples"],
    "banana": ["en:bananas"],
    "broccoli": ["en:broccolis"],
    "spinach": ["en:spinaches"],
    "soy_sauce": ["en:soy-sauces"],
    "cooking_oil": ["en:olive-oils", "en:vegetable-oils"],
    "juice_tea": ["en:orange-juices", "en:fruit-juices"],
    "coffee_beans": ["en:coffees"],
}

CURRENCIES = ["USD", "CNY"]


def fetch_open_prices_median(currency: str, category_tag: str, page_size: int = 30) -> Optional[float]:
    params = urllib.parse.urlencode(
        {
            "currency": currency,
            "product_category_tag": category_tag,
            "order_by": "-date",
            "size": str(page_size),
        }
    )
    url = f"{OPEN_PRICES_API}?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})

    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"[warn] Open Prices request failed ({currency}, {category_tag}): {exc}")
        return None

    items = payload.get("items") or []
    prices: List[float] = []
    for item in items:
        price = item.get("price")
        if isinstance(price, (int, float)) and 0.1 <= price <= 500:
            prices.append(float(price))

    if len(prices) < 3:
        return None

    prices.sort()
    median = statistics.median(prices)
    return round(float(median), 2)


def load_existing(path: Path) -> Dict:
    if not path.exists():
        return {"prices": {}, "regionMultipliers": {"CN": 1.0, "US": 1.0}}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"prices": {}, "regionMultipliers": {"CN": 1.0, "US": 1.0}}


def main() -> None:
    today = dt.date.today()
    existing = load_existing(OUTPUT_PATH)
    existing_prices: Dict[str, Dict[str, float]] = existing.get("prices") or {}
    updated_prices: Dict[str, Dict[str, float]] = {}

    updated_count = 0
    for currency in CURRENCIES:
        bucket = dict(existing_prices.get(currency) or {})
        for key, tags in CATEGORY_QUERIES.items():
            found: Optional[float] = None
            for tag in tags:
                found = fetch_open_prices_median(currency=currency, category_tag=tag)
                if found is not None:
                    break
            if found is not None:
                bucket[key] = found
                updated_count += 1
        if bucket:
            updated_prices[currency] = dict(sorted(bucket.items()))

    output = {
        "version": today.strftime("%Y-%m"),
        "updatedAt": today.isoformat(),
        "sourceLabel": "Open Prices 公开零售中位价",
        "prices": updated_prices,
        "regionMultipliers": existing.get("regionMultipliers") or {"CN": 1.0, "US": 1.0},
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[ok] Wrote {OUTPUT_PATH} ({updated_count} live category medians updated)")


if __name__ == "__main__":
    main()
