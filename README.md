# <img src="supertrend/assets/supertrend.svg" alt="" width="34" height="34"> SuperTrend Charting Tool

A desktop app for charting NSE stocks and screening for agreement across three SuperTrend indicators.

![5PAISA.NS in SuperTrend, with a pale-blue price EMA and red and green SuperTrend shading](docs/screenshots/chart.png)

## Find stocks and check the trend

| Search the NSE watchlist | Screen for uptrends |
| --- | --- |
| <img src="docs/screenshots/watchlist.png" alt="The NSE watchlist filtered to symbols containing TATA" width="251"> | <img src="docs/screenshots/uptrend.png" alt="The Uptrend tab populated with matching NSE tickers" width="251"> |
| Search by symbol or company name. You can also paste a Yahoo ticker such as `TCS.NS`. Press Enter to open the first match. | A ticker qualifies when the latest plotted segments of all three SuperTrend lines are green. Matches appear as the scan runs. |

Each chart shows one year of daily history, a 5-day price EMA, and the SuperTrend settings 10 × 1, 11 × 2, and 12 × 3. The chart header shows each indicator’s latest direction.

Turn on **Nifty 750** to filter every watchlist tab to Nifty Total Market constituents available in the stock directory. The app fetches the official NSE constituent CSV and keeps a local copy for offline use. Select **☆** next to the chart title or use the ticker’s context menu to save it to the **★** tab. Stars are saved on the device. When the sidebar is narrow, use the tab arrows to scroll. [Nifty Total Market](https://www.niftyindices.com/indices/equity/broad-based-indices/nifty-total-market)

## Newly listed stocks

The app opens the last saved watchlist or its bundled directory immediately. It checks the public Upstox NSE instrument file in the background at startup and every 15 minutes while open, using 06:30 IST as the start of a new edition. New listings become searchable as soon as the directory updates. The app keeps previous names and symbols when it observes changes to a stock with the same ISIN. [Upstox instrument files](https://upstox.com/developer/api-documentation/instruments/)

Open **Recent** and choose **Import listing dates** to load the last 90 days of listings from an NSE securities CSV with ISIN and Date of Listing columns. The app saves the dates locally and matches them to stocks by ISIN. Import an updated CSV to refresh the dates shown in this tab. [NSE securities downloads](https://www.nseindia.in/static/market-data/securities-available-for-trading)

Yahoo Finance supplies the daily prices separately. A newly listed stock can appear in search while it waits for two daily bars to draw a chart. The full Uptrend check needs 12 daily bars.

## Run locally

Use Python 3.13 and [uv](https://docs.astral.sh/uv/) on a machine with a graphical desktop. From the root of your clone, run the following commands.

```sh
uv sync --locked
uv run --locked python -m supertrend
```

If you prefer pip, activate a Python 3.13 virtual environment, run `python -m pip install -r requirements.txt`, then run `python -m supertrend`.

The bundled watchlist is searchable on first launch. An internet connection is needed to download prices and refresh the directory. The app creates `runtime/` as it saves data. No API key or manual folder setup is required.

**Upgrading an existing checkout** — If you still have a `Database/` folder, close the app and run `uv run --locked python scripts/migrate_runtime.py` once before launching. This moves your cached prices, charts, watchlists, listing dates, and logs to `runtime/`. The script stops if both folders exist.

Search, charts with cached prices, and Uptrend are available while the app syncs daily prices in the background. Selecting a stock gives it priority in the download queue. Uptrend scans saved prices and refreshes periodically while its tab is open and new prices arrive. The app marks charts and scan results that use older prices.

Downloads run one at a time with at least one second between tickers. If Yahoo Finance rate-limits a request, the queue pauses and retries with progressively longer waits. Downloads are saved as they arrive, so reopening the app resumes the same day's sync. A full sync can take longer on a fresh cache.

Run the test suite with `uv run --locked python -m unittest discover -v`. To run the local HTTP interface, use `uv run --locked uvicorn supertrend.api:app`.

## Project layout

| Location | Contents |
| --- | --- |
| `supertrend/ui/` | Qt application startup, main window, chart widget, background workers, and styling |
| `supertrend/market/` | NSE stock directory, listing dates, and Yahoo Finance price history |
| `supertrend/indicators.py`, `charts.py`, `scanner.py` | SuperTrend calculations, chart rendering, and Uptrend screening |
| `supertrend/data/`, `supertrend/assets/` | Bundled watchlist, company metadata, and desktop icon |
| `scripts/` | Direct desktop launcher (`launch_desktop.py`) and one-time data migration (`migrate_runtime.py`) |
| `tests/`, `docs/screenshots/` | Regression tests and README screenshots |
| `runtime/cache/` | Stock directory, Nifty constituents, imported listing dates, and dated folders containing `prices/` and `charts/` |
| `runtime/logs/` | Scan results in `uptrend_tickers_<date>.csv` and `unavailable_tickers.csv` |
