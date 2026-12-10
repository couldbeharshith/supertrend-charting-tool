from csv import DictReader
from dataclasses import dataclass
import re

from globals import DATABASE, TICKERS


@dataclass(frozen=True)
class Stock:
    symbol: str
    name: str = ''

    @property
    def ticker(self):
        return f'{self.symbol}.NS'


def bundled_stocks():
    with (DATABASE / 'Init Data' / 'mcap.csv').open(encoding='utf-8-sig', newline='') as file:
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
        elif name_terms and all(term in stock.name.upper() for term in name_terms):
            names.append(stock)
    return tuple(exact + prefixes + symbols + names)
