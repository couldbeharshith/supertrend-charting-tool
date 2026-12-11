from datetime import timedelta, timezone
from pathlib import Path


PACKAGE_DIR = Path(__file__).resolve().parent
DATA_DIR = PACKAGE_DIR / 'data'
RUNTIME_DIR = PACKAGE_DIR.parent / 'Database'
HISTORY_DIR = RUNTIME_DIR / 'Temp'
LOG_DIR = RUNTIME_DIR / 'Logs'
MARKET_TIMEZONE = timezone(timedelta(hours=5, minutes=30))

PERIOD = '1y'
INTERVAL = '1d'
INDICATOR_LENGTHS = ((10, 1), (11, 2), (12, 3))

CHART_BG = '#0d1013'
RAIL_BG = '#15191d'
RULE_COLOR = '#2a3037'
INK_COLOR = '#e9edf1'
ACCENT_COLOR = '#e8c387'
PRICE_COLOR = '#d7ecff'
UP_COLOR = '#5fc493'
DOWN_COLOR = '#e77f89'
TEXT_COLOR = '#a8b2be'

DPI = 150
FIGSIZE_INCHES = (12, 7)

