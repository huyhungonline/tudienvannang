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


DIVERGENCE_LOOKBACK = 40   # sessions searched for the two latest swing points
PIVOT_WINDOW = 3           # a swing point beats this many sessions on each side
MIN_PIVOT_GAP = 5          # ignore swing pairs closer than this (noise)


def rsi_series(closes: list[float], period: int = 14) -> list[float | None]:
    """Wilder RSI aligned with `closes`; None until `period` changes exist."""
    out: list[float | None] = [None] * len(closes)
    if len(closes) <= period:
        return out
    gains = losses = 0.0
    for i in range(1, period + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0.0)
        losses += max(-d, 0.0)
    avg_gain, avg_loss = gains / period, losses / period

    def value() -> float:
        return 100.0 if avg_loss == 0 else 100 - 100 / (1 + avg_gain / avg_loss)

    out[period] = value()
    for i in range(period + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(d, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-d, 0.0)) / period
        out[i] = value()
    return out


def ema_series(values: list[float], period: int) -> list[float]:
    k = 2 / (period + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def macd_series(closes: list[float]) -> list[float | None]:
    """MACD line (EMA12 - EMA26); None until 26 closes exist."""
    if len(closes) < 26:
        return [None] * len(closes)
    fast, slow = ema_series(closes, 12), ema_series(closes, 26)
    return [None if i < 25 else fast[i] - slow[i] for i in range(len(closes))]


def find_divergence(prices: list[float], indicator: list[float | None]) -> str | None:
    """"bullish" / "bearish" / None from the two latest swing lows / highs.

    Bearish (phân kỳ âm): price makes a higher high while the indicator makes a
    lower high. Bullish (phân kỳ dương): price makes a lower low while the
    indicator makes a higher low. When both appear, the more recent wins.
    """
    n = len(prices)
    start = max(PIVOT_WINDOW, n - DIVERGENCE_LOOKBACK)
    highs, lows = [], []
    for i in range(start, n - PIVOT_WINDOW):
        window = prices[i - PIVOT_WINDOW:i + PIVOT_WINDOW + 1]
        if indicator[i] is None:
            continue
        if prices[i] == max(window) and window.count(prices[i]) == 1:
            highs.append(i)
        if prices[i] == min(window) and window.count(prices[i]) == 1:
            lows.append(i)

    found: list[tuple[int, str]] = []
    if len(highs) >= 2:
        a, b = highs[-2], highs[-1]
        if b - a >= MIN_PIVOT_GAP and prices[b] > prices[a] and indicator[b] < indicator[a]:
            found.append((b, "bearish"))
    if len(lows) >= 2:
        a, b = lows[-2], lows[-1]
        if b - a >= MIN_PIVOT_GAP and prices[b] < prices[a] and indicator[b] > indicator[a]:
            found.append((b, "bullish"))
    return max(found)[1] if found else None


def divergence_signals(closes: list[float]) -> dict[str, str | None]:
    return {
        "rsi": find_divergence(closes, rsi_series(closes)),
        "macd": find_divergence(closes, macd_series(closes)),
    }


def trend_signals(price: float, ma: dict[str, float | None]) -> dict[str, str | None]:
    """Short- and medium-term trend from price/MA alignment.

    short  : up if price > MA20 and MA5 > MA20, down if both are below, else sideways.
    medium : up if price > MA50 and MA50 > MA200, down if both are below, else sideways.
    None when a needed average is unavailable. Indicative only, not advice.
    """
    def classify(above_ref: bool, ref_above_base: bool, below_ref: bool, ref_below_base: bool) -> str:
        if above_ref and ref_above_base:
            return "up"
        if below_ref and ref_below_base:
            return "down"
        return "sideways"

    short = medium = None
    if ma.get("5") is not None and ma.get("20") is not None:
        short = classify(price > ma["20"], ma["5"] > ma["20"], price < ma["20"], ma["5"] < ma["20"])
    if ma.get("50") is not None and ma.get("200") is not None:
        medium = classify(price > ma["50"], ma["50"] > ma["200"], price < ma["50"], ma["50"] < ma["200"])
    return {"short": short, "medium": medium}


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
        ma = moving_averages(closes)
        return {
            "price": price,
            "previous": previous,
            "change": change,
            # Yields move in basis points; everything else in percent.
            "changePercent": (change / previous * 100) if (change is not None and previous and not is_yield) else None,
            "changeBps": round(change * 100, 1) if (change is not None and is_yield) else None,
            "ma": ma,
            "trend": trend_signals(price, ma),
            "divergence": divergence_signals(closes),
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
