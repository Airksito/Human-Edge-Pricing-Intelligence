"""MarketPulse signals for Human Edge.

This module adapts the GENERAITOR Market Pulse idea to Human Edge's lightweight
desktop server: fetch public market/news context, optionally ask a local AI
runtime for a macro read, then attach traceable signals to each client.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import ssl
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Any

from kyo.ai.infrastructure.local_provider import chat_endpoint, model_name, provider_name, start_ollama_if_possible, status as local_ai_status
from kyo.market.infrastructure.data_provider import get_market_context, normalize_pair


HTTP_TIMEOUT = 6
# Local CPU inference (qwen3.5:4b) over the full indexed prompt measures ~115s
# end-to-end on a 16GB desktop. 45s was timing out and forcing the rule-based
# fallback ("Reglas"); give it generous headroom (the browser fetch has no
# timeout, so it simply waits) so the AI summary reliably lands.
AI_TIMEOUT = 210
MAX_HEADLINES = 96
PER_SOURCE_CAP = 12  # ≥10 titulares por fuente (spec 2026-06)
FACTOR_HEADLINE_TARGET = 10

RSS_FEEDS = [
    {
        "source": "Bloomberg",
        "url": "https://feeds.bloomberg.com/markets/news.rss",
        "region": "international",
        "sourceUrl": "https://www.bloomberg.com/markets",
    },
    {
        "source": "Yahoo Finance",
        "url": "https://finance.yahoo.com/news/rssindex",
        "region": "international",
        "sourceUrl": "https://finance.yahoo.com/news/",
    },
    {
        "source": "El Comercio",
        "url": "https://elcomercio.pe/arc/outboundfeeds/rss/category/economia/?outputType=xml",
        "region": "national",
        "sourceUrl": "https://elcomercio.pe/economia/",
    },
    # Google News searches — broad, reliable coverage tuned to a Peruvian FX desk.
    {
        "source": "Google News · FX Perú",
        "url": "https://news.google.com/rss/search?q=%22tipo+de+cambio%22+OR+d%C3%B3lar+OR+BCRP+sol+Per%C3%BA&hl=es-419&gl=PE&ceid=PE:es-419",
        "region": "national",
        "sourceUrl": "https://news.google.com/",
    },
    {
        "source": "Google News · Macro FX",
        "url": "https://news.google.com/rss/search?q=Fed+rates+OR+dollar+OR+DXY+OR+forex&hl=en-US&gl=US&ceid=US:en",
        "region": "international",
        "sourceUrl": "https://news.google.com/",
    },
    # Peruvian business press (Arc/RSS feeds, verified reachable).
    {
        "source": "Gestión",
        "url": "https://gestion.pe/arc/outboundfeeds/rss/category/economia/?outputType=xml",
        "region": "national",
        "sourceUrl": "https://gestion.pe/economia/",
    },
    {
        "source": "RPP Economía",
        "url": "https://rpp.pe/feed/economia",
        "region": "national",
        "sourceUrl": "https://rpp.pe/economia",
    },
    {
        "source": "Andina",
        "url": "https://andina.pe/agencia/rss/economia.aspx",
        "region": "national",
        "sourceUrl": "https://andina.pe/agencia/seccion-economia-2.aspx",
    },
    {
        "source": "Google News · Economía Perú",
        "url": "https://news.google.com/rss/search?q=econom%C3%ADa+Per%C3%BA+BCRP+OR+inflaci%C3%B3n+OR+cobre&hl=es-419&gl=PE&ceid=PE:es-419",
        "region": "national",
        "sourceUrl": "https://news.google.com/",
    },
    # International FX / markets coverage.
    {
        "source": "FXStreet",
        "url": "https://www.fxstreet.com/rss/news",
        "region": "international",
        "sourceUrl": "https://www.fxstreet.com/news",
    },
    {
        "source": "MarketWatch",
        "url": "https://feeds.content.dowjones.io/public/rss/mw_topstories",
        "region": "international",
        "sourceUrl": "https://www.marketwatch.com/",
    },
    {
        "source": "CNBC Markets",
        "url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258",
        "region": "international",
        "sourceUrl": "https://www.cnbc.com/markets/",
    },
    {
        "source": "Investing.com",
        "url": "https://www.investing.com/rss/news_1.rss",
        "region": "international",
        "sourceUrl": "https://www.investing.com/news/forex-news",
    },
    {
        "source": "Reuters · Mercados",
        "url": "https://news.google.com/rss/search?q=site:reuters.com+markets+OR+forex+OR+dollar&hl=en-US&gl=US&ceid=US:en",
        "region": "international",
        "sourceUrl": "https://www.reuters.com/markets/",
    },
]

# ---------------------------------------------------------------------------
# Serper.dev (Google News API) — primary live-news source when SERPER_API_KEY
# is configured. One query per market factor keeps coverage broad while the
# browser-side cache makes sure these calls only happen on explicit refresh.
SERPER_NEWS_ENDPOINT = "https://google.serper.dev/news"
SERPER_TIMEOUT = 9

# Trusted sources shown in the MarketPulse UI — appended to each query so
# Google News only surfaces articles from these vetted financial outlets.
# No parentheses: the bare "site:a OR site:b" suffix is what Google News honors.
_SERPER_SITES = (
    "site:df.cl OR site:wsj.com OR site:forexfactory.com"
    " OR site:cnbc.com OR site:marketwatch.com"
    " OR site:forexcrunch.com OR site:reuters.com"
)

SERPER_QUERIES = [
    {"q": f"tipo de cambio dolar sol Peru BCRP {_SERPER_SITES}", "gl": "pe", "hl": "es-419", "region": "national", "label": "FX Perú"},
    {"q": f"economia Peru inflacion exportaciones cobre {_SERPER_SITES}", "gl": "pe", "hl": "es-419", "region": "national", "label": "Economía Perú"},
    {"q": f"Peru gobierno politica economia {_SERPER_SITES}", "gl": "pe", "hl": "es-419", "region": "national", "label": "Política Perú"},
    {"q": f"Federal Reserve interest rates dollar {_SERPER_SITES}", "gl": "us", "hl": "en", "region": "international", "label": "Fed y tasas"},
    {"q": f"copper gold oil commodities markets {_SERPER_SITES}", "gl": "us", "hl": "en", "region": "international", "label": "Commodities"},
    {"q": f"DXY dollar forex emerging markets {_SERPER_SITES}", "gl": "us", "hl": "en", "region": "international", "label": "Dólar global"},
]


def serper_api_key() -> str:
    return (os.environ.get("SERPER_API_KEY") or "").strip()


_REL_DATE_RX = re.compile(
    r"(?:hace\s+)?(\d+)\s*"
    r"(minuto|minutos|min|hora|horas|día|días|dia|dias|semana|semanas|mes|meses|"
    r"minute|minutes|hour|hours|day|days|week|weeks|month|months)\b",
    re.IGNORECASE,
)

_REL_UNIT_SECONDS = {
    "min": 60, "minuto": 60, "minutos": 60, "minute": 60, "minutes": 60,
    "hora": 3600, "horas": 3600, "hour": 3600, "hours": 3600,
    "día": 86400, "días": 86400, "dia": 86400, "dias": 86400, "day": 86400, "days": 86400,
    "semana": 604800, "semanas": 604800, "week": 604800, "weeks": 604800,
    "mes": 2592000, "meses": 2592000, "month": 2592000, "months": 2592000,
}


def _parse_serper_date(value: Any) -> str | None:
    """Serper returns relative dates ('2 hours ago' / 'hace 3 horas'). Convert
    to ISO so the UI can sort/show freshness; absolute strings pass through
    the RFC parser; anything else → None."""
    raw = str(value or "").strip()
    if not raw:
        return None
    m = _REL_DATE_RX.search(raw.lower())
    if m:
        amount = int(m.group(1))
        unit = m.group(2)
        seconds = _REL_UNIT_SECONDS.get(unit, 3600) * amount
        then = datetime.now(timezone.utc).timestamp() - seconds
        return datetime.fromtimestamp(then, tz=timezone.utc).replace(microsecond=0).isoformat()
    return _parse_pubdate(raw)


def parse_serper_news(data: dict | None, query: dict) -> list[dict]:
    """Map one serper.dev /news response to Human Edge headline dicts. Pure (no
    network) so it stays unit-testable."""
    items = (data or {}).get("news") or []
    out: list[dict] = []
    social = ("facebook", "youtube", "instagram", "tiktok", "reddit", "x.com", "twitter")
    for item in items[:12]:
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        if str(item.get("source") or "").strip().lower() in social:
            continue  # social posts are noise for a trading desk
        summary = _clean_html(str(item.get("snippet") or ""))
        source_name = str(item.get("source") or "Google News").strip() or "Google News"
        link = str(item.get("link") or "")
        category = _classify(title + " " + summary)
        weight = _headline_weight(title, summary, category, query.get("region", "international"), source_name)
        out.append({
            "headline": title,
            "summary": summary[:260],
            "url": link,
            "source": source_name,
            "sourceUrl": link,
            "category": category,
            "region": query.get("region", "international"),
            "publishedAt": _parse_serper_date(item.get("date")),
            # Live search results get a small freshness boost over RSS backfill.
            "weight": round(min(1.0, weight + 0.05), 3),
            "via": "serper",
        })
    return out


def _fetch_serper_query(query: dict, key: str) -> list[dict]:
    payload = {"q": query["q"], "gl": query.get("gl", "pe"), "hl": query.get("hl", "es-419"), "num": 12}
    data = _http_post_json(SERPER_NEWS_ENDPOINT, payload, headers={"X-API-KEY": key}, timeout=SERPER_TIMEOUT)
    return parse_serper_news(data, query)


def fetch_serper_headlines() -> list[dict]:
    """All serper queries in parallel. Empty list when the key is missing or
    every query fails — callers fall back to RSS."""
    key = serper_api_key()
    if not key:
        return []
    out: list[dict] = []
    with ThreadPoolExecutor(max_workers=min(6, len(SERPER_QUERIES))) as pool:
        futures = [pool.submit(_fetch_serper_query, q, key) for q in SERPER_QUERIES]
        for fut in futures:
            try:
                out.extend(fut.result(timeout=SERPER_TIMEOUT + 4))
            except Exception:
                continue
    return out


def news_source_mode(headlines: list[dict]) -> str:
    """'serper' | 'rss' | 'fallback' — which pipe produced the current set."""
    if any(h.get("via") == "serper" for h in headlines or []):
        return "serper"
    if any(h.get("source") != "Fallback" for h in headlines or []):
        return "rss"
    return "fallback"


FALLBACK_HEADLINES = [
    {
        "headline": "Dolar se mantiene sensible a expectativas de tasas de la Fed",
        "summary": "Los mercados siguen ajustando probabilidades de recortes de tasas y demanda por USD.",
        "url": "https://finance.yahoo.com/news/",
        "source": "Fallback",
        "sourceUrl": "https://finance.yahoo.com/news/",
        "category": "rates",
        "region": "international",
        "publishedAt": None,
        "weight": 0.62,
    },
    {
        "headline": "Mercado local monitorea liquidez y apetito por cobertura cambiaria",
        "summary": "La mesa debe cuidar timing, tamano y spread en operaciones grandes.",
        "url": "https://www.bcrp.gob.pe/",
        "source": "Fallback",
        "sourceUrl": "https://www.bcrp.gob.pe/",
        "category": "fx",
        "region": "national",
        "publishedAt": None,
        "weight": 0.58,
    },
    {
        "headline": "Cobre, oro y petroleo marcan sensibilidad para flujos corporativos",
        "summary": "Commodities relevantes para exportadores e importadores pueden cambiar el balance de oferta de USD.",
        "url": "https://finance.yahoo.com/commodities/",
        "source": "Fallback",
        "sourceUrl": "https://finance.yahoo.com/commodities/",
        "category": "commodities",
        "region": "international",
        "publishedAt": None,
        "weight": 0.56,
    },
    {
        "headline": "Riesgo politico local se mantiene como factor de cautela en FX",
        "summary": "La incertidumbre regulatoria o politica puede elevar la demanda de cobertura.",
        "url": "https://elcomercio.pe/economia/",
        "source": "Fallback",
        "sourceUrl": "https://elcomercio.pe/economia/",
        "category": "political",
        "region": "national",
        "publishedAt": None,
        "weight": 0.54,
    },
]

CATEGORY_KEYWORDS = {
    "fx": {
        "forex", "fx", "currency", "dollar", "dxy", "exchange rate", "tipo de cambio",
        "usd", "pen", "sol", "divisas", "cambiario", "devaluation",
    },
    "rates": {
        "fed", "federal reserve", "rate", "rates", "yield", "treasury", "bond",
        "bcrp", "banco central", "tasa", "tasas", "inflation", "inflacion",
    },
    "commodities": {
        "copper", "cobre", "gold", "oro", "oil", "brent", "wti", "commodity",
        "commodities", "metals", "metales",
    },
    "political": {
        "election", "eleccion", "congress", "congreso", "government", "gobierno",
        "president", "presidente", "policy", "politica", "geopolitical",
    },
    "trade": {"tariff", "trade", "arancel", "comercio", "export", "import"},
    "macro": {
        "gdp", "pib", "growth", "crecimiento", "jobs", "employment", "pmi",
        "recession", "recesion", "economy", "economia",
    },
}

CATEGORY_WEIGHTS = {
    "fx": 1.0,
    "rates": 0.95,
    "macro": 0.9,
    "commodities": 0.86,
    "trade": 0.82,
    "political": 0.78,
    "other": 0.55,
}

FACTOR_DEFINITIONS = [
    {
        "id": "rates",
        "label": "Diferencial de tasas",
        "categories": {"rates", "macro"},
        "keywords": {
            "fed", "federal reserve", "rate", "rates", "yield", "treasury", "inflation",
            "inflacion", "bcrp", "banco central", "tasa", "tasas", "recorte", "hawkish", "dovish",
        },
    },
    {
        "id": "commodities",
        "label": "Precios de Commodities",
        "categories": {"commodities", "trade"},
        "keywords": {
            "copper", "cobre", "gold", "oro", "oil", "brent", "wti", "commodity",
            "commodities", "metals", "metales", "export", "import",
        },
    },
    {
        "id": "dxy",
        "label": "DXY dolar global",
        "categories": {"fx", "macro"},
        "keywords": {
            "dxy", "dollar", "dolar", "usd", "forex", "fx", "currency", "divisas",
            "exchange rate", "tipo de cambio", "sol", "pen", "risk appetite",
        },
    },
    {
        "id": "political",
        "label": "Factor politico",
        "categories": {"political", "trade"},
        "keywords": {
            "election", "eleccion", "congress", "congreso", "government", "gobierno",
            "president", "presidente", "policy", "politica", "geopolitical", "regulatorio",
            "regulation", "incertidumbre",
        },
    },
]

EXPORT_COLUMNS = [
    "fecha",
    "fuente",
    "cliente",
    "cu",
    "trader",
    "moneda",
    "producto",
    "tipo_senal",
    "severidad",
    "confianza",
    "insight",
    "accion_recomendada",
    "evidencia",
]


def normalize_marketpulse_pair(value: Any) -> str:
    """Return a supported Human Edge pair, defaulting to USD/PEN."""
    return normalize_pair(value) or "USD/PEN"


def fetch_public_headlines() -> list[dict]:
    """Live news, freshest pipe first: serper.dev (Google News API) when the
    key is configured, RSS feeds otherwise (or as backfill when serper comes
    back sparse), deterministic fallback if every provider fails."""
    out: list[dict] = fetch_serper_headlines()
    # Serper healthy → skip the RSS sweep entirely (faster refresh, and the
    # trader's API quota is the scarce resource being respected, not RSS).
    if len(out) < 8:
        with ThreadPoolExecutor(max_workers=min(4, len(RSS_FEEDS))) as pool:
            futures = [pool.submit(_fetch_rss_feed, feed) for feed in RSS_FEEDS]
            for fut in futures:
                try:
                    out.extend(fut.result(timeout=HTTP_TIMEOUT + 4))
                except Exception:
                    continue

    dedup: dict[str, dict] = {}
    for h in out:
        key = h.get("url") or h.get("headline")
        if not key:
            continue
        if key not in dedup or h.get("weight", 0) > dedup[key].get("weight", 0):
            dedup[key] = h

    # Cap per source so high-weight national feeds don't crowd out the
    # international wires — the desk wants diversity of coverage.
    per_source: dict[str, list[dict]] = {}
    for h in sorted(dedup.values(), key=lambda h: h.get("weight", 0), reverse=True):
        bucket = per_source.setdefault(h.get("source") or "?", [])
        if len(bucket) < PER_SOURCE_CAP:
            bucket.append(h)

    headlines = sorted(
        (h for bucket in per_source.values() for h in bucket),
        key=lambda h: h.get("weight", 0), reverse=True,
    )
    return headlines[:MAX_HEADLINES] or _fallback_headlines()


def build_marketpulse(
    clients: list[dict] | None,
    filters: dict | None = None,
    use_ai: bool = True,
    headlines: list[dict] | None = None,
    market_contexts: dict[str, dict] | None = None,
) -> dict:
    """Build client-linked MarketPulse insights."""
    clients = clients or []
    filters = filters or {}
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    headlines = headlines if headlines is not None else fetch_public_headlines()
    pairs = sorted({normalize_marketpulse_pair(_client_pair(c)) for c in clients} or {"USD/PEN"})
    if filters.get("pair"):
        pairs = [normalize_marketpulse_pair(filters.get("pair"))]

    contexts = market_contexts or {}
    for pair in pairs:
        if pair not in contexts:
            contexts[pair] = _safe_market_context(pair)

    macro = _build_rule_macro_analysis(headlines, contexts)
    ai_mode = "rules"
    if use_ai:
        ai_text = local_ai_market_analysis(headlines, contexts)
        if ai_text:
            macro = ai_text
            ai_mode = _ai_provider_name()

    insights: list[dict] = []
    for client in clients:
        pair = normalize_marketpulse_pair(_client_pair(client))
        ctx = contexts.get(pair) or contexts.get("USD/PEN") or _safe_market_context(pair)
        insights.extend(_client_market_signals(client, ctx, headlines, macro, now))

    if not insights and not clients:
        insights = _portfolio_market_signals(contexts, headlines, macro, now)

    filtered = filter_insights(insights, filters)
    factors = _build_news_factors(headlines, contexts, filtered)
    commercial_opportunity = _build_commercial_opportunity(filtered, factors, contexts)
    suggested_clients = _build_suggested_clients(filtered, factors)
    top_headlines = _indexed_top_headlines(headlines, 10)
    return {
        "ok": True,
        "generatedAt": now,
        "aiMode": ai_mode,
        "newsSource": news_source_mode(headlines),
        "headlineCount": len(headlines),
        "headlines": headlines[:40],
        "topHeadlines": top_headlines,
        "macroAnalysis": macro,
        "marketContexts": contexts,
        "factors": factors,
        "commercialOpportunity": commercial_opportunity,
        "suggestedClients": suggested_clients,
        "insights": filtered,
        "totalInsights": len(filtered),
        "warnings": [] if ai_mode != "rules" else ["IA local pendiente; mostrando resumen trazable temporal."],
    }


def _indexed_top_headlines(headlines: list[dict], n: int = 8) -> list[dict]:
    """Most relevant headlines with a stable [1..n] index so the macro summary
    can reference them ('… presión sobre el sol [2]')."""
    ranked = sorted(headlines or [], key=lambda h: h.get("weight", 0), reverse=True)[:n]
    return [{**_public_headline(h), "index": i + 1} for i, h in enumerate(ranked)]


def filter_insights(insights: list[dict], filters: dict | None = None) -> list[dict]:
    """Filter insights by cu, pair, sector, or trader."""
    filters = filters or {}
    out = insights
    for key, field in (("cu", "cu"), ("pair", "pair"), ("sector", "sector"), ("trader", "trader")):
        value = str(filters.get(key) or "").strip().lower()
        if value:
            out = [i for i in out if str(i.get(field) or "").strip().lower() == value]
    return out


def marketpulse_export_csv(insights: list[dict]) -> bytes:
    """Export MarketPulse insights in the column contract requested by Human Edge."""
    rows = []
    for i in insights or []:
        rows.append({
            "fecha": i.get("publishedAt") or i.get("generatedAt") or "",
            "fuente": i.get("source") or "",
            "cliente": i.get("clientName") or "",
            "cu": i.get("cu") or "",
            "trader": i.get("trader") or "",
            "moneda": i.get("pair") or "",
            "producto": i.get("product") or "",
            "tipo_senal": i.get("signalType") or "",
            "severidad": i.get("severity") or "",
            "confianza": i.get("confidence") or "",
            "insight": i.get("summary") or "",
            "accion_recomendada": i.get("recommendedAction") or "",
            "evidencia": i.get("evidence") or "",
        })
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=EXPORT_COLUMNS, delimiter=";")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def local_ai_market_analysis(headlines: list[dict], contexts: dict[str, dict]) -> str | None:
    """Call a local Ollama-compatible runtime for the macro read."""
    prompt = _market_analysis_prompt(headlines, contexts)
    provider = (os.environ.get("HE_AI_PROVIDER") or os.environ.get("KYO_AI_PROVIDER") or "ollama").strip().lower()
    if provider == "groq":
        return _call_groq(prompt)
    if not local_ai_status().get("ready"):
        start_ollama_if_possible()
    return _call_ollama(prompt)


def _fetch_rss_feed(feed: dict) -> list[dict]:
    xml_text = _http_get(feed["url"])
    if not xml_text:
        return []
    root = ET.fromstring(xml_text)
    items = root.findall(".//item")
    out = []
    for item in items[:24]:
        title = _text(item, "title")
        link = _text(item, "link") or feed.get("sourceUrl")
        summary = _clean_html(_text(item, "description"))
        published = _parse_pubdate(_text(item, "pubDate"))
        if not title:
            continue
        category = _classify(title + " " + summary)
        weight = _headline_weight(title, summary, category, feed["region"], feed["source"])
        out.append({
            "headline": title,
            "summary": summary[:260],
            "url": link,
            "source": feed["source"],
            "sourceUrl": feed.get("sourceUrl") or link,
            "category": category,
            "region": feed["region"],
            "publishedAt": published,
            "weight": weight,
        })
    return out


def _client_market_signals(client: dict, ctx: dict, headlines: list[dict], macro: str, now: str) -> list[dict]:
    pair = normalize_marketpulse_pair(_client_pair(client))
    product = str(client.get("product") or (client.get("stats") or {}).get("mainProduct") or "Spot")
    sector = str(client.get("sector") or "Cliente")
    cu = str(client.get("cu") or "")
    name = str(client.get("name") or client.get("clientName") or cu or "Cliente")
    trader = str(client.get("trader") or (client.get("stats") or {}).get("mainTrader") or "")
    scores = client.get("scores") or {}
    stats = client.get("stats") or {}
    price = _num(scores.get("price"), 50)
    urgency = _num(scores.get("urg"), 50)
    soph = _num(scores.get("soph"), 50)
    total_volume = _num(stats.get("totalVolumeUSD") or client.get("vol"), 0)
    main_headline = _best_headline(headlines, pair, product, sector)
    source = main_headline.get("source", "MarketPulse")
    source_url = main_headline.get("sourceUrl") or main_headline.get("url")
    published = main_headline.get("publishedAt") or now
    evidence_headline = main_headline.get("headline") or "Sin titular destacado"

    signals = []
    market_status = str(ctx.get("marketStatus") or ctx.get("regime") or "No disponible")
    realized_vol = _num(ctx.get("realizedVolatility"), 0)
    liquidity = str(ctx.get("liquidity") or "No disponible")
    session = str(ctx.get("session") or "")
    change_pct = _num(ctx.get("changePct"), 0)

    if market_status in {"Volátil", "Alta volatilidad", "Crisis"} or realized_vol >= 8:
        severity = "high" if price >= 70 or market_status in {"Alta volatilidad", "Crisis"} else "medium"
        signals.append(_insight(
            cu, name, trader, sector, pair, product, "volatility_risk", severity, "risk",
            min(0.94, 0.58 + price / 250 + realized_vol / 100),
            f"{name}: mercado {market_status.lower()} y sensibilidad al precio {int(price)}/100.",
            f"Volatilidad realizada {realized_vol:.1f}%, liquidez {liquidity}. Titular: {evidence_headline}",
            "Cotizar con rango corto, justificar spread con volatilidad y preparar alternativa conservadora.",
            source, source_url, published, now, macro,
        ))

    if liquidity == "Baja" or total_volume >= 3_000_000:
        severity = "high" if total_volume >= 4_000_000 and liquidity == "Baja" else "medium"
        signals.append(_insight(
            cu, name, trader, sector, pair, product, "liquidity_watch", severity, "risk",
            min(0.9, 0.55 + min(total_volume / 12_000_000, 0.25)),
            f"{name}: ticket grande requiere cuidar liquidez y timing.",
            f"Volumen historico {total_volume:,.0f} USD; liquidez {liquidity}; fuente mercado {ctx.get('source', 'MarketPulse')}.",
            "Validar profundidad antes de fijar precio y evitar una primera cotizacion agresiva.",
            source, source_url, published, now, macro,
        ))

    if ("Mañana" in session or "Tarde" in session) and urgency >= 75:
        signals.append(_insight(
            cu, name, trader, sector, pair, product, "execution_window", "medium", "opportunity",
            min(0.86, 0.55 + urgency / 250),
            f"{name}: ventana activa para capturar flujo urgente.",
            f"Sesion {session}; urgencia del cliente {int(urgency)}/100; titular: {evidence_headline}",
            "Contactar con propuesta ejecutable ahora y validez acotada.",
            source, source_url, published, now, macro,
        ))

    hedge_products = {"Forward", "NDF", "Swap", "Entrega total"}
    if abs(change_pct) >= 0.1 or product in hedge_products or soph >= 78:
        direction = "opportunity" if soph >= 70 or product in hedge_products else "neutral"
        signals.append(_insight(
            cu, name, trader, sector, pair, product, "hedge_context", "medium", direction,
            min(0.88, 0.52 + soph / 260 + min(abs(change_pct), 1) / 10),
            f"{name}: contexto externo favorece conversacion de cobertura.",
            f"Movimiento {pair}: {change_pct:.2f}%; producto {product}; titular: {evidence_headline}",
            "Abrir escenario de Forward/NDF y conectar la recomendacion con el headline dominante.",
            source, source_url, published, now, macro,
        ))

    if not signals:
        signals.append(_insight(
            cu, name, trader, sector, pair, product, "market_context", "low", "neutral",
            0.55,
            f"{name}: sin alerta externa fuerte, mantener pricing segun perfil Human Edge.",
            f"Mercado {market_status}; liquidez {liquidity}; titular: {evidence_headline}",
            "Monitorear MarketPulse y usar el benchmark Human Edge como referencia principal.",
            source, source_url, published, now, macro,
        ))

    return signals[:3]


def _portfolio_market_signals(contexts: dict[str, dict], headlines: list[dict], macro: str, now: str) -> list[dict]:
    out = []
    h = _best_headline(headlines, "USD/PEN", "", "")
    for pair, ctx in contexts.items():
        out.append(_insight(
            "", "Cartera", "", "Portfolio", pair, "Spot", "market_context", "medium", "neutral",
            0.62,
            f"{pair}: {ctx.get('marketStatus', 'mercado')} con liquidez {ctx.get('liquidity', 'n/d')}.",
            f"Fuente {ctx.get('source', 'MarketPulse')}. Titular: {h.get('headline', 'n/d')}",
            "Actualizar clientes visibles para asignar esta senal por trader.",
            h.get("source", "MarketPulse"), h.get("sourceUrl") or h.get("url"), h.get("publishedAt") or now, now, macro,
        ))
    return out


def _build_news_factors(headlines: list[dict], contexts: dict[str, dict], insights: list[dict]) -> list[dict]:
    rows = headlines or _fallback_headlines()
    out = []
    for factor in FACTOR_DEFINITIONS:
        scored = []
        for h in rows:
            score = _factor_match_score(h, factor)
            if score > 0:
                scored.append((score + h.get("weight", 0), h))
        if not scored:
            scored = [(h.get("weight", 0), h) for h in rows[:3]]

        selected = [h for _, h in sorted(scored, key=lambda item: item[0], reverse=True)[:FACTOR_HEADLINE_TARGET]]
        if len(selected) < FACTOR_HEADLINE_TARGET:
            seen = {h.get("url") or h.get("headline") for h in selected}
            backfill = sorted(rows, key=lambda h: h.get("weight", 0), reverse=True)
            for h in backfill:
                key = h.get("url") or h.get("headline")
                if key in seen:
                    continue
                selected.append(h)
                seen.add(key)
                if len(selected) >= FACTOR_HEADLINE_TARGET:
                    break
        avg_weight = sum(_num(h.get("weight"), 0) for h in selected) / max(1, len(selected))
        related = [i for i in insights if _factor_for_signal_type(i.get("signalType")) == factor["id"]]
        high_count = sum(1 for i in related if i.get("severity") == "high")
        direction = _factor_direction(factor["id"], selected, related)
        severity = "high" if high_count or avg_weight >= 0.86 else "medium" if avg_weight >= 0.68 or related else "low"
        source_counts: dict[str, int] = {}
        for h in selected:
            source = h.get("source") or "Fuente"
            source_counts[source] = source_counts.get(source, 0) + 1
        top_source = sorted(source_counts.items(), key=lambda x: x[1], reverse=True)[0][0] if source_counts else "n/d"
        national_count = sum(1 for h in selected if h.get("region") == "national")
        out.append({
            "id": factor["id"],
            "label": factor["label"],
            "headlineCount": len(selected),
            "signalCount": len(related),
            "severity": severity,
            "direction": direction,
            "confidence": round(min(0.92, 0.48 + avg_weight * 0.32 + min(len(related), 4) * 0.04), 2),
            "summary": _factor_summary(factor["id"], selected, related, contexts),
            "newsIndicators": [
                {"label": "Titulares usados", "value": len(selected)},
                {"label": "Peso promedio", "value": f"{avg_weight * 100:.0f}%"},
                {"label": "Fuente principal", "value": top_source},
                {"label": "Foco local", "value": f"{national_count}/{len(selected)}"},
            ],
            "headlines": [_public_headline(h) for h in selected],
        })
    return out


def _build_commercial_opportunity(insights: list[dict], factors: list[dict], contexts: dict[str, dict]) -> dict:
    risk = sum(1 for i in insights if i.get("direction") == "risk")
    opp = sum(1 for i in insights if i.get("direction") == "opportunity")
    high = sum(1 for i in insights if i.get("severity") == "high")
    dominant = sorted(
        factors,
        key=lambda f: (f.get("signalCount", 0), f.get("confidence", 0), f.get("headlineCount", 0)),
        reverse=True,
    )[0] if factors else {}
    top_signal = sorted(insights, key=lambda i: (i.get("severity") == "high", i.get("confidence", 0)), reverse=True)
    pair = next(iter(contexts.keys()), "USD/PEN")
    ctx = contexts.get(pair, {}) if isinstance(contexts, dict) else {}
    if opp >= risk:
        title = "Activar conversaciones de cobertura y ejecucion"
        direction = "opportunity"
        action = "Priorizar clientes con urgencia, sofisticacion alta o producto Forward/NDF; abrir con el factor dominante y cerrar con rango de precio."
    else:
        title = "Defender precio y reducir riesgo de rechazo"
        direction = "risk"
        action = "Usar cotizaciones con validez corta, explicar liquidez/spread y preparar alternativa conservadora para clientes sensibles al precio."
    summary = (
        f"{dominant.get('label', 'Mercado')} concentra la lectura externa. "
        f"Human Edge detecta {opp} oportunidades, {risk} riesgos y {high} alertas altas sobre clientes visibles."
    )
    return {
        "title": title,
        "summary": summary,
        "direction": direction,
        "severity": "high" if high else "medium" if risk or opp else "low",
        "confidence": round(min(0.93, 0.58 + min(len(insights), 8) * 0.035 + high * 0.04), 2),
        "dominantFactor": dominant.get("label", "n/d"),
        "recommendedAction": action,
        "indicators": [
            {"label": "Factor dominante", "value": dominant.get("label", "n/d")},
            {"label": "Spot / referencia", "value": _format_context_price(ctx)},
            {"label": "Liquidez", "value": ctx.get("liquidity", "n/d")},
            {"label": "Clientes accionables", "value": len({i.get("cu") for i in insights if i.get("cu")})},
        ],
        "leadSignal": top_signal[0] if top_signal else None,
    }


def _build_suggested_clients(insights: list[dict], factors: list[dict]) -> list[dict]:
    factor_by_id = {f.get("id"): f.get("label") for f in factors}
    grouped: dict[str, dict] = {}
    for i in insights:
        cu = i.get("cu")
        if not cu:
            continue
        row = grouped.setdefault(cu, {
            "cu": cu,
            "clientName": i.get("clientName"),
            "trader": i.get("trader"),
            "sector": i.get("sector"),
            "pair": i.get("pair"),
            "product": i.get("product"),
            "signals": [],
            "score": 0.0,
        })
        severity_score = {"high": 3, "medium": 2, "low": 1}.get(i.get("severity"), 1)
        direction_bonus = 0.5 if i.get("direction") == "opportunity" else 0.25 if i.get("direction") == "risk" else 0
        row["signals"].append(i)
        row["score"] += severity_score + _num(i.get("confidence"), 0) + direction_bonus

    suggested = []
    for row in grouped.values():
        signals = sorted(row["signals"], key=lambda s: (s.get("severity") == "high", s.get("confidence", 0)), reverse=True)
        top = signals[0]
        factor_id = _factor_for_signal_type(top.get("signalType"))
        urgency = "Alta" if top.get("severity") == "high" else "Media" if top.get("severity") == "medium" else "Baja"
        # Detailed, actionable per-client summary: why + evidence + what to do,
        # composed from every signal the client triggered (not just the name).
        why_bits = [s.get("summary") for s in signals[:2] if s.get("summary")]
        evidence = top.get("evidence") or ""
        detail = " ".join(why_bits)
        if evidence:
            detail += f" Evidencia: {evidence}"
        suggested.append({
            "cu": row["cu"],
            "clientName": row["clientName"],
            "trader": row["trader"],
            "sector": row["sector"],
            "pair": row["pair"],
            "product": row["product"],
            "signalCount": len(signals),
            "severity": top.get("severity"),
            "urgency": urgency,
            "direction": top.get("direction"),
            "confidence": top.get("confidence"),
            "sourceFactor": factor_by_id.get(factor_id, "MarketPulse"),
            "source": top.get("source") or "MarketPulse",
            "reason": top.get("summary"),
            "detail": detail.strip(),
            "action": top.get("recommendedAction"),
            "leadType": top.get("signalType") or "market_signal",
            "score": round(row["score"], 2),
        })
    return sorted(suggested, key=lambda r: (r.get("severity") == "high", r.get("score", 0), r.get("confidence", 0)), reverse=True)[:20]


def suggested_clients_to_unified_leads(suggested: list[dict]) -> list[dict]:
    """Map MarketPulse suggested clients to the unified-leads contract so the
    Leads page indexes them automatically with the 'Market Pulse' tag."""
    rows = []
    for s in suggested or []:
        rows.append({
            "tag": "Market Pulse",
            "cu": s.get("cu"),
            "cliente": s.get("clientName"),
            "producto": s.get("product"),
            "moneda": s.get("pair") or "USD/PEN",
            "insight": s.get("reason") or "",
            "urgencia": s.get("urgency") or "Media",
            "confianza": s.get("confidence") or 0.5,
            "fuente": s.get("source") or s.get("sourceFactor") or "Market Pulse",
            "explicacion": s.get("detail") or "",
            "accion": s.get("action") or "",
            "lead_type": s.get("leadType") or "market_signal",
            "trader": s.get("trader") or "",
        })
    return rows


def _factor_match_score(headline: dict, factor: dict) -> float:
    text = f"{headline.get('headline', '')} {headline.get('summary', '')}".lower()
    score = 0.0
    if headline.get("category") in factor.get("categories", set()):
        score += 3.0
    score += sum(0.55 for keyword in factor.get("keywords", set()) if _has_keyword(text, {keyword}))
    if headline.get("region") == "national" and factor.get("id") in {"political", "dxy", "rates"}:
        score += 0.35
    return score


def _factor_direction(factor_id: str, headlines: list[dict], related: list[dict]) -> str:
    if any(i.get("direction") == "opportunity" for i in related):
        return "opportunity"
    if any(i.get("direction") == "risk" for i in related):
        return "risk"
    text = " ".join(f"{h.get('headline', '')} {h.get('summary', '')}" for h in headlines).lower()
    risk_terms = ("volatility", "volatil", "risk", "riesgo", "uncertainty", "incertidumbre", "surge", "cae", "fall")
    if any(term in text for term in risk_terms) or factor_id in {"political", "rates"}:
        return "risk"
    if factor_id == "commodities":
        return "opportunity"
    return "neutral"


def _factor_summary(factor_id: str, headlines: list[dict], related: list[dict], contexts: dict[str, dict]) -> str:
    top = (headlines[0] or {}).get("headline") if headlines else "Sin titular dominante"
    related_count = len(related)
    if factor_id == "rates":
        return f"Tasas y expectativas Fed/BCRP siguen moviendo el costo de oportunidad del USD. Titular lider: {top}. Senales cliente: {related_count}."
    if factor_id == "commodities":
        return f"Commodities relevantes para Peru pueden alterar oferta de divisas y timing de exportadores/importadores. Titular lider: {top}. Senales cliente: {related_count}."
    if factor_id == "dxy":
        pair = next(iter(contexts.keys()), "USD/PEN")
        ctx = contexts.get(pair, {}) if isinstance(contexts, dict) else {}
        return f"DXY/USD global se conecta con {pair} y liquidez {ctx.get('liquidity', 'n/d')}. Titular lider: {top}. Senales cliente: {related_count}."
    return f"Riesgo politico/regulatorio puede elevar cautela y demanda de cobertura. Titular lider: {top}. Senales cliente: {related_count}."


def _factor_for_signal_type(signal_type: str | None) -> str:
    return {
        "volatility_risk": "dxy",
        "liquidity_watch": "rates",
        "execution_window": "dxy",
        "hedge_context": "rates",
        "market_context": "dxy",
    }.get(signal_type or "", "dxy")


def _public_headline(headline: dict) -> dict:
    return {
        "headline": headline.get("headline"),
        "summary": headline.get("summary"),
        "url": headline.get("url"),
        "source": headline.get("source"),
        "sourceUrl": headline.get("sourceUrl"),
        "category": headline.get("category"),
        "region": headline.get("region"),
        "publishedAt": headline.get("publishedAt"),
        "weight": headline.get("weight"),
    }


def _format_context_price(ctx: dict) -> str:
    if ctx.get("buy") is not None and ctx.get("sell") is not None:
        return f"{_num(ctx.get('buy')):.3f}/{_num(ctx.get('sell')):.3f}"
    if ctx.get("spot") is not None:
        return f"{_num(ctx.get('spot')):.4f}"
    return "n/d"


def _insight(cu, name, trader, sector, pair, product, signal_type, severity, direction, confidence,
             summary, evidence, action, source, source_url, published, generated, macro):
    key = f"{cu}|{pair}|{signal_type}|{published}|{summary}"
    return {
        "id": "MP-" + str(abs(hash(key)))[:10],
        "source": source or "MarketPulse",
        "sourceUrl": source_url or "",
        "publishedAt": published,
        "generatedAt": generated,
        "pair": pair,
        "product": product,
        "sector": sector,
        "cu": cu,
        "clientName": name,
        "trader": trader,
        "signalType": signal_type,
        "severity": severity,
        "direction": direction,
        "confidence": round(float(confidence), 2),
        "summary": summary,
        "evidence": evidence,
        "recommendedAction": action,
        "macroAnalysis": macro,
        "icon": "sparkles" if direction == "opportunity" else "alert" if direction == "risk" else "globe",
        "tone": "var(--green-700)" if direction == "opportunity" else "var(--reject)" if direction == "risk" else "var(--blue)",
    }


def _safe_market_context(pair: str) -> dict:
    try:
        return get_market_context(pair)
    except Exception:
        return {
            "pair": pair,
            "marketStatus": "No disponible",
            "realizedVolatility": None,
            "liquidity": "No disponible",
            "session": "No disponible",
            "source": "Fallback",
            "warnings": ["MarketPulse no pudo leer contexto de mercado."],
        }


def _market_analysis_prompt(headlines: list[dict], contexts: dict[str, dict]) -> str:
    indexed = _indexed_top_headlines(headlines, 10)
    lines = [
        "Eres el analista macro FX senior de Human Edge, integrado en una mesa de banca corporativa peruana (USD/PEN).",
        "Tu lector es un trader que decide spreads y coberturas HOY. No agregues noticias: analízalas.",
        "Estructura tu respuesta en Markdown con estas secciones (máximo 10 líneas total):",
        "**Lectura del día** — 1-2 frases: la narrativa dominante y su dirección probable para USD/PEN hoy.",
        "**Por qué importa** — 3 bullets conectando titulares concretos (cítalos por índice [n]).",
        "Conecta cada titular con el tipo de cliente afectado: exportador de cobre, importador, tesorería corporativa, empresa minera, etc.",
        "**Clientes a contactar** — 2-3 bullets con el tipo de cliente y el argumento de venta derivado de las noticias.",
        "**Acción para la mesa** — 2 bullets concretos: cómo ajustar spreads/timing/productos hoy.",
        "No inventes datos fuera de los titulares y el contexto. Sé específico, no genérico. Cita titulares.",
        "",
        "Contexto de mercado:",
    ]
    for pair, ctx in contexts.items():
        lines.append(
            f"- {pair}: spot={ctx.get('spot')}, estado={ctx.get('marketStatus')}, "
            f"vol={ctx.get('realizedVolatility')}, liquidez={ctx.get('liquidity')}, fuente={ctx.get('source')}"
        )
    lines.append("")
    lines.append("Titulares (usa el índice [n] para citarlos):")
    for h in indexed:
        lines.append(f"[{h['index']}] ({h.get('category')}/{h.get('source')}) {h.get('headline')}: {h.get('summary', '')}")
    return "\n".join(lines)


def _build_rule_macro_analysis(headlines: list[dict], contexts: dict[str, dict]) -> str:
    """Traceable fallback analysis. Mirrors the AI structure (lectura · por qué ·
    acción) and references the indexed top headlines so the Home summary can
    link each claim to a source."""
    indexed = _indexed_top_headlines(headlines, 10)
    cats: dict[str, int] = {}
    for h in headlines:
        cats[h.get("category", "other")] = cats.get(h.get("category", "other"), 0) + 1
    dominant_cats = [k for k, _ in sorted(cats.items(), key=lambda kv: kv[1], reverse=True)[:2]]
    cat_label = {
        "fx": "tipo de cambio", "rates": "tasas (Fed/BCRP)", "commodities": "commodities",
        "political": "factor político", "macro": "macro", "trade": "comercio", "other": "mercado",
    }
    dominant = " y ".join(cat_label.get(c, c) for c in dominant_cats) or "mercado"

    pair_bits = []
    risk_bias = False
    for pair, ctx in contexts.items():
        status = str(ctx.get("marketStatus") or "n/d")
        if status in {"Volátil", "Alta volatilidad", "Crisis"} or str(ctx.get("liquidity")) == "Baja":
            risk_bias = True
        if ctx.get("buy") is not None and ctx.get("sell") is not None:
            pair_bits.append(f"{pair} C {ctx.get('buy'):.3f} / V {ctx.get('sell'):.3f} ({status.lower()})")
        else:
            pair_bits.append(f"{pair} {status.lower()}, liquidez {str(ctx.get('liquidity', 'n/d')).lower()}")

    national = [h for h in indexed if h.get("region") == "national"][:2]
    intl = [h for h in indexed if h.get("region") != "national"][:2]
    why_bits = []
    for h in national:
        why_bits.append(f"- Local: {h['headline']} [{h['index']}] — toca directo el flujo USD/PEN de la cartera.")
    for h in intl:
        why_bits.append(f"- Global: {h['headline']} [{h['index']}] — define el tono del dólar y el apetito por riesgo EM.")
    if not why_bits:
        why_bits = ["- Sin titulares dominantes; operar con el benchmark Human Edge como referencia."]

    if risk_bias:
        actions = ("- Cotizar con validez corta y justificar spread con volatilidad/liquidez; "
                   "preparar alternativa conservadora para los sensibles al precio.\n"
                   "- Priorizar conversaciones de cobertura (Forward/NDF) con exportadores e importadores expuestos.")
    else:
        actions = ("- Mercado ordenado: ventana para activar a los clientes con flujo pendiente "
                   "y defender margen con spreads dentro del rango habitual.\n"
                   "- Usar los titulares indexados como gancho comercial en las llamadas del día.")

    return (
        f"**Lectura del día** — La narrativa dominante es {dominant}. Contexto FX: {'; '.join(pair_bits)}.\n\n"
        f"**Por qué importa**\n" + "\n".join(why_bits) + "\n\n"
        f"**Acción para la mesa**\n{actions}"
    )


def _call_ollama(prompt: str) -> str | None:
    payload = {
        "model": model_name(),
        "stream": False,
        "think": False,
        # Keep the model resident for 30 min so a second refresh skips the
        # ~8s cold load; cap generation so the structured read stays bounded.
        "keep_alive": "30m",
        "options": {"temperature": 0.25, "num_predict": 420},
        "messages": [
            {"role": "system", "content": "Responde en espanol, formato Markdown, conciso y accionable."},
            {"role": "user", "content": "/no_think\n" + prompt + "\n/no_think"},
        ],
    }
    data = _http_post_json(chat_endpoint(), payload, timeout=AI_TIMEOUT)
    if not data:
        return None
    message = data.get("message") or {}
    return (message.get("content") or "").strip() or None


def _call_groq(prompt: str) -> str | None:
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        return None
    model = os.environ.get("GROQ_MODEL") or os.environ.get("HE_LOCAL_AI_MODEL") or os.environ.get("KYO_LOCAL_AI_MODEL") or "llama-3.3-70b-versatile"
    payload = {
        "model": model,
        "temperature": 0.25,
        "max_tokens": 520,
        "messages": [
            {"role": "system", "content": "Responde en espanol, formato Markdown, conciso y accionable."},
            {"role": "user", "content": prompt},
        ],
    }
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    data = _http_post_json("https://api.groq.com/openai/v1/chat/completions", payload, headers=headers, timeout=AI_TIMEOUT)
    try:
        return data["choices"][0]["message"]["content"].strip()
    except Exception:
        return None


def _ai_provider_name() -> str:
    return provider_name()


_BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
               "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")


def _http_get(url: str) -> str | None:
    req = urllib.request.Request(url, headers={"User-Agent": _BROWSER_UA})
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
            except Exception:
                return None
        return None


def _http_post_json(url: str, payload: dict, headers: dict | None = None, timeout: int = HTTP_TIMEOUT) -> dict | None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    hdrs = {"Content-Type": "application/json"}
    hdrs.update(headers or {})
    req = urllib.request.Request(url, data=body, headers=hdrs, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except Exception as e:
        # On Windows the SSL error is wrapped in URLError; unwrap to detect it.
        _reason = getattr(e, "reason", e)
        if isinstance(_reason, ssl.SSLError) or isinstance(e, ssl.SSLError):
            try:
                ctx = ssl._create_unverified_context()
                with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                    return json.loads(resp.read().decode("utf-8", "replace"))
            except Exception:
                return None
        return None


_SSL_CTX = None


def _ssl_context():
    """Verified SSL context, preferring certifi's CA bundle. Without this, RSS
    feeds fail on macOS with 'certificate verify failed' and MarketPulse silently
    falls back to static headlines. Cached after first build."""
    global _SSL_CTX
    if _SSL_CTX is not None:
        return _SSL_CTX
    try:
        import certifi
        _SSL_CTX = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        try:
            _SSL_CTX = ssl.create_default_context()
        except Exception:
            _SSL_CTX = None
    return _SSL_CTX


def _text(item, tag: str) -> str:
    found = item.find(tag)
    return unescape((found.text or "").strip()) if found is not None and found.text else ""


def _clean_html(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = re.sub(r"\s+", " ", value).strip()
    return unescape(value)


def _parse_pubdate(value: str) -> str | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).isoformat()
    except Exception:
        return None


def _has_keyword(text: str, keywords) -> bool:
    """Word-boundary keyword match so short tokens (sol, fx, pen, usd) don't fire
    on unrelated words (sold, solar, open, spend)."""
    for kw in keywords:
        if " " in kw:
            if kw in text:
                return True
        elif re.search(r"\b" + re.escape(kw) + r"\b", text):
            return True
    return False


def _classify(text: str) -> str:
    low = (text or "").lower()
    for category in ("fx", "rates", "commodities", "macro", "political", "trade"):
        if _has_keyword(low, CATEGORY_KEYWORDS[category]):
            return category
    return "other"


_ALL_CATEGORY_KEYWORDS = {k for kws in CATEGORY_KEYWORDS.values() for k in kws}


def _headline_weight(title: str, summary: str, category: str, region: str, source: str) -> float:
    title_low = (title or "").lower()
    text = (title + " " + summary).lower()
    # The headline itself must look market-related. General feeds (Bloomberg/Yahoo)
    # carry sports/lifestyle items whose summary trips a keyword by accident; those
    # should never become the "titular líder".
    title_relevant = _has_keyword(title_low, _ALL_CATEGORY_KEYWORDS)
    score = CATEGORY_WEIGHTS.get(category, 0.55)
    if not title_relevant:
        score = min(score, 0.25)
    if region == "national":
        score += 0.08
    if source in {"Bloomberg", "WSJ", "Wall Street Journal", "CNBC", "MarketWatch",
                  "Reuters", "ForexFactory", "Forex Factory", "ForexCrunch", "DF"}:
        score += 0.04
    if any(k in text for k in ("peru", "perú", "bcrp", "sol", "pen", "cobre", "copper")):
        score += 0.1
    return round(max(0.1, min(1.0, score)), 3)


def _fallback_headlines() -> list[dict]:
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    return [{**h, "publishedAt": h.get("publishedAt") or now} for h in FALLBACK_HEADLINES]


def _client_pair(client: dict) -> str:
    stats = client.get("stats") or {}
    return client.get("pair") or stats.get("mainPair") or client.get("moneda") or "USD/PEN"


def _best_headline(headlines: list[dict], pair: str, product: str, sector: str) -> dict:
    terms = {pair.split("/")[0].lower(), pair.split("/")[-1].lower(), str(product).lower(), str(sector).lower()}
    ranked = []
    for h in headlines or _fallback_headlines():
        text = f"{h.get('headline', '')} {h.get('summary', '')}".lower()
        boost = sum(0.05 for t in terms if t and t in text)
        ranked.append((h.get("weight", 0) + boost, h))
    return sorted(ranked, key=lambda x: x[0], reverse=True)[0][1]


def _num(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except Exception:
        return default

