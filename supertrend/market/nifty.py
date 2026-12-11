from csv import DictReader
from io import StringIO
from time import time
from urllib.request import urlopen

from ..cache import write_cache
from ..settings import HISTORY_DIR
from .stocks import SYMBOL


CONSTITUENTS_URL = 'https://archives.nseindia.com/content/indices/ind_niftytotalmarket_list.csv'
CONSTITUENTS_CACHE = HISTORY_DIR / 'nifty-total-market.csv'
REFRESH_SECONDS = 24 * 60 * 60


def parse_constituents(csv_text):
    symbols = frozenset(
        symbol for row in DictReader(StringIO(csv_text))
        if SYMBOL.fullmatch(symbol := (row.get('Symbol') or '').strip().upper())
    )
    # Corporate actions can temporarily bring the official count above 750.
    if not 750 <= len(symbols) <= 800:
        raise ValueError('The Nifty Total Market constituent file is incomplete.')
    return symbols


def load_constituents():
    try:
        return parse_constituents(CONSTITUENTS_CACHE.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return frozenset()


def refresh_constituents():
    cached = load_constituents()
    if cached and time() - CONSTITUENTS_CACHE.stat().st_mtime < REFRESH_SECONDS:
        return cached
    with urlopen(CONSTITUENTS_URL, timeout=8) as response:
        text = response.read().decode('utf-8-sig')
    symbols = parse_constituents(text)
    write_cache(CONSTITUENTS_CACHE, 'w', lambda file: file.write(text))
    return symbols
