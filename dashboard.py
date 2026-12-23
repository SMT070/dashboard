"""Market dashboard. View only: no orders, no keys."""
import json
import os
import re
import urllib.request
import webbrowser
from calendar import timegm
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

import ccxt
import feedparser
import yfinance as yf
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, Footer, Input, Static
from textual_plotext import PlotextPlot

# Edit these lists to make it yours: "Name": "Yahoo symbol"
PANELS = {
    "World indices": {"S&P 500": "^GSPC", "Nasdaq": "^IXIC", "Dow": "^DJI",
                      "FTSE 100": "^FTSE", "DAX": "^GDAXI", "CAC 40": "^FCHI",
                      "Nikkei": "^N225", "Hang Seng": "^HSI", "Shanghai": "000001.SS",
                      "Sensex": "^BSESN", "TA-35": "TA35.TA"},
    "My stocks": {s: s for s in "NVDA TSLA PLTR AMD AAPL MSFT META GOOGL AMZN AVGO MSTR COIN".split()},
    "Macro": {"US 10Y %": "^TNX", "Gold": "GC=F", "Oil": "CL=F",
                         "Dollar index": "DX-Y.NYB", "EUR/USD": "EURUSD=X",
                         "USD/JPY": "JPY=X", "USD/ILS": "ILS=X"},
    "Crypto (Binance)": {"Bitcoin": "BTC/USDT", "Ethereum": "ETH/USDT"},
}
# Add or remove news sources here: "Name": "RSS address"
NEWS_FEEDS = {
    "BBC": "https://feeds.bbci.co.uk/news/business/rss.xml",
    "BBC World": "https://feeds.bbci.co.uk/news/world/rss.xml",
    "CNBC": "https://www.cnbc.com/id/100003114/device/rss/rss.html",
    "CNBC Markets": "https://www.cnbc.com/id/15839069/device/rss/rss.html",
    "MarketWatch": "https://feeds.content.dowjones.io/public/rss/mw_topstories",
    "WSJ Markets": "https://feeds.a.dj.com/rss/RSSMarketsMain.xml",
    "Yahoo": "https://finance.yahoo.com/news/rssindex",
    "Nasdaq": "https://www.nasdaq.com/feed/rssoutbound?category=Markets",
    "Investing": "https://www.investing.com/rss/news_25.rss",
    "Seeking Alpha": "https://seekingalpha.com/market_currents.xml",
    "NYT": "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml",
    "Guardian": "https://www.theguardian.com/uk/business/rss",
    "CoinDesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "Cointelegraph": "https://cointelegraph.com/rss",
    "Fed": "https://www.federalreserve.gov/feeds/press_all.xml",
    "SEC": "https://www.sec.gov/news/pressreleases.rss",
    "Globes": "https://en.globes.co.il/webservice/rss/rssfeeder.asmx/FeederNode?iID=942",
    "Times of Israel": "https://www.timesofisrael.com/feed/",
}
# Plus a Google News search for each of your stocks (many publishers)
for ticker in PANELS["My stocks"]:
    NEWS_FEEDS[f"Google {ticker}"] = (
        f"https://news.google.com/rss/search?q={ticker}+stock+when:1d&hl=en-US&gl=US&ceid=US:en")
AMBER, GREEN, RED = "#e2b07a", "#8fd68c", "#dd5a55"


FINNHUB_KEY = os.environ.get("FINNHUB_API_KEY")
exchange = ccxt.binance()
TAGS = {"Nvidia": "NVDA", "Tesla": "TSLA", "Palantir": "PLTR", "AMD": "AMD", "Apple": "AAPL",
        "Microsoft": "MSFT", "Meta": "META", "Google": "GOOGL", "Alphabet": "GOOGL",
        "Amazon": "AMZN", "Broadcom": "AVGO", "MicroStrategy": "MSTR", "Coinbase": "COIN"}


