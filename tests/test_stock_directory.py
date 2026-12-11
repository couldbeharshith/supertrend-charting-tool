from datetime import datetime, timedelta
import gzip
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import pandas as pd

from supertrend import charts, scanner
from supertrend.market import history, listings, stocks


class StockDirectoryTests(TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(stocks, 'DIRECTORY_CACHE', self.folder / 'stocks.json'))
        self.enterContext(patch.object(listings, 'LISTING_CACHE', self.folder / 'listings.json'))
        self.enterContext(patch.object(history, 'HISTORY_DIR', self.folder / 'history'))
        self.enterContext(patch.object(scanner, 'LOG_DIR', self.folder))
        self.stock = stocks.Stock('NEWCO', 'New Company Limited', 'INE00H001014')

    def test_search_can_select_a_renamed_stock(self):
        old = stocks.Stock('OLDCO', 'Former Company Limited', self.stock.isin)
        instrument = dict(segment='NSE_EQ', instrument_type='EQ', isin=self.stock.isin,
                          name=self.stock.name, trading_symbol=self.stock.symbol)
        directory = stocks._listed_stocks([instrument], {old.ticker: old})
        for query in ('newco.ns', 'new company', 'oldco', 'former company'):
            with self.subTest(query=query):
                self.assertEqual(stocks.search_stocks(directory.values(), query)[0].ticker, self.stock.ticker)

    def test_failed_refresh_preserves_the_previous_directory(self):
        edition = stocks.directory_edition()
        stock = self.stock
        stocks.DIRECTORY_CACHE.write_text(json.dumps({
            'edition': (edition - timedelta(days=1)).isoformat(),
            'stocks': [dict(symbol=stock.symbol, name=stock.name, isin=stock.isin, aliases=[])],
        }), encoding='utf-8')
        before = stocks.DIRECTORY_CACHE.read_bytes()
        with patch.object(stocks, 'urlopen', return_value=io.BytesIO(gzip.compress(b'[]'))):
            with self.assertRaisesRegex(ValueError, 'unexpectedly small'):
                stocks.refresh_directory()
        self.assertEqual(stocks.DIRECTORY_CACHE.read_bytes(), before)
        self.assertEqual(stocks.load_directory().stocks[stock.ticker], stock)

    def test_listings_join_by_isin_even_after_a_symbol_change(self):
        day = datetime.now(stocks.MARKET_TIMEZONE).date() - timedelta(days=1)
        source = self.folder / 'EQUITY_L.csv'
        source.write_text('SYMBOL, DATE OF LISTING, ISIN NUMBER\n'
                          f'OLDCO,{day:%d-%b-%Y},{self.stock.isin}\n', encoding='utf-8-sig')
        self.assertEqual(listings.import_listing_dates([source]), {self.stock.isin: day})
        self.assertEqual(listings.recent_stocks([self.stock], listings.load_listing_dates()), [self.stock])

    def test_new_stock_can_chart_before_it_qualifies_for_uptrend(self):
        ticker = self.stock.ticker
        prices = pd.DataFrame({'High': [11, 12], 'Low': [9, 10], 'Close': [10, 11]},
                              index=pd.to_datetime(['2026-01-01', '2026-01-02']))
        directory = stocks.StockDirectory({ticker: self.stock})
        with patch.object(charts, 'load_directory', return_value=directory):
            with patch.object(history, 'current_prices', return_value=prices.iloc[:1]):
                with self.assertRaisesRegex(charts.ChartUnavailable, 'one daily bar'):
                    charts.get_chart(ticker)
            with patch.object(history, 'current_prices', return_value=prices):
                chart = charts.get_chart(ticker)
                scan = scanner.scan_uptrends(tickers=(ticker,))
        self.assertTrue(chart.path.is_file())
        self.assertEqual(chart.directions, (None, None, None))
        self.assertEqual(scan, scanner.ScanResult((), 1, 1, short_history=1))
