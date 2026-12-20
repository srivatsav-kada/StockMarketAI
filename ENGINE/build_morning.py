"""Build the 8 AM morning-cues script from that morning's market snapshot.

Run at ~7:15 AM IST, after the US close (2:30 AM IST in winter) and the Asian open:
    python ENGINE/market_snapshot.py 2026-11-26
    python ENGINE/build_morning.py 2026-11-26
    python ENGINE/produce.py 2026-11-26 morning

The narration is assembled from the data, so every number and every up/down word comes from the snapshot.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

US_HOLIDAYS = {  # NYSE full-day closures
    "2026-11-26": "Thanksgiving",
    "2026-12-25": "Christmas",
    "2027-01-01": "New Year's Day",
}


def day_dir(date_str):
    d = datetime.strptime(date_str, "%Y-%m-%d")
    return ROOT / "DAILY_PRODUCTION" / str(d.year) / f"{d.month:02d}_{d.strftime('%B')}" / date_str


def verb(pct, live=False):
    if abs(pct) < 0.05:
        return "is flat" if live else "was flat"
    if live:
        return "up" if pct > 0 else "down"
    return "rose" if pct > 0 else "fell"


def moved(pct, live=False):
    v = verb(pct, live)
    if "flat" in v:
        return v
    return f"{'is ' if live else ''}{v} {abs(pct):.1f} percent"


VERSION = next((a.split("=", 1)[1].lower() for a in sys.argv if a.startswith("--version=")), "")
V2_VOICE = {"engine": "edge", "voice": "en-IN-PrabhatNeural", "rate": "+14%", "trail": 0.12}  # owner's choice (CLAUDE.md)


def crude_suspect(brent):
    """Yahoo's BZ=F jumps to the next futures contract around month-end, and the % change is then
    measured against the expired contract (1 Dec 2026: "-7.33%" when oil actually rose).
    Returns a reason string if today's Brent bar looks like a rollover or a broken bar, else None."""
    bars = brent.get("bars") or []
    if len(bars) < 2:
        return None
    last, prev_close = bars[-1], bars[-2]["close"]
    gap = (last["open"] / prev_close - 1) * 100
    if abs(gap) > 3:
        return f"bar opens {gap:+.1f}% from the prior close ({prev_close:.2f} -> {last['open']:.2f}), likely a futures rollover"
    if not (last["low"] - 0.01 <= last["close"] <= last["high"] + 0.01):
        return f"close {last['close']:.2f} is outside the bar's range {last['low']:.2f}-{last['high']:.2f}"
    if abs(brent["change_pct"]) > 5:
        return f"move of {brent['change_pct']:+.2f}% is unusually large"
    return None


