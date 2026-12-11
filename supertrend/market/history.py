import logging
from datetime import date, datetime
from pickle import PickleError, dump, load
from threading import Lock

import numpy as np
import pandas as pd
import yfinance as yf
from yfinance.exceptions import YFTickerMissingError

from ..cache import write_cache
from ..settings import HISTORY_DIR, INTERVAL, PERIOD


logger = logging.getLogger(__name__)
PRICE_COLUMNS = ['High', 'Low', 'Close']
price_locks = [Lock() for _ in range(64)]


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
    return HISTORY_DIR / cache_date / 'Historical Data' / f'{ticker.removesuffix(".NS")}_{PERIOD}_{INTERVAL}_{cache_date}.bin'


def _read_prices(path):
    try:
        with path.open('rb') as file:
            return _clean_prices(load(file))
    except (OSError, EOFError, PickleError, ValueError, ImportError, AttributeError):
        return pd.DataFrame()


def cached_prices(ticker, cache_date):
    return _read_prices(_history_path(ticker, cache_date))


def current_prices(ticker, cache_date):
    path = _history_path(ticker, cache_date)
    with price_locks[hash(ticker) % len(price_locks)]:
        prices = cached_prices(ticker, cache_date)
        if len(prices) >= 2:
            return prices

        try:
            history = yf.Ticker(ticker).history(period=PERIOD, interval=INTERVAL, timeout=8, raise_errors=True)
        except YFTickerMissingError as exc:
            logger.debug('No Yahoo Finance price history for %s: %s', ticker, exc)
            return pd.DataFrame()
        except Exception as exc:
            logger.warning('Yahoo Finance history request failed for %s: %s', ticker, exc)
            return pd.DataFrame()
        prices = _clean_prices(history)
        if len(prices) >= 2:
            write_cache(path, 'wb', lambda file: dump(prices, file))
        return prices


def older_prices(ticker, today):
    def folder_date(name):
        try:
            return datetime.strptime(name, '%d-%m-%Y').date()
        except ValueError:
            return date.min

    dates = [folder.name for folder in HISTORY_DIR.iterdir() if folder.is_dir()] if HISTORY_DIR.is_dir() else []
    for cache_date in sorted(dates, key=folder_date, reverse=True):
        if date.min < folder_date(cache_date) < today:
            prices = cached_prices(ticker, cache_date)
            if len(prices) >= 2:
                return prices, cache_date
    return pd.DataFrame(), today.strftime('%d-%m-%Y')
