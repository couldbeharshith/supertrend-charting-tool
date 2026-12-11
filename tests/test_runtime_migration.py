from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.migrate_runtime import migrate


class RuntimeMigrationTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.cache = self.root / 'Database' / 'Temp'
        self.cache.mkdir(parents=True)

    def test_migration_preserves_downloads_imports_and_logs(self):
        paths = {
            'Temp/01-01-2026/Historical Data/ABC.bin': 'cache/01-01-2026/prices/ABC.bin',
            'Temp/01-01-2026/Charts/ABC.NS.png': 'cache/01-01-2026/charts/ABC.NS.png',
            'Temp/nse-listing-dates.json': 'cache/nse_listing_dates.json',
            'Temp/nse-stocks.json': 'cache/nse_stocks.json',
            'Temp/nifty-total-market.csv': 'cache/nifty_total_market.csv',
            'Logs/UptrendTickers_01-01-2026.csv': 'logs/uptrend_tickers_01-01-2026.csv',
            'Logs/ErrorTickers.csv': 'logs/unavailable_tickers.csv',
        }
        for original in paths:
            path = self.root / 'Database' / original
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(original.encode())

        migrate(self.root)
        migrate(self.root)

        runtime = self.root / 'runtime'
        files = {path.relative_to(runtime).as_posix(): path.read_bytes()
                 for path in runtime.rglob('*') if path.is_file()}
        self.assertEqual(files, {new: old.encode() for old, new in paths.items()})
        self.assertFalse((self.root / 'Database').exists())

    def test_conflict_stops_before_any_rename(self):
        original = self.cache / 'nse-stocks.json'
        original.write_bytes(b'original')
        runtime = self.root / 'runtime'
        runtime.mkdir()
        with self.assertRaises(FileExistsError):
            migrate(self.root)
        self.assertEqual(original.read_bytes(), b'original')
        self.assertEqual(list(runtime.iterdir()), [])
