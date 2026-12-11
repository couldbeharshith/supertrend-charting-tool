from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from threading import Lock

import matplotlib.dates as mdates
import matplotlib.patheffects as path_effects
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from PIL import Image

from .cache import write_cache
from .indicators import trend_lines
from .market import history
from .market.stocks import load_directory
from .settings import (
    CHART_BG, DOWN_COLOR, DPI, FIGSIZE_INCHES, INTERVAL, MARKET_TIMEZONE, PERIOD,
    PRICE_COLOR, RULE_COLOR, TEXT_COLOR, UP_COLOR,
)


render_lock = Lock()
NO_LOCAL_HISTORY = 'No usable daily prices are available in the local history.'


class ChartUnavailable(Exception):
    pass


@dataclass(frozen=True)
class ChartResult:
    path: Path
    last_session: date
    historical: bool
    directions: tuple[bool | None, ...]


def _render_chart(prices, lines, path):
    fig = Figure(figsize=FIGSIZE_INCHES, facecolor=CHART_BG, layout='constrained')
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(facecolor=CHART_BG)
    fig.get_layout_engine().set(w_pad=0.27, h_pad=0.25)
    ema = prices['Close'].ewm(span=5, adjust=False).mean()
    price_line, = ax.plot(prices.index, ema, color=PRICE_COLOR, linewidth=2.2,
                         label='Price (5-day EMA)', zorder=4,
                         path_effects=[path_effects.withStroke(linewidth=3.8, foreground=CHART_BG)])
    dates = mdates.date2num(prices.index.to_pydatetime())
    legend = [price_line]
    fill_alpha = 0.13

    for line, width in zip(lines, (1.15, 0.9, 0.7)):
        if line is None:
            continue
        points = np.column_stack((dates, line.values))
        segments = np.stack((points[:-1], points[1:]), axis=1)
        ax.add_collection(LineCollection(segments, colors=np.where(line.rising[1:], UP_COLOR, DOWN_COLOR),
                                         linewidths=width, zorder=2))
        ax.fill_between(dates, line.values, ema, where=line.rising, color=UP_COLOR,
                        alpha=fill_alpha, interpolate=True, linewidth=0, zorder=1)
        ax.fill_between(dates, line.values, ema, where=~line.rising, color=DOWN_COLOR,
                        alpha=fill_alpha, interpolate=True, linewidth=0, zorder=1)

    if ax.collections:
        legend.extend([
            Line2D([], [], color=UP_COLOR, label='SuperTrend up'),
            Line2D([], [], color=DOWN_COLOR, label='SuperTrend down'),
        ])
    locator = mdates.AutoDateLocator(minticks=4, maxticks=8)
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    ax.yaxis.tick_right()
    ax.yaxis.set_label_position('right')
    ax.set_ylabel('Price (INR)', color=TEXT_COLOR, labelpad=9, fontsize=8.5)
    ax.tick_params(colors=TEXT_COLOR, length=0, pad=6, labelsize=9)
    for axis in (ax.xaxis, ax.yaxis):
        axis.offsetText.set_fontsize(9)
    ax.set_axisbelow(True)
    ax.grid(axis='y', color=RULE_COLOR, linewidth=0.65)
    ax.margins(x=0.012, y=0.09)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.legend(handles=legend, loc='lower left', bbox_to_anchor=(0, 1.015), ncol=len(legend),
              frameon=False, labelcolor=TEXT_COLOR, borderaxespad=0, fontsize=8.5,
              handlelength=1.6, handletextpad=0.55, columnspacing=1.4)
    write_cache(path, 'wb', lambda file: fig.savefig(file, format='png', dpi=DPI))


def _valid_image(path):
    try:
        with Image.open(path) as image:
            image.load()
        return True
    except (OSError, ValueError):
        return False


def get_chart(ticker: str, *, stocks=None, today=None) -> ChartResult:
    stocks = load_directory().stocks if stocks is None else stocks
    if ticker not in stocks:
        raise ChartUnavailable('This ticker is missing from the NSE watchlist.')

    today = today or datetime.now(MARKET_TIMEZONE).date()
    current_date = cache_date = today.strftime('%d-%m-%Y')
    prices = history.cached_prices(ticker, cache_date)
    if len(prices) < 2:
        bars = len(prices)
        prices, cache_date = history.older_prices(ticker, today)
        if prices.empty:
            if bars == 1:
                raise ChartUnavailable('Yahoo Finance has one daily bar. The chart needs at least two.')
            raise ChartUnavailable(NO_LOCAL_HISTORY)

    lines = trend_lines(prices)
    directions = tuple(line.last_direction if line else None for line in lines)
    path = history.HISTORY_DIR / cache_date / 'Charts' / f'{ticker}_{PERIOD}_{INTERVAL}_v4.png'
    with render_lock:
        if not _valid_image(path):
            _render_chart(prices, lines, path)
    return ChartResult(path, prices.index[-1].date(), cache_date != current_date, directions)
