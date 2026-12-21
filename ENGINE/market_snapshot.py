"""Fetch verified market data and save one snapshot JSON per production slot.

Usage:
    python ENGINE/market_snapshot.py 2026-11-25

Writes DAILY_PRODUCTION/<yyyy>/<mm_Month>/<date>/01_RESEARCH_VALIDATION/market_snapshot.json
Every number in a script must trace back to this file (or to a logged source).
"""
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

from retention import cleanup

import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
IST = timezone(timedelta(hours=5, minutes=30))

TICKERS = {
    # India
    "nifty": "^NSEI",
    "banknifty": "^NSEBANK",
    "sensex": "^BSESN",
    "indiavix": "^INDIAVIX",
    "niftyit": "^CNXIT",
    # US
    "dow": "^DJI",
    "sp500": "^GSPC",
    "nasdaq": "^IXIC",
    # Asia
    "nikkei": "^N225",
    "hangseng": "^HSI",
    "kospi": "^KS11",
    # Macro
    "brent": "BZ=F",
    "gold": "GC=F",
    "dxy": "DX-Y.NYB",
    "usdinr": "INR=X",
    "us10y": "^TNX",
}

# Heavyweights used to explain index moves
STOCKS = {
    "HDFC Bank": "HDFCBANK.NS",
    "ICICI Bank": "ICICIBANK.NS",
    "Reliance": "RELIANCE.NS",
    "Infosys": "INFY.NS",
    "TCS": "TCS.NS",
    "Bharti Airtel": "BHARTIARTL.NS",
    "L&T": "LT.NS",
    "SBI": "SBIN.NS",
    "ITC": "ITC.NS",
    "Axis Bank": "AXISBANK.NS",
    "Kotak Bank": "KOTAKBANK.NS",
    "Bajaj Finance": "BAJFINANCE.NS",
}


NSE_HOLIDAYS = {  # trading holidays still ahead in 2026 (verify against the NSE circular each year)
    "2026-11-24",  # Guru Nanak Jayanti
    "2026-12-25",  # Christmas
    "2027-01-26",  # Republic Day (fixed date)
    "2027-03-26",  # Good Friday (tentative: NSE circular for 2027 not out on 21 Dec 2026)
    # Holi 2027 is NOT added: sources disagree (22 or 23 March). Add the rest from the NSE circular.
}


def prev_nse_session(date_str: str) -> str:
    d = datetime.strptime(date_str, "%Y-%m-%d") - timedelta(days=1)
    while d.weekday() >= 5 or d.strftime("%Y-%m-%d") in NSE_HOLIDAYS:
        d -= timedelta(days=1)
    return d.strftime("%Y-%m-%d")


def month_folder(d: datetime) -> str:
    return f"{d.month:02d}_{d.strftime('%B')}"


CACHE_DIR = ROOT / "DATA_CACHE"


def _cache_path(symbol: str) -> Path:
    return CACHE_DIR / (symbol.replace("^", "IDX_").replace("=", "_").replace(".", "_") + ".json")


def daily_bars(symbol: str, n: int = 30):
    """Fresh Yahoo bars merged over a local cache.

    Yahoo sometimes drops the latest session's bar around midnight IST (seen 26 Nov 2026:
    the 25 Nov Nifty bar vanished). The cache keeps every bar we've ever seen; fresh data wins
    for any date it does return.
    """
    hist = yf.Ticker(symbol).history(period="3mo", interval="1d", auto_adjust=False)
    hist = hist.dropna(subset=["Close"])
    fresh = {}
    for idx, row in hist.iterrows():
        d = idx.strftime("%Y-%m-%d")
        fresh[d] = {
            "date": d,
            "open": round(float(row["Open"]), 2),
            "high": round(float(row["High"]), 2),
            "low": round(float(row["Low"]), 2),
            "close": round(float(row["Close"]), 2),
        }
    CACHE_DIR.mkdir(exist_ok=True)
    cp = _cache_path(symbol)
    cached = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {}
    merged = {**cached, **fresh}
    cp.write_text(json.dumps(merged, indent=1), encoding="utf-8")
    return [merged[d] for d in sorted(merged)][-n:]


def seed_cache_from_snapshots():
    """Load bars from every earlier snapshot into the cache (one-off recovery + belt and braces)."""
    CACHE_DIR.mkdir(exist_ok=True)
    for snap_file in sorted((ROOT / "DAILY_PRODUCTION").rglob("market_snapshot.json")):
        try:
            snap = json.loads(snap_file.read_text(encoding="utf-8"))
        except Exception:
            continue
        for m in snap.get("markets", {}).values():
            cp = _cache_path(m["symbol"])
            cached = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {}
            for b in m.get("bars", []):
                cached.setdefault(b["date"], b)
            cp.write_text(json.dumps(cached, indent=1), encoding="utf-8")


