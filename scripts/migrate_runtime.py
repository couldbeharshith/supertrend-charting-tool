"""Move a checkout's original Database tree to runtime without merging files."""

from pathlib import Path


def migrate(root: Path) -> None:
    root = root.resolve()
    database = root / 'Database'
    if not database.is_dir():
        return

    cache = database / 'Temp'
    logs = database / 'Logs'
    renames = {
        cache / 'nse-stocks.json': 'nse_stocks.json',
        cache / 'nse-listing-dates.json': 'nse_listing_dates.json',
        cache / 'nifty-total-market.csv': 'nifty_total_market.csv',
        logs / 'ErrorTickers.csv': 'unavailable_tickers.csv',
    }
    for path in logs.glob('UptrendTickers_*.csv'):
        renames[path] = path.name.replace('UptrendTickers_', 'uptrend_tickers_', 1)
    for day in cache.glob('??-??-????'):
        renames.update({
            day / 'Historical Data': 'prices',
            day / 'Charts': 'charts',
            day / 'Chart Images': 'chart_images',
            day / 'All Data': 'all_data',
        })
    # Rename children before their parents so an interrupted move can be resumed.
    renames.update({database / 'Init Data': 'init_data', cache: 'cache', logs: 'logs', database: 'runtime'})
    moves = [(path, path.with_name(name)) for path, name in renames.items() if path.exists()]
    for source, target in moves:
        if not source.resolve().is_relative_to(root) or not target.resolve().is_relative_to(root):
            raise ValueError(f'Path outside checkout: {source} or {target}')
        if target.exists() and not source.samefile(target):
            raise FileExistsError(f'Cannot overwrite {target}')
    for source, target in moves:
        source.rename(target)


if __name__ == '__main__':
    migrate(Path(__file__).resolve().parents[1])
