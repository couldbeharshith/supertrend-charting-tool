from csv import DictReader
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
import gzip
import json
import re
from urllib.request import urlopen

from ..cache import write_cache
from ..settings import DATABASE, DATA_DIR, TICKERS


DIRECTORY_URL = 'https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz'
DIRECTORY_CACHE = DATABASE / 'Temp' / 'nse-stocks.json'
MARKET_TIMEZONE = timezone(timedelta(hours=5, minutes=30))
STOCK_SERIES = {'EQ', 'BE', 'BZ', 'SM', 'ST'}
SYMBOL = re.compile(r'[A-Z0-9][A-Z0-9&_-]*')
ISIN = re.compile(r'INE[A-Z0-9]{9}')


@dataclass(frozen=True)
class Stock:
    symbol: str
    name: str = ''
    isin: str = ''
    aliases: tuple[str, ...] = ()

    @property
    def ticker(self):
        return f'{self.symbol}.NS'


@dataclass(frozen=True)
class StockDirectory:
    stocks: dict[str, Stock]
    edition: date | None = None


def bundled_stocks():
    with (DATA_DIR / 'market_cap.csv').open(encoding='utf-8-sig', newline='') as file:
        names = {row['Symbol'].strip(): row['Company Name'].strip() for row in DictReader(file)}
    return {ticker: Stock(ticker.removesuffix('.NS'), names.get(ticker.removesuffix('.NS'), ''))
            for ticker in TICKERS}


def search_stocks(stocks, query):
    symbol_query = query.strip().upper().removesuffix('.NS')
    if not symbol_query:
        return tuple(stocks)

    name_terms = re.findall(r'\w+', symbol_query)
    exact, prefixes, symbols, names = [], [], [], []
    for stock in stocks:
        if stock.symbol == symbol_query:
            exact.append(stock)
        elif stock.symbol.startswith(symbol_query):
            prefixes.append(stock)
        elif symbol_query in stock.symbol:
            symbols.append(stock)
        elif name_terms and any(all(term in label.upper() for term in name_terms)
                                for label in (stock.name, *stock.aliases)):
            names.append(stock)
    return tuple(exact + prefixes + symbols + names)


def directory_edition():
    # Upstox usually publishes around 06:00 IST. Wait until 06:30 for the new edition.
    return (datetime.now(MARKET_TIMEZONE) - timedelta(hours=6, minutes=30)).date()


def load_directory():
    try:
        payload = json.loads(DIRECTORY_CACHE.read_text(encoding='utf-8'))
        edition = date.fromisoformat(payload['edition'])
        stocks = {}
        for row in payload['stocks']:
            stock = Stock(row['symbol'], row['name'], row['isin'], tuple(row['aliases']))
            if (not SYMBOL.fullmatch(stock.symbol) or not ISIN.fullmatch(stock.isin)
                    or not stock.name or not isinstance(stock.name, str)
                    or not all(isinstance(alias, str) for alias in stock.aliases)):
                raise ValueError('Invalid cached stock')
            stocks[stock.ticker] = stock
        if stocks:
            return StockDirectory(stocks, edition)
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return StockDirectory(bundled_stocks())


def _listed_stocks(rows, previous):
    if not isinstance(rows, list):
        raise ValueError('Expected a list of NSE instruments')
    known_by_isin = {stock.isin: stock for stock in previous.values() if stock.isin}
    stocks = {}
    for row in rows:
        if row['segment'] != 'NSE_EQ' or row['instrument_type'] not in STOCK_SERIES:
            continue
        isin = row.get('isin') or ''
        if not ISIN.fullmatch(isin):
            continue
        symbol = row['trading_symbol'].strip().upper()
        name = row['name'].strip()
        if not SYMBOL.fullmatch(symbol) or not name:
            raise ValueError('Invalid NSE stock in instrument file')
        aliases = [row.get('short_name') or '']
        old = known_by_isin.get(isin) or previous.get(f'{symbol}.NS')
        if old and (not old.isin or old.isin == isin):
            aliases.extend((old.symbol, old.name, *old.aliases))
        aliases = tuple(dict.fromkeys(alias.strip().upper() for alias in aliases
                                      if alias.strip().upper() not in ('', symbol, name.upper())))
        stock = Stock(symbol, name, isin, aliases)
        stocks[stock.ticker] = stock
    return dict(sorted(stocks.items()))


def refresh_directory():
    edition = directory_edition()
    previous = load_directory()
    if previous.edition == edition:
        return previous
    with urlopen(DIRECTORY_URL, timeout=12) as response, gzip.GzipFile(fileobj=response) as stream:
        rows = json.load(stream)
    stocks = _listed_stocks(rows, previous.stocks)
    if len(stocks) < len(previous.stocks) * 0.8:
        raise ValueError('NSE instrument file is unexpectedly small')
    payload = {'edition': edition.isoformat(), 'stocks': [asdict(stock) for stock in stocks.values()]}
    write_cache(DIRECTORY_CACHE, 'w', lambda file: json.dump(payload, file))
    return StockDirectory(stocks, edition)