def live_quote(symbol):
    """Real-time US quote from Finnhub: price, % change, time of last trade."""
    request = urllib.request.Request(f"https://finnhub.io/api/v1/quote?symbol={symbol}",
                                     headers={"X-Finnhub-Token": FINNHUB_KEY})
    with urllib.request.urlopen(request, timeout=10) as response:
        q = json.load(response)
    if not q.get("t"):
        raise ValueError("no quote")
    return q["c"], q["dp"], f"Finnhub {datetime.fromtimestamp(q['t']):%d/%m %H:%M}"


def daily_quote(symbol):
    close = history(symbol, 10)["close"].dropna()
    last, prev = close.iloc[-1], close.iloc[-2]
    return last, (last / prev - 1) * 100, f"Yahoo {close.index[-1]:%d/%m}, may lag"


def row(name, quote):
    try:
        last, change, source = quote()
        color = GREEN if change >= 0 else RED
        return name, f"{last:,.2f}", f"[{color}]{change:+.2f}%[/]", source
    except Exception:
        return name, "no data", "-", "-"


def history(symbol, days):
    start = date.today() - timedelta(days=days)
    df = yf.Ticker(symbol).history(start=start)
    return df.rename(columns=str.lower)


def read_feed(item):
    name, url = item
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (personal news reader)"})
        with urllib.request.urlopen(request, timeout=10) as response:
            entries = feedparser.parse(response.read()).entries[:15]
    except Exception:
        return name, []
    found = []
    for e in entries:
        when = e.get("published_parsed") or e.get("updated_parsed")
        if when and e.get("title") and e.get("link"):
            found.append((timegm(when), name, e.title, e.link))
    return name, found


