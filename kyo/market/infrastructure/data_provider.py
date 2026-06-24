"""KYO — Market data service for the "Contexto de mercado" card.

Provides live FX market context for {USD,EUR,JPY,GBP}/PEN from Twelve Data,
with an ExchangeRate-API spot fallback and a final mock fallback so the UI
never breaks. The Twelve Data API key is read from the TWELVE_DATA_API_KEY
environment variable and is NEVER sent to the frontend — this module runs
server-side only.

Returned object (camelCase, JSON-ready for the JS frontend):

    {
      "pair", "base", "quote", "label",
      "spot", "intradayLow", "intradayHigh", "intradayRangeLabel",
      "realizedVolatility", "bidAsk", "bidAskSource",
      "liquidity", "session", "marketStatus",
      "source", "lastUpdated", "isFallback", "warnings"
    }

Real API values:  spot, intradayLow/High, bidAsk (when quote provides it).
Calculated:       realizedVolatility, intradayRangeLabel, liquidity,
                  session, marketStatus.
Proxy (MVP):      bidAsk may be a (high-low) proxy; liquidity is derived.
"""

from __future__ import annotations

import json
import math
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

# --------------------------------------------------------------------------- #
# Configuration (tweak these constants without touching the logic)
# --------------------------------------------------------------------------- #
TWELVE_DATA_BASE = "https://api.twelvedata.com"
FALLBACK_BASE = "https://open.er-api.com/v6/latest"
# Free, no-key, unlimited CDN currency API with historical data (day-over-day change).
CURRENCY_API = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{date}/v1/currencies/usd.json"
HTTP_TIMEOUT = 6  # seconds
CACHE_TTL = 60    # seconds — do not hit the API on every request
INTERVAL = "5min"
OUTPUTSIZE = 100

# Lima is UTC-5 year-round (no DST).
LIMA_OFFSET_HOURS = -5

# Realized-volatility annualization. 5-min bars: 288 per 24h, ~252 trading days.
PERIODS_PER_YEAR = 252 * 288
MIN_CLOSES_FOR_VOL = 5

# Realized-volatility thresholds (annualized %), used for marketStatus.
VOL_ESTABLE_MAX = 3.0      # < 3   -> Estable
VOL_VOLATIL_MAX = 8.0      # < 8   -> Volátil
VOL_ALTA_MAX = 15.0        # < 15  -> Alta volatilidad ; >= 15 -> Crisis

# Liquidity thresholds on RELATIVE bid-ask (bidAsk / spot), pair-agnostic.
LIQ_ALTA_REL_MAX = 0.0004
LIQ_ALTA_VOL_MAX = 5.0
LIQ_MEDIA_REL_MAX = 0.0010
LIQ_MEDIA_VOL_MAX = 10.0

SUPPORTED_PAIRS = {
    "USD/PEN": {"base": "USD", "quote": "PEN", "label": "Dólar estadounidense", "symbol": "USD/PEN"},
    "EUR/PEN": {"base": "EUR", "quote": "PEN", "label": "Euro", "symbol": "EUR/PEN"},
    "JPY/PEN": {"base": "JPY", "quote": "PEN", "label": "Yen japonés", "symbol": "JPY/PEN"},
    "GBP/PEN": {"base": "GBP", "quote": "PEN", "label": "Libra esterlina", "symbol": "GBP/PEN"},
}

_CACHE: dict[str, tuple[float, dict]] = {}


def _log(*args):
    print("[market_data]", *args, file=sys.stderr)


def _api_key() -> str | None:
    key = os.environ.get("TWELVE_DATA_API_KEY", "").strip()
    return key or None


# --------------------------------------------------------------------------- #
# Pair helpers
# --------------------------------------------------------------------------- #
def normalize_pair(pair) -> str | None:
    """Normalize 'USD-PEN' / 'USDPEN' / 'usd/pen' -> 'USD/PEN'.

    Returns the canonical symbol if supported, else None.
    """
    if not pair:
        return None
    raw = str(pair).upper().strip().replace("-", "/").replace("_", "/").replace(" ", "")
    if "/" not in raw and len(raw) == 6:
        raw = raw[:3] + "/" + raw[3:]
    return raw if raw in SUPPORTED_PAIRS else None


def get_supported_pairs() -> list[dict]:
    """List of supported pairs for the frontend dropdown."""
    return [
        {"symbol": s, "base": c["base"], "quote": c["quote"], "label": c["label"]}
        for s, c in SUPPORTED_PAIRS.items()
    ]


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #
_SSL_CONTEXT: ssl.SSLContext | None = None


