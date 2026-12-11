from csv import DictReader
from datetime import date, datetime, timedelta
import json

from ..cache import write_cache
from ..settings import DATABASE
from .stocks import ISIN, MARKET_TIMEZONE


LISTING_CACHE = DATABASE / 'Temp' / 'nse-listing-dates.json'
RECENT_DAYS = 90


def load_listing_dates():
    try:
        payload = json.loads(LISTING_CACHE.read_text(encoding='utf-8'))
        return {isin: date.fromisoformat(day) for isin, day in payload.items() if ISIN.fullmatch(isin)}
    except (AttributeError, OSError, TypeError, ValueError):
        return {}


def _parse_listing_date(value):
    for pattern in ('%d-%b-%Y', '%d-%b-%y', '%Y-%m-%d', '%d-%m-%Y'):
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            continue
    return None


def import_listing_dates(paths):
    imported = {}
    for path in paths:
        with open(path, encoding='utf-8-sig', newline='') as file:
            reader = DictReader(file)
            headers = {heading.strip().upper(): heading for heading in reader.fieldnames or ()}
            isin_column = headers.get('ISIN NUMBER') or headers.get('ISIN')
            date_column = headers.get('DATE OF LISTING') or headers.get('LISTING DATE')
            if not (isin_column and date_column):
                raise ValueError('Choose an NSE CSV containing ISIN and Date of Listing columns.')
            for row in reader:
                isin = (row.get(isin_column) or '').strip().upper()
                if ISIN.fullmatch(isin):
                    day = _parse_listing_date((row.get(date_column) or '').strip())
                    if day:
                        imported[isin] = day
    if not imported:
        raise ValueError('The selected files contain no readable NSE stock listing dates.')
    dates = load_listing_dates() | imported
    write_cache(LISTING_CACHE, 'w', lambda file: json.dump(
        {isin: day.isoformat() for isin, day in dates.items()}, file))
    return dates


def recent_stocks(stocks, dates):
    today = datetime.now(MARKET_TIMEZONE).date()
    cutoff = today - timedelta(days=RECENT_DAYS)
    listings = [stock for stock in stocks if cutoff < dates.get(stock.isin, date.min) <= today]
    return sorted(listings, key=lambda stock: dates[stock.isin], reverse=True)