def build_v2_scenes(m, mood, headline, us_day, us_date, asia_live, date_str, crude_bad=False):
    """V2: ~70-90 words, one comparison chart instead of tile grids, no number-reading marathons.
    crude_bad: Brent data failed crude_suspect(); crude is left out of narration and screen."""
    dow, ndq, spx, brent, usdinr = m["dow"], m["nasdaq"], m["sp500"], m["brent"], m["usdinr"]
    hook = {"positive": "Wall Street closed higher overnight.", "negative": "Wall Street closed in the red overnight.",
            "mixed": "Mixed signals from Wall Street overnight."}[mood]
    scenes = [{
        "type": "hook",
        "narration": f"{hook} Here's what it means for India today.",
        "data": {"headline": headline, "label": "NASDAQ COMPOSITE", "from": "@nasdaq.prev_close", "value": "@nasdaq.close",
                 "change": "@nasdaq.change", "changePct": "@nasdaq.change_pct", "badge": f"US close · {us_day} {us_date.day} {us_date.strftime('%b')}"},
    }]
    # comparison bars: US + any Asian market trading this morning
    items = [{"name": "Dow Jones", "pct": "@dow.change_pct", "cue": "Dow"},
             {"name": "S&P 500", "pct": "@sp500.change_pct"},
             {"name": "Nasdaq", "pct": "@nasdaq.change_pct", "cue": "Nasdaq"}]
    tiles = {"nikkei": "Nikkei 225", "kospi": "KOSPI", "hangseng": "Hang Seng"}
    items += [{"name": tiles[k], "pct": f"@{k}.change_pct", "cue": "Asia"} for k in asia_live]
    d_dir = "rose" if dow["change_pct"] > 0 else "fell"
    n_dir = "rose" if ndq["change_pct"] > 0 else "fell"
    joiner = "and" if (dow["change_pct"] > 0) == (ndq["change_pct"] > 0) else "while"
    narr = f"The Dow {d_dir} {abs(dow['change_pct']):.1f} percent, {joiner} the tech-heavy Nasdaq {n_dir} {abs(ndq['change_pct']):.1f}."
    if asia_live:
        k = asia_live[0]
        narr += f" Asia is {'higher' if m[k]['change_pct'] > 0 else 'lower'} this morning."
    scenes.append({"type": "movers", "narration": narr, "data": {"title": "Global **scoreboard**", "sub": "Overnight · % change", "items": items}})

    rupee = "firmer" if usdinr["change_pct"] < -0.05 else "weaker" if usdinr["change_pct"] > 0.05 else "steady"
    if crude_bad:
        scenes.append({"type": "globalGrid",
                       "narration": f"The rupee is {rupee} at {usdinr['close']:.2f} to the dollar.",
                       "data": {"title": "Rupee **& dollar**", "groups": [
                           {"label": "CURRENCY", "items": [
                               {"name": "USD/INR", "value": "@usdinr.close", "pct": "@usdinr.change_pct", "cue": "rupee"},
                               {"name": "Dollar index", "value": "@dxy.close", "pct": "@dxy.change_pct", "cue": "dollar"}]}]}})
    else:
        crude_dir = "down" if brent["change_pct"] < 0 else "up"
        scenes.append({"type": "globalGrid",
                       "narration": f"Crude is {crude_dir} {abs(brent['change_pct']):.1f} percent near {brent['close']:.0f} dollars, and the rupee is {rupee} at {usdinr['close']:.2f}.",
                       "data": {"title": "Crude **& rupee**", "groups": [
                           {"label": "COMMODITIES", "items": [
                               {"name": "Brent crude $", "value": "@brent.close", "pct": "@brent.change_pct", "cue": "Crude"},
                               {"name": "Gold $", "value": "@gold.close", "pct": "@gold.change_pct", "decimals": 0, "cue": "dollars"}]},
                           {"label": "CURRENCY", "items": [
                               {"name": "USD/INR", "value": "@usdinr.close", "pct": "@usdinr.change_pct", "cue": "rupee"},
                               {"name": "Dollar index", "value": "@dxy.close", "pct": "@dxy.change_pct", "cue": "at"}]}]}})

    take, items2 = [], []
    if crude_bad:
        pass
    elif brent["change_pct"] <= -0.3:
        take.append("For us, cheaper crude helps.")
        items2.append({"cue": "crude", "text": "Cheaper crude helps India", "detail": "India imports most of its oil"})
    elif brent["change_pct"] >= 0.3:
        take.append("For us, costlier crude is a headwind.")
        items2.append({"cue": "crude", "text": "Costlier crude: headwind", "detail": "India imports most of its oil"})
    hol = US_HOLIDAYS.get(date_str)
    if hol:
        take.append(f"But with US markets shut for {hol}, there's no fresh lead for tomorrow.")
        items2.append({"cue": hol, "text": f"US shut today: {hol}", "detail": "No fresh Wall Street lead for tomorrow"})
    take.append("Watch whether Nifty holds yesterday's range.")
    items2.append({"cue": "range", "text": "Watch yesterday's range", "detail": f"Nifty {m['nifty']['low']:,.0f} – {m['nifty']['high']:,.0f}"})
    scenes.append({"type": "reasons", "narration": " ".join(take), "data": {"title": "What it means for **India**", "items": items2}})
    scenes.append({"type": "outro", "narration": "Will Nifty end higher today? Comment yes or no. The full story drops at 7 PM.",
                   "data": {"time": "7 PM", "headline": "Higher or lower **today**?", "sub": "Comment yes or no · closing story at 7 PM", "cta": "FOLLOW"}})
    return scenes