def _ssl_context() -> ssl.SSLContext | None:
    """A verified SSL context, preferring certifi's CA bundle (fixes the common
    macOS 'unable to get local issuer certificate' problem)."""
    global _SSL_CONTEXT
    if _SSL_CONTEXT is not None:
        return _SSL_CONTEXT
    try:
        import certifi
        _SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        try:
            _SSL_CONTEXT = ssl.create_default_context()
        except Exception:
            _SSL_CONTEXT = None
    return _SSL_CONTEXT


_BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
               "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")


def _http_get_text(url: str) -> str | None:
    req = urllib.request.Request(url, headers={"User-Agent": _BROWSER_UA})
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT, context=_ssl_context()) as resp:
            return resp.read().decode("utf-8", "replace")
    except Exception as exc:
        # On Windows, SSL cert errors are wrapped in URLError — unwrap to detect them.
        _reason = getattr(exc, "reason", exc)
        if isinstance(_reason, ssl.SSLError) or isinstance(exc, ssl.SSLError):
            try:
                ctx = ssl._create_unverified_context()
                with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT, context=ctx) as resp:
                    return resp.read().decode("utf-8", "replace")
            except Exception as exc2:
                _log("HTTP GET failed (unverified):", url.split("?")[0], "->", repr(exc2))
                return None
        _log("HTTP GET failed:", url.split("?")[0], "->", repr(exc))
        return None


def _http_get_text_h(url: str, headers: dict) -> str | None:
    """Like _http_get_text but with extra request headers (e.g. Origin/Referer
    some fintech APIs require). Falls back to unverified SSL on cert errors."""
    hdrs = {"User-Agent": _BROWSER_UA, "Accept": "application/json"}
    hdrs.update(headers or {})
    req = urllib.request.Request(url, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT, context=_ssl_context()) as resp:
            return resp.read().decode("utf-8", "replace")
    except Exception as exc:
        _reason = getattr(exc, "reason", exc)
        if isinstance(_reason, ssl.SSLError) or isinstance(exc, ssl.SSLError):
            try:
                ctx = ssl._create_unverified_context()
                with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT, context=ctx) as resp:
                    return resp.read().decode("utf-8", "replace")
            except Exception as exc2:
                _log("HTTP GET failed (unverified):", url.split("?")[0], "->", repr(exc2))
                return None
        _log("HTTP GET failed:", url.split("?")[0], "->", repr(exc))
        return None


def _http_get_json(url: str) -> dict | None:
    txt = _http_get_text(url)
    if txt is None:
        return None
    try:
        return json.loads(txt)
    except (json.JSONDecodeError, ValueError):
        return None


def _http_get_json_h(url: str, headers: dict) -> dict | None:
    txt = _http_get_text_h(url, headers)
    if txt is None:
        return None
    try:
        return json.loads(txt)
    except (json.JSONDecodeError, ValueError):
        return None


def fetch_twelve_data_time_series(pair: str, api_key: str | None = None) -> dict | None:
    """Raw Twelve Data time_series response, or None on failure."""
    api_key = api_key or _api_key()
    if not api_key:
        return None
    qs = urllib.parse.urlencode({
        "symbol": pair, "interval": INTERVAL, "outputsize": OUTPUTSIZE, "apikey": api_key,
    })
    data = _http_get_json(f"{TWELVE_DATA_BASE}/time_series?{qs}")
    if not data or data.get("status") == "error" or "values" not in data:
        if data and data.get("status") == "error":
            _log("TwelveData time_series error:", data.get("message"))
        return None
    return data


def fetch_twelve_data_quote(pair: str, api_key: str | None = None) -> dict | None:
    """Raw Twelve Data quote response (may carry bid/ask), or None."""
    api_key = api_key or _api_key()
    if not api_key:
        return None
    qs = urllib.parse.urlencode({"symbol": pair, "apikey": api_key})
    data = _http_get_json(f"{TWELVE_DATA_BASE}/quote?{qs}")
    if not data or data.get("status") == "error":
        return None
    return data


def fetch_currency_api_spot(pair: str) -> float | None:
    """Fresh spot for a PEN pair from the free CDN currency-api (no key, no limit,
    Cloudflare-backed). Preferred over ExchangeRate-API, which updates ~once/day
    and can lag the real rate by several cents."""
    cfg = SUPPORTED_PAIRS.get(pair)
    if not cfg:
        return None
    rates, _ = _currency_api_rates("latest")
    if not rates:
        return None
    base = cfg["base"].lower()
    pen = rates.get("pen")
    x = 1.0 if base == "usd" else rates.get(base)
    if not pen or not x:
        return None
    spot = pen / x
    return spot if spot > 0 else None