def summarize(bars):
    if len(bars) < 2:
        return None
    last, prev = bars[-1], bars[-2]
    chg = last["close"] - prev["close"]
    return {
        "date": last["date"],
        "open": last["open"],
        "high": last["high"],
        "low": last["low"],
        "close": last["close"],
        "prev_close": prev["close"],
        "prev_high": prev["high"],
        "prev_low": prev["low"],
        "change": round(chg, 2),
        "change_pct": round(chg / prev["close"] * 100, 2),
        **summarize_week(bars),
    }


def summarize_week(bars) -> dict:
    """The latest bar's calendar week (Mon-Fri) vs the previous week's last close, for the weekend videos.
    Empty when the bars don't reach back to the previous week."""
    last = datetime.strptime(bars[-1]["date"], "%Y-%m-%d").isocalendar()[:2]
    wk = [b for b in bars if datetime.strptime(b["date"], "%Y-%m-%d").isocalendar()[:2] == last]
    before = bars[:len(bars) - len(wk)]
    if not before:
        return {}
    base = before[-1]["close"]
    wchg = wk[-1]["close"] - base
    return {
        "week_start": wk[0]["date"],
        "week_sessions": len(wk),
        "week_prev_close": base,
        "week_open": wk[0]["open"],
        "week_high": max(b["high"] for b in wk),
        "week_low": min(b["low"] for b in wk),
        "week_change": round(wchg, 2),
        "week_change_pct": round(wchg / base * 100, 2),
    }


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    date_str = args[0] if args else datetime.now(IST).strftime("%Y-%m-%d")
    d = datetime.strptime(date_str, "%Y-%m-%d")
    if "--keep-all" not in sys.argv:
        cleanup(date_str)  # keep only this day + the previous production day
    out_dir = ROOT / "DAILY_PRODUCTION" / str(d.year) / month_folder(d) / date_str / "01_RESEARCH_VALIDATION"
    out_dir.mkdir(parents=True, exist_ok=True)

    seed_cache_from_snapshots()
    snapshot = {
        "production_date": date_str,
        "fetched_at_ist": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST"),
        "source": "Yahoo Finance via yfinance (cross-check with NSE/BSE before publishing)",
        "markets": {},
        "stocks": {},
        "warnings": [],
    }
    for key, sym in TICKERS.items():
        try:
            bars = daily_bars(sym)
            s = summarize(bars)
            if s is None:
                snapshot["warnings"].append(f"{key}: not enough data")
                continue
            s["symbol"] = sym
            s["bars"] = bars
            snapshot["markets"][key] = s
        except Exception as e:  # keep going; a missing market is a warning, not a crash
            snapshot["warnings"].append(f"{key}: {e}")
    for name, sym in STOCKS.items():
        try:
            s = summarize(daily_bars(sym, 12))  # 12 bars so the weekly fields reach the previous week
            if s:
                s["symbol"] = sym
                snapshot["stocks"][name] = s
        except Exception as e:
            snapshot["warnings"].append(f"{name}: {e}")

    # Stale-data guard: after 3:30 PM the Nifty bar should be today's; before that, the previous session's
    nifty = snapshot["markets"].get("nifty")
    if nifty:
        now = datetime.now(IST)
        no_session = datetime.strptime(date_str, "%Y-%m-%d").weekday() >= 5 or date_str in NSE_HOLIDAYS
        if no_session:  # weekend / holiday videos use the last completed session
            expected = prev_nse_session(date_str)
        else:
            expected = date_str if (now.strftime("%Y-%m-%d") > date_str or now.hour * 60 + now.minute >= 15 * 60 + 35) else prev_nse_session(date_str)
        if nifty["date"] != expected:
            snapshot["warnings"].append(f"STALE: Nifty latest bar is {nifty['date']}, expected {expected}")
        snapshot["expected_india_session"] = expected

    path = out_dir / "market_snapshot.json"
    path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    print(f"Saved {path}")
    for k in ("nifty", "banknifty", "sensex", "nasdaq", "sp500", "dow", "brent", "usdinr"):
        m = snapshot["markets"].get(k)
        if m:
            print(f"{k:10s} {m['date']}  close {m['close']:>12,.2f}  chg {m['change']:>9,.2f} ({m['change_pct']:+.2f}%)  H {m['high']:,.2f} L {m['low']:,.2f}")
    for w in snapshot["warnings"]:
        print("WARN", w)


if __name__ == "__main__":
    main()
