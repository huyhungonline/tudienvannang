"""Market overview for the admin dashboard: gold, silver, dollar index, oil and
US Treasury yields, in that display order.

Quotes come from Yahoo Finance's public chart endpoint (no API key). They are
delayed and unofficial, so the response carries each quote's own timestamp and
the page labels them as indicative. Results are cached briefly so many admins
refreshing never multiply upstream requests, and a failed refresh falls back to
the last good data instead of blanking the page.
"""
import asyncio
import logging
import time

import httpx

logger = logging.getLogger(__name__)

# (group id, group title, [(symbol, label, unit, is_yield)])
GROUPS = [
    ("gold", "Vàng", [("GC=F", "Vàng (Gold futures)", "USD/oz", False)]),
    ("silver", "Bạc", [("SI=F", "Bạc (Silver futures)", "USD/oz", False)]),
    ("dxy", "Chỉ số Dollar (DXY)", [("DX-Y.NYB", "US Dollar Index", "điểm", False)]),
    ("oil", "Dầu mỏ", [
        ("CL=F", "Dầu WTI", "USD/thùng", False),
        ("BZ=F", "Dầu Brent", "USD/thùng", False),
    ]),
    ("yields", "Lợi suất trái phiếu chính phủ Mỹ", [
        ("^IRX", "Kỳ hạn 3 tháng", "%", True),
        ("^FVX", "Kỳ hạn 5 năm", "%", True),
        ("^TNX", "Kỳ hạn 10 năm", "%", True),
        ("^TYX", "Kỳ hạn 30 năm", "%", True),
    ]),
]

MA_PERIODS = (5, 10, 20, 50, 200)
CACHE_TTL = 60
# A forced refresh still reuses data fetched this recently, so a stuck or
# spammed button cannot hammer the upstream service.
MIN_REFRESH_INTERVAL = 5
_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
_cache: tuple[float, dict] | None = None
_lock = asyncio.Lock()


def moving_averages(closes: list[float]) -> dict[str, float | None]:
    """Simple moving average of the last N daily closes; None if fewer than N."""
    return {
        str(n): (sum(closes[-n:]) / n if len(closes) >= n else None)
        for n in MA_PERIODS
    }


async def _fetch_quote(client: httpx.AsyncClient, symbol: str, is_yield: bool) -> dict | None:
    try:
        resp = await client.get(_URL.format(symbol=symbol), params={"range": "1y", "interval": "1d"})
        resp.raise_for_status()
        result = resp.json()["chart"]["result"][0]
        meta = result["meta"]
        price = meta["regularMarketPrice"]
        closes = [c for c in result["indicators"]["quote"][0]["close"] if c is not None]
        previous = closes[-2] if len(closes) >= 2 else meta.get("chartPreviousClose")
        change = price - previous if previous is not None else None
        return {
            "price": price,
            "previous": previous,
            "change": change,
            # Yields move in basis points; everything else in percent.
            "changePercent": (change / previous * 100) if (change is not None and previous and not is_yield) else None,
            "changeBps": round(change * 100, 1) if (change is not None and is_yield) else None,
            "ma": moving_averages(closes),
            "asOf": meta.get("regularMarketTime"),
        }
    except Exception as e:
        logger.warning("Market quote %s failed: %s", symbol, e)
        return None


async def _build() -> dict:
    async with httpx.AsyncClient(timeout=10, headers={"User-Agent": "Mozilla/5.0"}) as client:
        jobs = [(g, item) for g in GROUPS for item in g[2]]
        quotes = await asyncio.gather(*[_fetch_quote(client, item[0], item[3]) for _, item in jobs])
    by_symbol = {item[0]: q for (_, item), q in zip(jobs, quotes)}
    return {
        "fetchedAt": int(time.time()),
        "groups": [
            {
                "id": gid,
                "title": title,
                "items": [
                    {"symbol": sym, "label": label, "unit": unit, "isYield": is_yield,
                     "quote": by_symbol[sym]}
                    for sym, label, unit, is_yield in items
                ],
            }
            for gid, title, items in GROUPS
        ],
    }


async def get_overview(force: bool = False) -> dict:
    global _cache
    max_age = MIN_REFRESH_INTERVAL if force else CACHE_TTL
    if _cache and time.monotonic() - _cache[0] < max_age:
        return _cache[1]
    async with _lock:
        if _cache and time.monotonic() - _cache[0] < max_age:
            return _cache[1]
        data = await _build()
        has_data = any(i["quote"] for g in data["groups"] for i in g["items"])
        if not has_data and _cache:
            return _cache[1]  # upstream down: keep showing the last good data
        if has_data:
            _cache = (time.monotonic(), data)
        return data