class Dashboard(App):
    CSS = f"""
    Screen {{ background: black; color: {AMBER}; }}
    #title {{ height: 1; background: #ff9e1b; color: black; text-style: bold; padding: 0 1; }}
    Input {{ height: 1; border: none; padding: 0 1; background: #1c1c1c; color: #ffffff; }}
    #top {{ height: 15; }}
    #bottom {{ height: 1fr; }}
    DataTable, PlotextPlot {{ background: black; color: #ffffff; width: 1fr;
        border: solid #5a3a00; border-title-color: #ff9e1b; border-title-style: bold;
        border-subtitle-color: #8a8a8a; scrollbar-size: 1 1; }}
    DataTable > .datatable--header {{ background: #2a1a00; color: #ff9e1b; text-style: bold; }}
    DataTable > .datatable--cursor {{ background: #ff9e1b; color: black; }}
    DataTable > .datatable--even-row {{ background: #0d0d0d; }}
    #news {{ width: 3fr; }}
    Footer {{ background: #1c1c1c; color: {AMBER}; }}
    """
    BINDINGS = [("f1", "focus_command", "Command"), ("f2", "focus_news", "News"),
                ("f3", "big_news", "Full news"), ("f5", "reload", "Refresh"), ("ctrl+q", "quit", "Quit")]

    def action_focus_command(self):
        self.query_one(Input).focus()

    def action_focus_news(self):
        self.query_one("#news").focus()

    def action_big_news(self):
        for part in (self.query_one("#top"), self.query_one("#chart")):
            part.display = not part.display
        self.action_focus_news()

    def action_reload(self):
        self.refresh_quotes()
        self.refresh_crypto()
        self.refresh_news()

    def compose(self) -> ComposeResult:
        yield Static("MARKET DESK", id="title")
        yield Input(placeholder="> ticker, then Enter")
        with Vertical():
            with Horizontal(id="top"):
                for i in range(len(PANELS)):
                    yield DataTable(id=f"p{i}", cursor_type="none", zebra_stripes=True)
            with Horizontal(id="bottom"):
                yield PlotextPlot(id="chart")
                yield DataTable(id="news", cursor_type="row", zebra_stripes=True)
        yield Footer()

    def on_mount(self):
        for i, title in enumerate(PANELS):
            table = self.query_one(f"#p{i}", DataTable)
            table.border_title = title
            table.add_columns("Name", "Last", "Chg")
        news = self.query_one("#news", DataTable)
        news.border_title = "News: loading (click a headline twice to open it)"
        news.add_columns("Time", "Source", "Headline")
        self.refresh_quotes()
        self.refresh_news()
        self.draw_chart("NVDA")
        self.refresh_crypto()
        self.set_interval(30, self.refresh_quotes)
        self.set_interval(5, self.refresh_crypto)
        self.set_interval(120, self.refresh_news)

    @work(thread=True, exclusive=True, group="quotes")
    def refresh_quotes(self):
        for i, (title, items) in enumerate(PANELS.items()):
            if title.startswith("Crypto"):
                continue
            live = title == "My stocks" and FINNHUB_KEY
            rows = [row(n, lambda: (live_quote if live else daily_quote)(sym))
                    for n, sym in items.items()]
            self.call_from_thread(self.fill, i, rows)

    @work(thread=True, exclusive=True, group="crypto")
    def refresh_crypto(self):
        i = list(PANELS).index("Crypto (Binance)")
        def quote(symbol):
            t = exchange.fetch_ticker(symbol)
            return t["last"], t["percentage"], f"live {datetime.now():%H:%M:%S}, 24h"
        rows = [row(n, lambda: quote(sym)) for n, sym in PANELS["Crypto (Binance)"].items()]
        self.call_from_thread(self.fill, i, rows)

    def fill(self, i, rows):
        table = self.query_one(f"#p{i}", DataTable)
        table.clear()
        table.add_rows([r[:3] for r in rows])
        source = next((r[3].split()[0] for r in rows if r[3] != "-"), "no data")
        table.border_subtitle = f"{source.strip(',')} {datetime.now():%H:%M:%S}"

    @work(thread=True, exclusive=True, group="news")
    def refresh_news(self):
        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(read_feed, NEWS_FEEDS.items()))
        failed = [name for name, found in results if not found]
        seen, items = set(), []
        for item in sorted((i for _, found in results for i in found), reverse=True):
            key = re.sub(r"\W", "", item[2].lower())[:60]
            if key not in seen:
                seen.add(key)
                items.append(item)
        self.call_from_thread(self.fill_news, items[:200], failed)

    def fill_news(self, items, failed):
        table = self.query_one("#news", DataTable)
        row_before = table.cursor_row
        table.clear()
        self.links = []
        for when, source, title, link in items:
            tags = sorted({t for word, t in TAGS.items() if re.search(rf"\b({word}|{t})\b", title)})
            prefix = f"({', '.join(tags)}) " if tags else ""
            table.add_row(f"{datetime.fromtimestamp(when):%d/%m %H:%M}", source, Text(prefix + title))
            self.links.append(link)
        table.move_cursor(row=row_before)
        table.border_title = f"News: {len(items)} headlines, newest first (Enter opens)"
        table.border_subtitle = f"no items from: {', '.join(failed)}" if failed else "all sources ok"

    def on_data_table_row_selected(self, event):
        if event.data_table.id == "news":
            webbrowser.open(self.links[event.cursor_row])

    @work(thread=True, exclusive=True, group="chart")
    def draw_chart(self, symbol):
        try:
            close = history(symbol, 1030)["close"].dropna()
        except Exception:
            self.call_from_thread(self.notify, f"No data for {symbol}", severity="error")
            return
        self.call_from_thread(self.plot, symbol, close)

    def plot(self, symbol, close):
        widget = self.query_one("#chart", PlotextPlot)
        plt = widget.plt
        plt.clear_figure()
        plt.theme("dark")
        shown = min(len(close), 500)  # about 2 years
        for label, series, color in [("close", close, "orange"),
                                     ("50 day", close.rolling(50).mean(), "green"),
                                     ("200 day", close.rolling(200).mean(), "red")]:
            part = series.iloc[-shown:].reset_index(drop=True).dropna()
            if len(part):
                plt.plot(list(part.index), list(part.values), label=label, color=color, marker="braille")
        plt.title(f"{symbol}, last {shown} trading days")
        widget.refresh()

    def on_input_submitted(self, event):
        words = event.value.upper().split()
        if words:
            self.draw_chart(words[0])
            event.input.value = ""


if __name__ == "__main__":
    Dashboard().run()