def fetch_fallback_spot(pair: str) -> float | None:
    """Spot for `pair` via ExchangeRate-API open endpoint (rates.PEN). Note: this
    source updates ~once/day; prefer fetch_currency_api_spot for a fresh rate."""
    cfg = SUPPORTED_PAIRS.get(pair)
    if not cfg:
        return None
    data = _http_get_json(f"{FALLBACK_BASE}/{cfg['base']}")
    if not data or data.get("result") != "success":
        return None
    rate = (data.get("rates") or {}).get("PEN")
    try:
        rate = float(rate)
        return rate if rate > 0 else None
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------------- #
# Parsing & calculations (pure, unit-testable)
# --------------------------------------------------------------------------- #
def parse_twelve_data_time_series(data: dict) -> list[dict]:
    """Parse Twelve Data 'values' into chronologically-sorted numeric candles."""
    values = (data or {}).get("values") or []
    candles = []
    for v in values:
        try:
            candles.append({
                "datetime": v.get("datetime"),
                "open": float(v["open"]),
                "high": float(v["high"]),
                "low": float(v["low"]),
                "close": float(v["close"]),
            })
        except (KeyError, TypeError, ValueError):
            continue
    # Twelve Data returns newest-first; sort ascending by datetime string (ISO).
    candles.sort(key=lambda c: c["datetime"] or "")
    return candles


def _latest_trading_day(candles: list[dict]) -> list[dict]:
    if not candles:
        return []
    last_day = (candles[-1]["datetime"] or "")[:10]
    same_day = [c for c in candles if (c["datetime"] or "")[:10] == last_day]
    return same_day or candles


def calculate_intraday_range(candles: list[dict]):
    """(low, high, 'low – high') over the latest trading day. Range is None-safe."""
    day = _latest_trading_day(candles)
    if not day:
        return None, None, "No disponible"
    low = min(c["low"] for c in day)
    high = max(c["high"] for c in day)
    return low, high, f"{low:.4f} – {high:.4f}"


def calculate_realized_volatility(closes: list[float]):
    """Annualized realized vol (%) from log returns. None if < MIN_CLOSES_FOR_VOL."""
    closes = [c for c in closes if isinstance(c, (int, float)) and c > 0]
    if len(closes) < MIN_CLOSES_FOR_VOL:
        return None
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
    if len(rets) < 2:
        return None
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    std = math.sqrt(var)
    return round(std * math.sqrt(PERIODS_PER_YEAR) * 100, 2)


def calculate_market_status(realized_vol) -> str:
    if realized_vol is None:
        return "No disponible"
    if realized_vol < VOL_ESTABLE_MAX:
        return "Estable"
    if realized_vol < VOL_VOLATIL_MAX:
        return "Volátil"
    if realized_vol < VOL_ALTA_MAX:
        return "Alta volatilidad"
    return "Crisis"


def calculate_liquidity(bid_ask, spot, realized_vol) -> str:
    """Pair-aware liquidity from RELATIVE bid-ask (bidAsk/spot) + realized vol."""
    if bid_ask is None or not spot or realized_vol is None:
        return "No disponible"
    rel = bid_ask / spot if spot else float("inf")
    if rel <= LIQ_ALTA_REL_MAX and realized_vol < LIQ_ALTA_VOL_MAX:
        return "Alta"
    if rel <= LIQ_MEDIA_REL_MAX and realized_vol < LIQ_MEDIA_VOL_MAX:
        return "Media"
    return "Baja"


def _lima_now() -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=LIMA_OFFSET_HOURS)


def calculate_lima_session(now: datetime | None = None) -> str:
    """Trading session label by America/Lima local hour."""
    h = (now or _lima_now()).hour
    if 6 <= h < 12:
        return "Mañana · Lima"
    if 12 <= h < 18:
        return "Tarde · Lima"
    if 18 <= h < 24:
        return "Noche · Lima"
    return "Overnight"


def _lima_iso(now: datetime | None = None) -> str:
    now = now or _lima_now()
    return now.replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%S") + "-05:00"


def format_fx_value(value, pair: str) -> str:
    """Format an FX value; JPY/PEN needs more decimals (small magnitude)."""
    if value is None:
        return "No disponible"
    try:
        value = float(value)
    except (TypeError, ValueError):
        return "No disponible"
    decimals = 6 if pair == "JPY/PEN" else 4
    return f"{value:.{decimals}f}"


def _extract_quote_bid_ask(quote: dict | None):
    """Return (bidAsk, source) from a Twelve Data quote, else (None, None)."""
    if not quote:
        return None, None
    try:
        bid = quote.get("bid")
        ask = quote.get("ask")
        if bid is not None and ask is not None:
            bid, ask = float(bid), float(ask)
            if ask >= bid > 0:
                return round(ask - bid, 8), "api"
    except (TypeError, ValueError):
        pass
    return None, None


