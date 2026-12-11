# <img src="supertrend/assets/supertrend.svg" alt="" width="34" height="34"> SuperTrend Charting Tool

A desktop app for charting NSE stocks and screening for agreement across three SuperTrend indicators.

![5PAISA.NS in SuperTrend, with a pale-blue price EMA and red and green SuperTrend shading](docs/screenshots/chart.png)

## Find stocks and check the trend

| Search the NSE watchlist | Screen for uptrends |
| --- | --- |
| <img src="docs/screenshots/watchlist.png" alt="The NSE watchlist filtered to symbols containing TATA" width="251"> | <img src="docs/screenshots/uptrend.png" alt="The Uptrend tab populated with matching NSE tickers" width="251"> |
| Search by symbol or company name. You can also paste a Yahoo ticker such as `TCS.NS`. Press Enter to open the first match. | A ticker qualifies when the latest plotted segments of all three SuperTrend lines are green. Matches appear as the scan runs. |

Each chart shows one year of daily history, a 5-day price EMA, and the SuperTrend settings 10 × 1, 11 × 2, and 12 × 3. The chart header shows each indicator’s latest direction.

## Newly listed stocks

The app checks the public Upstox NSE instrument file at startup and every 15 minutes while open. It downloads the directory at most once per successful daily refresh, using 06:30 IST as the start of a new edition. If Upstox is unavailable, the app prepares prices for the last successful directory or the bundled watchlist on first launch. A new listing becomes searchable once Upstox includes it and the app finishes preparing history. The app keeps previous names and symbols when it observes changes to a stock with the same ISIN. [Upstox instrument files](https://upstox.com/developer/api-documentation/instruments/)

Open **Recent** and choose **Import listing dates** to load the last 90 days of listings from an NSE securities CSV with ISIN and Date of Listing columns. The app saves the dates locally and matches them to stocks by ISIN. Import an updated CSV to refresh the dates shown in this tab. [NSE securities downloads](https://www.nseindia.in/static/market-data/securities-available-for-trading)

Yahoo Finance supplies the daily prices separately. A newly listed stock can appear in search while it waits for two daily bars to draw a chart. The full Uptrend check needs 12 daily bars.

## Run locally

With Python 3.13 and `uv` installed, run these commands from the repository root.

```sh
uv sync --locked
uv run --locked python -m supertrend
```

At startup, the app refreshes the NSE directory when due and prepares daily price history for the entire watchlist before enabling charts or starting Uptrend. The first run can take a while. Downloads run one at a time with at least one second between tickers. If Yahoo Finance rate-limits a request, the queue pauses and retries that ticker with progressively longer waits. Successful downloads are saved as they arrive, so reopening the app or retrying after a failure resumes from the saved histories for that day.

Charts and Uptrend read local prices. If Yahoo has no history for a stock, it is marked unavailable for the day. A chart can still display older saved prices when those exist.

Run the test suite with `uv run --locked python -m unittest discover -v`. To run the local HTTP interface, use `uv run --locked uvicorn supertrend.api:app`.

## Project layout

| Location | Contents |
| --- | --- |
| `supertrend/ui/` | Qt application startup, main window, chart widget, background workers, and styling |
| `supertrend/market/` | NSE stock directory, listing dates, and Yahoo Finance price history |
| `supertrend/indicators.py`, `charts.py`, `scanner.py` | SuperTrend calculations, chart rendering, and Uptrend screening |
| `supertrend/data/`, `supertrend/assets/` | Bundled watchlist, company metadata, and desktop icon |
| `tests/`, `docs/screenshots/` | Regression tests and README screenshots |
| `Database/Temp/`, `Database/Logs/` | Local price history, charts, directory snapshots, imported listing dates, and scan logs |