def main():
    date_str = [a for a in sys.argv[1:] if not a.startswith("--")][0]
    dd = day_dir(date_str)
    snap = json.loads((dd / "01_RESEARCH_VALIDATION" / "market_snapshot.json").read_text(encoding="utf-8"))
    m = snap["markets"]
    d = datetime.strptime(date_str, "%Y-%m-%d")
    preview = []
    stale = [w for w in snap.get("warnings", []) if w.startswith("STALE")]
    if stale:
        print("BLOCKED:", stale[0])
        print("Indian data is missing the previous session. Re-run market_snapshot.py later or fix the data before producing.")
        sys.exit(2)

    dow, spx, ndq = m["dow"], m["sp500"], m["nasdaq"]
    us_avg = (dow["change_pct"] + spx["change_pct"] + ndq["change_pct"]) / 3
    us_date = datetime.strptime(ndq["date"], "%Y-%m-%d")
    us_day = us_date.strftime("%A")
    fetched = datetime.strptime(snap["fetched_at_ist"][:16], "%Y-%m-%d %H:%M")
    if fetched.date() == d.date() and fetched.hour < 3 or fetched.date() < d.date():
        preview.append("US session may not have closed when the snapshot was taken; re-run after 3 AM IST")

    if us_avg > 0.4:
        headline, mood = "Wall Street **rallies** overnight", "positive"
    elif us_avg < -0.4:
        headline, mood = "Wall Street **slips** overnight", "negative"
    else:
        headline, mood = "A **mixed** night on Wall Street", "mixed"

    scenes = [{
        "type": "hook",
        "narration": "Good morning! Here's what happened overnight, and what it could mean for Indian markets today.",
        "data": {"headline": headline, "label": "NASDAQ COMPOSITE", "from": "@nasdaq.prev_close", "value": "@nasdaq.close",
                 "change": "@nasdaq.change", "changePct": "@nasdaq.change_pct", "badge": f"US close · {us_day} {us_date.day} {us_date.strftime('%b')}"},
    }]

    # Wall Street + Asia
    groups = [{"label": "WALL STREET", "items": [
        {"name": "Dow Jones", "value": "@dow.close", "pct": "@dow.change_pct", "decimals": 0, "cue": "Dow"},
        {"name": "S&P 500", "value": "@sp500.close", "pct": "@sp500.change_pct", "decimals": 0, "cue": "S&P"},
        {"name": "Nasdaq", "value": "@nasdaq.close", "pct": "@nasdaq.change_pct", "decimals": 0, "cue": "Nasdaq"},
    ]}]
    narr = f"On {us_day}, the Dow {moved(dow['change_pct'])}, the S&P 500 {moved(spx['change_pct'])}, and the Nasdaq {moved(ndq['change_pct'])}."
    asia_live = [k for k in ("nikkei", "kospi", "hangseng") if m.get(k, {}).get("date") == date_str]
    if asia_live:
        names = {"nikkei": "Japan's Nikkei", "kospi": "Korea's KOSPI", "hangseng": "Hong Kong's Hang Seng"}
        tiles = {"nikkei": "Nikkei 225", "kospi": "KOSPI", "hangseng": "Hang Seng"}
        groups.append({"label": "ASIA · THIS MORNING", "items": [
            {"name": tiles[k], "value": f"@{k}.close", "pct": f"@{k}.change_pct", "decimals": 0, "cue": names[k].split("'")[0]}
            for k in asia_live]})
        parts = [f"{names[k]} {moved(m[k]['change_pct'], live=True)}" for k in asia_live[:2]]
        narr += " In Asia this morning, " + " and ".join(parts) + "."
    else:
        preview.append("Asian markets have no bar for today yet; Asia omitted from the video")
    scenes.append({"type": "globalGrid", "narration": narr, "data": {"title": "Global **scoreboard**", "sub": "Overnight moves · % change", "groups": groups}})

    # Macro
    brent, usdinr = m["brent"], m["usdinr"]
    crude_issue = crude_suspect(brent)
    if crude_issue:
        preview.append(f"Brent data looks wrong ({crude_issue}); crude left out of the video. Check oil news before adding it back")
    rupee = "stronger" if usdinr["change_pct"] < -0.05 else "weaker" if usdinr["change_pct"] > 0.05 else "steady"
    crude_move = "flat" if abs(brent["change_pct"]) < 0.05 else f"{'up' if brent['change_pct'] > 0 else 'down'} {abs(brent['change_pct']):.1f} percent"
    narr = (f"Brent crude is near {brent['close']:.0f} dollars, {crude_move}, "
            f"and the rupee is {rupee} at {usdinr['close']:.2f} to the dollar.")
    scenes.append({"type": "globalGrid", "narration": narr, "data": {
        "title": "Crude, rupee **& more**", "sub": "Commodities · currencies · bonds",
        "groups": [
            {"label": "COMMODITIES", "items": [
                {"name": "Brent crude $", "value": "@brent.close", "pct": "@brent.change_pct", "cue": "Brent"},
                {"name": "Gold $", "value": "@gold.close", "pct": "@gold.change_pct", "decimals": 0, "cue": "crude"}]},
            {"label": "CURRENCY & BONDS", "items": [
                {"name": "USD/INR", "value": "@usdinr.close", "pct": "@usdinr.change_pct", "cue": "rupee"},
                {"name": "Dollar index", "value": "@dxy.close", "pct": "@dxy.change_pct", "cue": "dollar"},
                {"name": "US 10Y yield %", "value": "@us10y.close", "pct": "@us10y.change_pct", "cue": "to"}]},
        ]}})

    # What it means for India
    items, said = [], []
    us_txt = {"positive": "Positive cues from the US", "negative": "Weak cues from the US", "mixed": "Mixed cues from the US"}[mood]
    items.append({"cue": "US", "text": us_txt, "detail": f"Dow {dow['change_pct']:+.2f}% · Nasdaq {ndq['change_pct']:+.2f}%"})
    said.append(f"US cues are {mood}.")
    if brent["change_pct"] <= -0.3:
        items.append({"cue": "crude", "text": "Cheaper crude helps India", "detail": "India imports most of its oil"})
        said.append("Cheaper crude is a tailwind for India.")
    elif brent["change_pct"] >= 0.3:
        items.append({"cue": "crude", "text": "Costlier crude is a headwind", "detail": "India imports most of its oil"})
        said.append("Costlier crude is a headwind for India.")
    hol = US_HOLIDAYS.get(date_str)
    if hol:
        items.append({"cue": hol, "text": f"US shut today for {hol}", "detail": "No fresh Wall Street cues for tomorrow"})
        said.append(f"And US markets are shut today for {hol}, so there's no fresh lead for tomorrow.")
    nifty = m["nifty"]
    items.append({"cue": "range", "text": "Watch yesterday's range", "detail": f"Nifty {nifty['low']:,.0f} – {nifty['high']:,.0f}"})
    said.append("At the open, watch whether Nifty holds yesterday's range.")
    scenes.append({"type": "reasons", "narration": "What does it mean for us? " + " ".join(said),
                   "data": {"title": "What it means for **India**", "items": items}})

    scenes.append({"type": "outro",
                   "narration": "We'll break down why the market moved right after the closing bell. Follow for three updates every trading day.",
                   "data": {"time": "4:30 PM", "headline": "Closing bell **analysis**", "sub": "Why the market moved today", "cta": "FOLLOW FOR DAILY UPDATES"}})

    if VERSION == "v2":
        scenes = build_v2_scenes(m, mood, headline, us_day, us_date, asia_live, date_str, crude_bad=bool(crude_issue))

    status = "READY FOR HUMAN REVIEW (check GIFT Nifty manually before posting)"
    if preview:
        status = "PREVIEW ONLY: " + "; ".join(preview)
    script = {
        "brand": {"name": "MARKET PULSE", "handle": "@marketpulse"},
        "video": {"id": "morning", "kicker": "MORNING CUES", "accent": "morning", "dateLabel": d.strftime("%d %b %Y").upper()},
        "snapshot": "market_snapshot.json",
        "allowed_numbers": [500],
        "scenes": scenes,
        "publishing": {
            "title": f"{headline.replace('**', '')}: What It Means for Nifty Today ☀️ | {d.strftime('%d %b %Y')}",
            "description": (f"Overnight: Dow {dow['change_pct']:+.2f}%, S&P 500 {spx['change_pct']:+.2f}%, Nasdaq {ndq['change_pct']:+.2f}%. "
                            f"Brent ${brent['close']:.2f}, USD/INR {usdinr['close']:.2f}.\n\n"
                            "Educational content only. Not investment advice. We are not SEBI-registered advisers. Data via Yahoo Finance."),
            "instagram": (f"☀️ Morning cues for {d.strftime('%d %b')}\n\n🇺🇸 Dow {dow['change_pct']:+.2f}% · Nasdaq {ndq['change_pct']:+.2f}%\n"
                          f"🛢️ Brent ${brent['close']:.2f}\n💱 USD/INR {usdinr['close']:.2f}\n\nClosing bell analysis at 4:30 PM 🔔\nEducational only · Not investment advice"),
            "hashtags": ["#StockMarket", "#Nifty", "#GlobalMarkets", "#WallStreet", "#StockMarketIndia", "#Shorts"],
            "status": status,
        },
    }
    if VERSION == "v2":
        script["voice"] = V2_VOICE
        script["scene_gap"] = 0.12
        script["max_seconds"] = 45
        script["allowed_numbers"] = [500]
    out = (dd / VERSION.upper() if VERSION else dd) / "02_FINAL_SCRIPTS"
    out.mkdir(parents=True, exist_ok=True)
    (out / "morning.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Saved", out / "morning.json")
    print("Status:", status)
    for s in scenes:
        print(" -", s["narration"])


if __name__ == "__main__":
    main()
