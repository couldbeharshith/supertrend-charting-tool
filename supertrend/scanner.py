from concurrent.futures import ThreadPoolExecutor, as_completed
from csv import writer
from dataclasses import dataclass
from datetime import datetime
from threading import Event
from time import monotonic

from .cache import write_cache
from .indicators import trend_lines
from .market import history, stocks
from .settings import INDICATOR_LENGTHS, LOG_DIR, MARKET_TIMEZONE


@dataclass(frozen=True)
class ScanResult:
    tickers: tuple[str, ...]
    checked: int
    unavailable: int
    short_history: int = 0


def _in_uptrend(prices):
    if len(prices) < max(length for length, _ in INDICATOR_LENGTHS):
        return None
    directions = [line.last_direction if line else None for line in trend_lines(prices)]
    return None if None in directions else all(directions)


def scan_uptrends(stop: Event | None = None, progress=None, *, tickers=None) -> ScanResult:
    stop = stop if stop is not None else Event()
    tickers = tuple(stocks.load_directory().stocks) if tickers is None else tickers
    cache_date = datetime.now(MARKET_TIMEZONE).strftime('%d-%m-%Y')
    matches, unavailable, missing = [], [], []
    checked = 0
    short_history = 0
    next_report = 0
    required_bars = max(length for length, _ in INDICATOR_LENGTHS)

    def record(ticker, result, bars):
        nonlocal checked, short_history, next_report
        checked += 1
        if result is True:
            matches.append(ticker)
        elif result is None:
            unavailable.append(ticker)
            if 0 < bars < required_bars:
                short_history += 1
        if progress and (monotonic() >= next_report or (result is True and len(matches) == 1)):
            progress(ScanResult(tuple(sorted(matches)), checked, len(unavailable), short_history))
            next_report = monotonic() + 0.25

    for ticker in tickers:
        if stop.is_set():
            break
        prices = history.cached_prices(ticker, cache_date)
        if len(prices) < 2:
            missing.append(ticker)
        else:
            record(ticker, _in_uptrend(prices), len(prices))

    if missing and not stop.is_set():
        with ThreadPoolExecutor(max_workers=8) as executor:
            def fetch(ticker):
                if stop.is_set():
                    return None, 0
                prices = history.current_prices(ticker, cache_date)
                return _in_uptrend(prices), len(prices)

            pending = {executor.submit(fetch, ticker): ticker for ticker in missing}
            for future in as_completed(pending):
                if stop.is_set():
                    executor.shutdown(cancel_futures=True)
                    break
                record(pending[future], *future.result())

    matches = tuple(sorted(matches))
    if not stop.is_set():
        write_cache(LOG_DIR / f'UptrendTickers_{cache_date}.csv', 'w',
                    lambda file: writer(file).writerows([ticker.removesuffix('.NS')] for ticker in matches))
        write_cache(LOG_DIR / 'ErrorTickers.csv', 'w', lambda file: writer(file).writerows([ticker] for ticker in unavailable))
    return ScanResult(matches, checked, len(unavailable), short_history)


if __name__ == '__main__':
    scan_uptrends()