# --------------------------------------------------------------------------- #
# Yahoo Finance (free, no key) — intraday FX bars + commodity/index quotes
# --------------------------------------------------------------------------- #
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart"
YAHOO_CHART_ALT = "https://query2.finance.yahoo.com/v8/finance/chart"
YAHOO_PAIR_SYMBOL = {
    "USD/PEN": "USDPEN=X", "EUR/PEN": "EURPEN=X",
    "JPY/PEN": "JPYPEN=X", "GBP/PEN": "GBPPEN=X",
}

# Top-bar commodity ticker (Yahoo Finance futures, free/no-key).
# Copper HG=F → USD/lb, Gold GC=F → USD/oz, Brent BZ=F → USD/bbl.
YAHOO_COMMODITIES = [
    {"sym": "Cobre", "yahoo": "HG=F", "scale": 1.0, "decimals": 2, "unit": " $/lb"},
    {"sym": "Oro",   "yahoo": "GC=F", "scale": 1.0, "decimals": 0, "unit": " $/oz", "sep": True},
    {"sym": "Brent", "yahoo": "BZ=F", "scale": 1.0, "decimals": 2, "unit": " $/bbl"},
]

_TICKER_CACHE: dict = {"t": 0.0, "data": None}


def _yahoo_chart(symbol: str, interval: str, range_: str) -> dict | None:
    qs = urllib.parse.urlencode({"interval": interval, "range": range_})
    sym = urllib.parse.quote(symbol)
    data = _http_get_json(f"{YAHOO_CHART}/{sym}?{qs}")
    if data is None:
        data = _http_get_json(f"{YAHOO_CHART_ALT}/{sym}?{qs}")
    return data


