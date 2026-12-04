"""Outside data for widgets: weather (Open-Meteo) and stock prices (Yahoo). Never raises; None = unknown."""
import json
import time
import urllib.parse
import urllib.request

from now_playing import HEADERS

_cache = {}  # key -> (when fetched, value)


def fetch_text(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=10) as reply:
        return reply.read().decode("utf-8")


def cached(key, max_age, keep_for, fetch):
    """fetch() at most every max_age seconds; on failure the last value is used while it is younger than keep_for."""
    when, value = _cache.get(key, (0.0, None))
    if time.time() - when < max_age:
        return value
    try:
        fresh = fetch()
    except Exception:
        fresh = None
    if fresh is not None:
        _cache[key] = (time.time(), fresh)
        return fresh
    return value if time.time() - when < keep_for else None


def parse_weather(text):
    try:
        value = json.loads(text)["current"]["temperature_2m"]
        return float(value) if value is not None else None
    except (ValueError, KeyError, TypeError):
        return None


def weather(lat, lon):
    """Degrees C now; refreshed every 15 min, an old value is kept up to an hour if the site is down."""
    query = urllib.parse.urlencode({"latitude": lat, "longitude": lon, "current": "temperature_2m"})
    return cached(("weather", lat, lon), 15 * 60, 60 * 60,
                  lambda: parse_weather(fetch_text(f"https://api.open-meteo.com/v1/forecast?{query}")))


def parse_stock(text):
    try:
        meta = json.loads(text)["chart"]["result"][0]["meta"]
        price, before = meta["regularMarketPrice"], meta["chartPreviousClose"]
        return (float(price), (price - before) / before * 100) if price and before else None
    except (ValueError, KeyError, TypeError, IndexError):
        return None


def stock(symbol):
    """(price, change % since the previous close), refreshed every 5 min.
    Source chosen 2026-12-02: Yahoo's chart endpoint, no key (Stooq returned 404).
    shortcut: unofficial endpoint, may change; switch to a keyed API if it breaks."""
    symbol = symbol.upper()
    return cached(("stock", symbol), 5 * 60, 30 * 60,
                  lambda: parse_stock(fetch_text(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}")))


def self_check():
    good = '{"current_units":{"temperature_2m":"°C"},"current":{"time":"2026-12-02T18:00","temperature_2m":16.6}}'
    assert parse_weather(good) == 16.6
    assert parse_weather('{"current":{"temperature_2m":null}}') is None
    assert parse_weather("") is None
    quote = '{"chart":{"result":[{"meta":{"symbol":"AAPL","regularMarketPrice":351.27,"chartPreviousClose":340.0}}],"error":null}}'
    price, change = parse_stock(quote)
    assert price == 351.27 and round(change, 2) == 3.31
    assert parse_stock('{"chart":{"result":[{"meta":{"regularMarketPrice":null,"chartPreviousClose":1}}]}}') is None
    assert parse_stock('{"chart":{"result":null,"error":{"code":"Not Found"}}}') is None
    assert parse_stock("") is None
