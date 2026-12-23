# Market Dashboard

A terminal dashboard for watching markets: world indices, stocks, macro, crypto, a price chart and news. View only, no trading.

## Run it
You need Python 3.11 or newer.

**Windows:** double-click `run.bat`.

**Mac / Linux:**

    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
    python dashboard.py

## Use it
- Type a ticker and press Enter to change the chart.
- Select a headline and press Enter to open it.
- Ctrl+Q quits.
- Edit `PANELS` and `NEWS_FEEDS` in `dashboard.py` to change stocks and sources.

## Data
Crypto comes from Binance, other prices from Yahoo (may be delayed), news from public RSS feeds. Some feeds may return nothing.

For real-time US stock quotes, set the environment variable `FINNHUB_API_KEY` to a free key from finnhub.io. Never put the key in the code.

Not financial advice.