def parse_yahoo_candles(data: dict) -> list[dict]:
    """Parse a Yahoo chart response into chronologically-sorted numeric candles."""
    try:
        result = data["chart"]["result"][0]
        ts = result.get("timestamp") or []
        q = result["indicators"]["quote"][0]
        o, h, lo, c = q.get("open", []), q.get("high", []), q.get("low", []), q.get("close", [])
    except (KeyError, TypeError, IndexError):
        return []
    candles = []
    for i in range(len(ts)):
        try:
            if None in (o[i], h[i], lo[i], c[i]):
                continue
            dt = datetime.fromtimestamp(ts[i], timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            candles.append({"datetime": dt, "open": float(o[i]), "high": float(h[i]),
                            "low": float(lo[i]), "close": float(c[i])})
        except (IndexError, TypeError, ValueError):
            continue
    candles.sort(key=lambda x: x["datetime"])
    return candles


def fetch_yahoo_intraday(pair: str) -> list[dict] | None:
    """Intraday 5-min candles for a PEN pair via Yahoo, or None."""
    symbol = YAHOO_PAIR_SYMBOL.get(pair)
    if not symbol:
        return None
    candles = parse_yahoo_candles(_yahoo_chart(symbol, "5m", "1d") or {})
    return candles or None


def fetch_yahoo_quote(symbol: str) -> dict | None:
    """Latest price + daily change% for any Yahoo symbol, or None."""
    data = _yahoo_chart(symbol, "1d", "5d")
    try:
        meta = data["chart"]["result"][0]["meta"]
        price = float(meta["regularMarketPrice"])
        prev = meta.get("chartPreviousClose") or meta.get("previousClose")
        change_pct = round((price - float(prev)) / float(prev) * 100, 2) if prev else None
        return {"price": price, "changePct": change_pct}
    except (KeyError, TypeError, ValueError, IndexError):
        return None


def _format_ticker_px(value: float, item: dict) -> str:
    d = item.get("decimals", 2)
    s = f"{value:,.{d}f}" if item.get("sep") else f"{value:.{d}f}"
    return s + item.get("unit", "")


def compute_dxy(rates: dict):
    """US Dollar Index from the standard 6-currency basket (real, computed)."""
    try:
        eurusd, gbpusd = 1.0 / rates["EUR"], 1.0 / rates["GBP"]
        dxy = (50.14348112 * eurusd ** -0.576 * rates["JPY"] ** 0.136
               * gbpusd ** -0.119 * rates["CAD"] ** 0.091
               * rates["SEK"] ** 0.042 * rates["CHF"] ** 0.036)
        return round(dxy, 2) if dxy > 0 else None
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None


_CDN_CACHE: dict = {}


def _currency_api_rates(date: str = "latest"):
    """USD-base rate table for a date from the free CDN currency API (cached:
    60s for 'latest', 1h for dated/historical which never changes)."""
    ent = _CDN_CACHE.get(date)
    ttl = CACHE_TTL if date == "latest" else 3600
    if ent and (time.time() - ent[0]) < ttl:
        return ent[1]
    data = _http_get_json(CURRENCY_API.format(date=date))
    if not data or "usd" not in data:
        return None, None
    result = (data["usd"], data.get("date"))
    _CDN_CACHE[date] = (time.time(), result)
    return result


def _pair_day_change(pair: str):
    """Day-over-day % change for a single supported PEN pair (CDN), or None."""
    today, date = _currency_api_rates("latest")
    if not today or not date:
        return None
    try:
        d = datetime.strptime(date, "%Y-%m-%d")
        prev, _ = _currency_api_rates((d - timedelta(days=1)).strftime("%Y-%m-%d"))
    except (ValueError, TypeError):
        prev = None
    if not prev:
        return None
    base = SUPPORTED_PAIRS.get(pair, {}).get("base", "").lower()

    def cross(r):
        pen = r.get("pen")
        x = 1.0 if base == "usd" else r.get(base)
        return (pen / x) if (pen and x) else None

    t, p = cross(today), cross(prev)
    return round((t - p) / p * 100, 2) if (t and p) else None


def fx_change_pct() -> dict:
    """Day-over-day % change for the ticker FX crosses + DXY, from the free CDN
    currency API. Returns {sym: changePct}; empty if unavailable."""
    today, date = _currency_api_rates("latest")
    if not today:
        return {}
    prev = None
    if date:
        try:
            d = datetime.strptime(date, "%Y-%m-%d")
            prev, _ = _currency_api_rates((d - timedelta(days=1)).strftime("%Y-%m-%d"))
        except (ValueError, TypeError):
            prev = None
    if not prev:
        return {}

    def cross(rates, b):
        pen, x = rates.get("pen"), rates.get(b)
        return (pen / x) if (pen and x) else None

    out: dict = {}
    for sym, b in [("USD/PEN", "pen"), ("EUR/PEN", "eur"), ("GBP/PEN", "gbp")]:
        t = today.get("pen") if sym == "USD/PEN" else cross(today, b)
        p = prev.get("pen") if sym == "USD/PEN" else cross(prev, b)
        if t and p:
            out[sym] = round((t - p) / p * 100, 2)
    dt = compute_dxy({k.upper(): v for k, v in today.items()})
    dp = compute_dxy({k.upper(): v for k, v in prev.items()})
    if dt and dp:
        out["DXY"] = round((dt - dp) / dp * 100, 2)
    return out


def _with_change(item: dict, change_pct) -> dict:
    """Attach chg/dir to a ticker item from a signed change% (None → flat)."""
    if change_pct is None:
        item["chg"], item["dir"] = 0.0, 0
    else:
        item["chg"] = abs(change_pct)
        item["dir"] = 1 if change_pct > 0 else -1 if change_pct < 0 else 0
    return item


def get_market_ticker() -> dict:
    """Live top-bar ticker — real values from free APIs: Kambista USD/PEN
    compra/venta, fresh FX crosses + DXY via the CDN currency-api, and Yahoo
    Finance commodities. 60s cache, never raises."""
    if _TICKER_CACHE["data"] and (time.time() - _TICKER_CACHE["t"]) < CACHE_TTL:
        return _TICKER_CACHE["data"]

    ticker: list[dict] = []
    try:
        # Lead with the live Peruvian retail dollar, split into compra / venta.
        houses = get_peru_fx_houses()
        fintechs = [h for h in houses.get("houses", []) if h["type"] == "fintech"]
        primary = fintechs[0] if fintechs else None
        if primary:
            ticker.append({"sym": f"$ Compra · {primary['name']}", "px": f"{primary['buy']:.3f}", "chg": 0.0, "dir": 0})
            ticker.append({"sym": f"$ Venta · {primary['name']}", "px": f"{primary['sell']:.3f}", "chg": 0.0, "dir": 0})

        # Fresh FX crosses + DXY from the CDN currency-api (real-time, no limit).
        rates, _ = _currency_api_rates("latest")
        changes = fx_change_pct()  # real day-over-day % from the same CDN API
        if rates and rates.get("pen"):
            pen = rates["pen"]
            crosses = []
            if not primary:
                crosses.append(("USD/PEN", pen))
            crosses.extend([("EUR/PEN", pen / rates["eur"] if rates.get("eur") else None),
                       ("JPY/PEN", pen / rates["jpy"] if rates.get("jpy") else None),
                       ("GBP/PEN", pen / rates["gbp"] if rates.get("gbp") else None)])
            for sym, val in crosses:
                if val:
                    decimals = 6 if sym == "JPY/PEN" else 4
                    ticker.append(_with_change({"sym": sym, "px": f"{val:.{decimals}f}"}, changes.get(sym)))
            dxy = compute_dxy({k.upper(): v for k, v in rates.items()})
            if dxy:
                ticker.append(_with_change({"sym": "DXY", "px": f"{dxy:.2f}"}, changes.get("DXY")))

        for it in YAHOO_COMMODITIES:
            q = fetch_yahoo_quote(it["yahoo"])
            if not q:
                continue
            chg = q["changePct"]
            direction = 0 if chg is None else (1 if chg > 0 else -1 if chg < 0 else 0)
            ticker.append({"sym": it["sym"], "px": _format_ticker_px(q["price"] * it["scale"], it),
                           "chg": abs(chg) if chg is not None else 0.0, "dir": direction})
    except Exception as exc:  # never break the ticker
        _log("ticker build failed:", repr(exc))

    result = {"ticker": ticker, "asOf": _lima_iso(), "source": "Kambista + currency-api + Yahoo Finance"}
    _TICKER_CACHE["t"], _TICKER_CACHE["data"] = time.time(), result
    return result


# --------------------------------------------------------------------------- #
# Casas de cambio digitales peruanas (compra/venta en vivo, público, sin key)
# --------------------------------------------------------------------------- #
# "buy"  = precio al que la casa COMPRA dólares (te paga soles por tu USD).
# "sell" = precio al que la casa VENDE dólares (te cobra soles por darte USD).
# Cada proveedor expone un fetcher que normaliza a {name,type,buy,sell,date}.
# Añadir una casa nueva = agregar su fetcher al registro PERU_FX_PROVIDERS.

KAMBISTA_URL = "https://api.kambista.com/v1/exchange/kambista/current"
SUNAT_URL = "https://api.apis.net.pe/v1/tipo-cambio-sunat"
_FINTECH_HEADERS = {"Origin": "https://kambista.com", "Referer": "https://kambista.com/"}
_FINTECH_CACHE: dict = {"t": 0.0, "data": None}


def _to_float(value):
    try:
        f = float(value)
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


def _house(name, kind, buy, sell, date=None, url=None):
    """Normalize one exchange-house quote, or None if buy/sell are invalid."""
    buy, sell = _to_float(buy), _to_float(sell)
    if buy is None or sell is None:
        return None
    # Some sources order the pair the other way; keep sell >= buy by convention.
    if sell < buy:
        buy, sell = sell, buy
    return {
        "name": name, "type": kind,
        "buy": round(buy, 4), "sell": round(sell, 4),
        "spread": round(sell - buy, 4),
        "mid": round((buy + sell) / 2, 4),
        "date": date, "url": url,
    }


def fetch_kambista() -> dict | None:
    """Kambista USD/PEN compra (bid) / venta (ask)."""
    data = _http_get_json_h(KAMBISTA_URL, _FINTECH_HEADERS)
    if not data:
        return None
    return _house("Kambista", "fintech", data.get("bid"), data.get("ask"),
                  data.get("date"), "https://kambista.com")


def fetch_sunat() -> dict | None:
    """SUNAT official USD/PEN compra/venta (regulatory reference), via apis.net.pe."""
    data = _http_get_json(SUNAT_URL)
    if not data:
        return None
    return _house("SUNAT (oficial)", "oficial", data.get("compra"), data.get("venta"),
                  data.get("fecha"), "https://www.sunat.gob.pe")


# Registry — KYO now prioritizes digital exchange-house compra/venta for USD/PEN.
# SUNAT remains available as a helper but is not queried at startup because that
# legacy public endpoint is rate-limited and does not represent the trader's
# buy/sell quote surface.
PERU_FX_PROVIDERS = [fetch_kambista]


def get_peru_fx_houses(use_cache: bool = True) -> dict:
    """Live USD/PEN buy/sell across Peruvian digital exchange houses + SUNAT.
    60s cache, never raises. Returns {houses, bestBuy, bestSell, avgBuy, avgSell,
    asOf, source}."""
    if use_cache and _FINTECH_CACHE["data"] and (time.time() - _FINTECH_CACHE["t"]) < CACHE_TTL:
        return _FINTECH_CACHE["data"]

    houses: list[dict] = []
    for fetch in PERU_FX_PROVIDERS:
        try:
            row = fetch()
            if row:
                houses.append(row)
        except Exception as exc:  # one bad source must never break the rest
            _log("fintech provider failed:", repr(exc))

    fintechs = [h for h in houses if h["type"] == "fintech"]
    pool = fintechs or houses
    result = {
        "houses": houses,
        # Best for the client: highest buy (más soles por tu USD), lowest sell (USD más barato).
        "bestBuy": max((h["buy"] for h in pool), default=None),
        "bestSell": min((h["sell"] for h in pool), default=None),
        "avgBuy": round(sum(h["buy"] for h in pool) / len(pool), 4) if pool else None,
        "avgSell": round(sum(h["sell"] for h in pool) / len(pool), 4) if pool else None,
        "asOf": _lima_iso(),
        "source": "Kambista compra/venta",
    }
    _FINTECH_CACHE["t"], _FINTECH_CACHE["data"] = time.time(), result
    return result


# --------------------------------------------------------------------------- #
# Assembly
# --------------------------------------------------------------------------- #
def _base_object(pair: str) -> dict:
    cfg = SUPPORTED_PAIRS[pair]
    return {
        "pair": pair, "base": cfg["base"], "quote": cfg["quote"], "label": cfg["label"],
        "spot": None, "change": None, "changePct": None,
        "intradayLow": None, "intradayHigh": None,
        "intradayRangeLabel": "No disponible", "realizedVolatility": None,
        "bidAsk": None, "bidAskSource": "unavailable", "liquidity": "No disponible",
        "session": calculate_lima_session(), "marketStatus": "No disponible",
        # Peruvian exchange-house buy/sell (filled for USD/PEN via _overlay_fx_houses).
        "buy": None, "sell": None, "fxHousePrimary": None, "fxHouses": [],
        "bestBuy": None, "bestSell": None, "avgBuy": None, "avgSell": None,
        "source": "Fallback/Mock", "lastUpdated": _lima_iso(),
        "isFallback": True, "warnings": [],
    }


def _mock_object(pair: str, warning: str) -> dict:
    """Final fallback when every source fails (UI still renders cleanly)."""
    obj = _base_object(pair)
    obj["warnings"].append(warning)
    return obj


def _build_from_candles(pair, candles, source, bid_ask_override=(None, None)):
    """Build a full market-context object from OHLC candles (any source)."""
    if not candles:
        return _mock_object(pair, f"{source} devolvió datos vacíos. Usando fallback.")
    obj = _base_object(pair)
    obj["source"] = source
    obj["isFallback"] = False
    warnings: list[str] = []

    closes = [c["close"] for c in candles]
    obj["spot"] = closes[-1]

    # Intraday change vs the day's opening price.
    day = _latest_trading_day(candles)
    day_open = day[0]["open"] if day else None
    if day_open:
        obj["change"] = round(obj["spot"] - day_open, 6)
        obj["changePct"] = round((obj["spot"] - day_open) / day_open * 100, 2)

    low, high, label = calculate_intraday_range(candles)
    obj["intradayLow"], obj["intradayHigh"], obj["intradayRangeLabel"] = low, high, label

    rv = calculate_realized_volatility(closes)
    obj["realizedVolatility"] = rv
    if rv is None:
        warnings.append("Volatilidad no calculable de forma fiable (datos intradía insuficientes).")
    if len(candles) < MIN_CLOSES_FOR_VOL:
        warnings.append("Datos intradía insuficientes.")

    # Bid/Ask: prefer the provided quote, else proxy from the latest candle.
    bid_ask, src = bid_ask_override
    if bid_ask is None:
        latest = candles[-1]
        proxy = round(latest["high"] - latest["low"], 8)
        bid_ask, src = (proxy if proxy > 0 else None), ("proxy" if proxy > 0 else "unavailable")
        if src == "proxy":
            warnings.append("Bid-Ask es una estimación proxy (high-low) — el API gratuito no expone bid/ask institucional.")
    obj["bidAsk"], obj["bidAskSource"] = bid_ask, src

    obj["liquidity"] = calculate_liquidity(bid_ask, obj["spot"], rv)
    obj["marketStatus"] = calculate_market_status(rv)
    obj["session"] = calculate_lima_session()
    obj["lastUpdated"] = _lima_iso()
    obj["warnings"] = warnings
    return obj


def _overlay_fx_houses(result: dict) -> None:
    """Attach live USD/PEN buy/sell from Peruvian exchange houses to a context
    object, and use the real fintech spread as the bid-ask (mutates in place)."""
    data = get_peru_fx_houses()
    houses = data.get("houses") or []
    if not houses:
        return
    fintechs = [h for h in houses if h["type"] == "fintech"]
    primary = fintechs[0] if fintechs else houses[0]

    result["buy"] = primary["buy"]
    result["sell"] = primary["sell"]
    result["fxHousePrimary"] = primary["name"]
    result["fxHouses"] = houses
    result["bestBuy"] = data.get("bestBuy")
    result["bestSell"] = data.get("bestSell")
    result["avgBuy"] = data.get("avgBuy")
    result["avgSell"] = data.get("avgSell")

    # Real retail bid-ask from the fintech spread (beats the high-low proxy).
    result["bidAsk"] = primary["spread"]
    result["bidAskSource"] = "fintech"
    # If no real spot was available, use the fintech mid-market.
    if not result.get("spot"):
        result["spot"] = primary["mid"]
    result["liquidity"] = calculate_liquidity(
        result["bidAsk"], result.get("spot"), result.get("realizedVolatility")
    )


def _build_from_twelve_data(pair: str, ts_raw: dict, quote_raw: dict | None) -> dict:
    candles = parse_twelve_data_time_series(ts_raw)
    return _build_from_candles(pair, candles, "Twelve Data", _extract_quote_bid_ask(quote_raw))


def _build_from_fallback(pair: str, spot: float, source: str = "currency-api (CDN)") -> dict:
    obj = _base_object(pair)
    obj["source"] = source
    obj["spot"] = spot
    obj["isFallback"] = True
    obj["session"] = calculate_lima_session()
    obj["lastUpdated"] = _lima_iso()
    obj["warnings"] = [
        f"Sin datos intradía — spot en vivo vía {source}.",
        "Rango intradía y volatilidad no disponibles para este par en modo spot.",
    ]
    return obj


def get_market_context(pair: str, api_key: str | None = None, use_cache: bool = True) -> dict:
    """Main entry point: normalized market context for `pair` (never raises)."""
    normalized = normalize_pair(pair)
    if normalized is None:
        obj = _mock_object("USD/PEN", f"Par no soportado: {pair}. Mostrando datos no disponibles.")
        obj["pair"] = str(pair)
        obj["warnings"].append("selected pair is unsupported")
        return obj

    if use_cache:
        cached = _CACHE.get(normalized)
        if cached and (time.time() - cached[0]) < CACHE_TTL:
            return cached[1]

    # USD/PEN is shown to traders as live compra/venta. Avoid the legacy Yahoo
    # intraday request on startup when a Peruvian exchange-house quote is enough
    # to populate the dashboard and topbar.
    if normalized == "USD/PEN":
        try:
            houses = get_peru_fx_houses()
            rows = houses.get("houses") or []
            if rows:
                fintechs = [h for h in rows if h["type"] == "fintech"]
                primary = fintechs[0] if fintechs else rows[0]
                result = _build_from_fallback(normalized, primary["mid"], f"{primary['name']} compra/venta")
                _overlay_fx_houses(result)
                result["change"] = 0.0
                result["changePct"] = 0.0
                result["isFallback"] = False
                result["warnings"] = [
                    "USD/PEN inicial usa compra/venta de casa de cambio; intradia institucional no consultada en el arranque."
                ]
                _CACHE[normalized] = (time.time(), result)
                return result
        except Exception as exc:
            _log("fx-house primary context failed:", repr(exc))

    api_key = api_key or _api_key()
    result: dict
    try:
        ts_raw = fetch_twelve_data_time_series(normalized, api_key)
        if ts_raw is not None:
            quote_raw = fetch_twelve_data_quote(normalized, api_key)
            result = _build_from_twelve_data(normalized, ts_raw, quote_raw)
        else:
            # Free, no-key primary: Yahoo Finance intraday bars (full context).
            yahoo_candles = fetch_yahoo_intraday(normalized)
            if yahoo_candles:
                result = _build_from_candles(normalized, yahoo_candles, "Yahoo Finance")
            else:
                # Fresh spot: CDN currency-api first (real-time, no limit),
                # ExchangeRate-API only as a last resort (it lags ~1 day).
                spot = fetch_currency_api_spot(normalized)
                if spot is not None:
                    result = _build_from_fallback(normalized, spot, "currency-api (CDN)")
                else:
                    spot = fetch_fallback_spot(normalized)
                    if spot is not None:
                        result = _build_from_fallback(normalized, spot, "ExchangeRate-API")
                    else:
                        result = _mock_object(normalized, "Market API no disponible. Usando datos de respaldo.")
    except Exception as exc:  # absolute safety net — UI must never crash
        _log("get_market_context unexpected error:", repr(exc))
        result = _mock_object(normalized, "Error inesperado obteniendo datos de mercado.")

    # USD/PEN: overlay live Peruvian exchange-house buy/sell (Kambista + SUNAT).
    if normalized == "USD/PEN":
        try:
            _overlay_fx_houses(result)
        except Exception as exc:
            _log("fx-house overlay failed:", repr(exc))

    # If no intraday change was available, fall back to real day-over-day change.
    if result.get("changePct") is None and result.get("spot"):
        dc = _pair_day_change(normalized)
        if dc is not None:
            result["changePct"] = dc
            result["change"] = round(result["spot"] * dc / 100, 6)

    # Only flag the missing key when we actually degraded to a spot-only source.
    if not api_key and result.get("source") in ("ExchangeRate-API", "Fallback/Mock"):
        result["warnings"].append(
            "Sin TWELVE_DATA_API_KEY; datos en vivo vía fuentes gratuitas (Yahoo / ExchangeRate-API)."
        )

    _CACHE[normalized] = (time.time(), result)
    return result

