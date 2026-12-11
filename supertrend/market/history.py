import logging
from dataclasses import dataclass
from datetime import date, datetime
from pickle import PickleError, dump, load
from time import monotonic

import numpy as np
import pandas as pd
import yfinance as yf
from yfinance.exceptions import YFRateLimitError, YFTickerMissingError

from ..cache import write_cache
from ..settings import CACHE_DIR, INTERVAL, PERIOD


logger = logging.getLogger(__name__)
PRICE_COLUMNS = ['High', 'Low', 'Close']
REQUEST_INTERVAL = 1.0
RATE_LIMIT_BACKOFF = (60, 120, 240, 480, 900)


class HistoryPreparationError(Exception):
    pass


@dataclass(frozen=True)
class HistoryProgress:
    completed: int
    total: int
    ticker: str = ''
    wait_seconds: int = 0
    saved_ticker: str = ''


def _clean_prices(df):
    if not isinstance(df, pd.DataFrame) or df.empty or not isinstance(df.index, pd.DatetimeIndex):
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy()
        df.columns = df.columns.get_level_values(0)
        df = df.loc[:, ~df.columns.duplicated()]
    if not set(PRICE_COLUMNS).issubset(df.columns):
        return pd.DataFrame()

    prices = df[PRICE_COLUMNS].apply(pd.to_numeric, errors='coerce').replace([np.inf, -np.inf], np.nan)
    prices = prices.loc[prices.index.notna()].dropna().sort_index()
    return prices.loc[~prices.index.duplicated(keep='last')]


def _history_path(ticker, cache_date):
    filename = f'{ticker.removesuffix(".NS")}_{PERIOD}_{INTERVAL}_{cache_date}.bin'
    return CACHE_DIR / cache_date / 'prices' / filename


def _read_prices(path):
    try:
        with path.open('rb') as file:
            saved = load(file)
        if isinstance(saved, pd.DataFrame):
            if saved.empty:
                return saved
            cleaned = _clean_prices(saved)
            if not cleaned.empty:
                return cleaned
    except (OSError, EOFError, PickleError, ValueError, ImportError, AttributeError):
        pass
    return None


def cached_prices(ticker, cache_date):
    prices = _read_prices(_history_path(ticker, cache_date))
    return pd.DataFrame() if prices is None else prices


def prepare_history(tickers, cache_date, stop, progress, *, preferred_ticker=None):
    """Fill the daily cache, giving the selected chart the next available request."""
    pending = dict.fromkeys(tickers)
    total = len(pending)
    next_request = 0.0
    last_report = 0.0
    while pending:
        if stop.is_set():
            return
        completed = total - len(pending)
        preferred = preferred_ticker() if preferred_ticker else None
        ticker = preferred if preferred in pending else next(iter(pending))
        del pending[ticker]
        path = _history_path(ticker, cache_date)
        if _read_prices(path) is not None:
            if monotonic() - last_report >= 0.25:
                progress(HistoryProgress(completed + 1, total))
                last_report = monotonic()
            continue

        rate_limits = 0
        failures = 0
        while not stop.wait(max(0, next_request - monotonic())):
            progress(HistoryProgress(completed, total, ticker))
            next_request = monotonic() + REQUEST_INTERVAL
            try:
                prices = yf.Ticker(ticker).history(period=PERIOD, interval=INTERVAL, timeout=8, raise_errors=True)
            except YFRateLimitError:
                delay = RATE_LIMIT_BACKOFF[min(rate_limits, len(RATE_LIMIT_BACKOFF) - 1)]
                rate_limits += 1
                logger.warning('Yahoo Finance rate limit at %s. Pausing history downloads for %s seconds.', ticker, delay)
                progress(HistoryProgress(completed, total, ticker, delay))
                if stop.wait(delay):
                    return
                continue
            except YFTickerMissingError:
                prices = pd.DataFrame()
            except Exception as exc:
                failures += 1
                if failures == 3:
                    raise HistoryPreparationError(f'Yahoo Finance could not download {ticker}. Retry to resume.') from exc
                if stop.wait(5 * failures):
                    return
                continue
            prices = _clean_prices(prices)
            write_cache(path, 'wb', lambda file: dump(prices, file))
            progress(HistoryProgress(completed + 1, total, saved_ticker=ticker))
            break
        else:
            return
    progress(HistoryProgress(total, total))


def older_cache_dates(today):
    def folder_date(name):
        try:
            return datetime.strptime(name, '%d-%m-%Y').date()
        except ValueError:
            return date.min

    dates = [folder.name for folder in CACHE_DIR.iterdir() if folder.is_dir()] if CACHE_DIR.is_dir() else []
    return tuple(cache_date for day, cache_date in sorted(
        ((folder_date(name), name) for name in dates), reverse=True) if date.min < day < today)


def older_prices(ticker, today, cache_dates=None):
    for cache_date in older_cache_dates(today) if cache_dates is None else cache_dates:
        prices = cached_prices(ticker, cache_date)
        if len(prices) >= 2:
            return prices, cache_date
    return pd.DataFrame(), today.strftime('%d-%m-%Y')
