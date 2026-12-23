"""Built-in script writer: makes a slot's script from the market data alone, with no AI and no network
beyond Yahoo prices. daily.py uses it whenever Claude is unavailable (owner, 21 Dec 2026).

    python ENGINE/autowrite.py 2026-12-22 closing      snapshot -> script -> checks + voice (no render)
    python ENGINE/autowrite.py 2026-12-22 closing --script-only    just write the script JSON

It picks the day's strongest story from the numbers (a big stock move, a reversal, a streak, a broken
high/low...), words it from several variants, and avoids repeating a story type or wording used recently
(logs/autowrite_history.json). It never states a cause it can't see in the data: the "why" scene only
lists other numbers ("Behind the numbers"). Exit codes: 0 ok, 2 stale data, 3 failed checks.
"""
import json
import math
import re
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ENGINE"))
import calendar_in as cal  # noqa: E402
from build_morning import US_HOLIDAYS, crude_suspect, day_dir  # noqa: E402

HISTORY = ROOT / "logs" / "autowrite_history.json"
VOICE = {"engine": "edge", "voice": "en-IN-PrabhatNeural", "rate": "+14%", "trail": 0.12}
EDU = "(Educational only · Not a buy/sell call)"
LEGAL = ("Educational content only. Not investment advice or a buy/sell recommendation. "
         "We are not SEBI-registered advisers. Data: NSE/BSE via Yahoo Finance.")
TAG = {"HDFC Bank": "#HDFCBank", "ICICI Bank": "#ICICIBank", "Bharti Airtel": "#Airtel", "L&T": "#LarsenToubro",
       "Axis Bank": "#AxisBank", "Kotak Bank": "#KotakBank", "Bajaj Finance": "#BajajFinance"}
KICK = {"closing": "CLOSING BELL", "morning": "MORNING CUES", "weekly": "WEEK IN REVIEW", "weekahead": "WEEK AHEAD"}


# ---------- small helpers ----------
def tag(name):
    return TAG.get(name, "#" + re.sub(r"\W", "", name))


def rose(p, past=True):
    return ("rose" if p > 0 else "fell") if past else ("up" if p > 0 else "down")


def pct(p):
    """Spoken: one decimal, no sign."""
    return f"{abs(p):.1f} percent"


def signed(v, d=2):
    return f"{v:+,.{d}f}"


def round_above(v, step=100):
    return int(math.floor(v / step) * step + step)


def round_below(v, step=100):
    return int(math.ceil(v / step) * step - step)


def pos_in_range(b):
    span = b["high"] - b["low"]
    return 0.5 if span <= 0 else (b["close"] - b["low"]) / span


def where_closed(b):
    p = pos_in_range(b)
    return "near the top of its range" if p >= 0.75 else "near the bottom of its range" if p <= 0.25 else "around the middle of its range"


def streak(bars):
    """Signed number of sessions in a row in the same direction, ending at the last bar."""
    n = 0
    for a, b in zip(reversed(bars[:-1]), reversed(bars[1:])):
        s = 1 if b["close"] > a["close"] else -1
        if n and (n > 0) != (s > 0):
            break
        n += s
    return n


def load_history():
    try:
        return json.loads(HISTORY.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []


def choose(stories, slot, date_str):
    """Highest score wins; a story type used in this slot in the last 4 runs counts for less.
    Within a story, the wording that was used longest ago is taken."""
    hist = [h for h in load_history() if h["slot"] == slot and h["date"] != date_str]
    recent = [h["key"] for h in hist[-4:]]
    for s in stories:
        s["rank"] = s["score"] * (0.65 ** recent.count(s["key"]))
    best = max(stories, key=lambda s: s["rank"])
    last_use = {h["variant"]: i for i, h in enumerate(hist) if h["key"] == best["key"]}
    v = min(range(len(best["variants"])), key=lambda i: (last_use.get(i, -1), i))
    return best, v, best["variants"][v]


def remember(slot, date_str, key, variant, title):
    hist = [h for h in load_history() if not (h["slot"] == slot and h["date"] == date_str)]
    hist.append({"date": date_str, "slot": slot, "key": key, "variant": variant, "title": title})
    HISTORY.parent.mkdir(exist_ok=True)
    HISTORY.write_text(json.dumps(hist[-300:], indent=1, ensure_ascii=False), encoding="utf-8")


def pick(options, date_str, salt=0):
    """A stable rotation by date for minor wording."""
    return options[(datetime.strptime(date_str, "%Y-%m-%d").toordinal() + salt) % len(options)]


def hook(narration, headline, label, key, week=False):
    pre = "week_" if week else ""
    return {"type": "hook", "narration": narration, "data": {
        "headline": headline, "label": label, "from": f"@{key}.{pre}prev_close", "value": f"@{key}.close",
        "change": f"@{key}.{pre}change", "changePct": f"@{key}.{pre}change_pct"}}


def outro(narration, headline, sub, time):
    return {"type": "outro", "narration": narration, "data": {"time": time, "headline": headline, "sub": sub, "cta": "FOLLOW"}}


def publishing(title, body, tags, question):
    core = ["#Nifty", "#StockMarketIndia"]
    extra = [t for t in dict.fromkeys(tags) if t not in core][:2]
    legal = "\n\n" + LEGAL
    return {
        "title": f"{title} #Shorts"[:100],
        "description": body + "\n\n🔔 Follow The Market Gossips for daily updates." + legal + "\n\n" + " ".join(core + extra + ["#Shorts"]),
        "instagram": f"{title}\n\n{body}\n\n🔔 Follow @themarketgossips\nEducational only · Not investment advice · Not SEBI-registered\n\n"
                     + " ".join(core + extra + ["#ShareMarket"]),
        "hashtags": core + extra + ["#Shorts"],
        "pinned_comment": f"{question} {EDU}",
        "status": "READY (built-in writer: every line comes from market data)",
    }


def wrap(slot, date_str, scenes, pub, allowed=()):
    d = datetime.strptime(date_str, "%Y-%m-%d")
    return {"video": {"id": slot, "kicker": KICK[slot], "accent": slot, "dateLabel": d.strftime("%a · %d %b %Y").upper()},
            "snapshot": "market_snapshot.json", "writer": "autowrite", "voice": VOICE, "max_seconds": 45, "scene_gap": 0.12,
            "allowed_numbers": sorted(set(allowed)), "scenes": scenes, "publishing": pub}


# ---------- shared scenes ----------
def big_names(stocks, field, n=5):
    return sorted(stocks.items(), key=lambda kv: -abs(kv[1][field]))[:n]


def movers_scene(stocks, field, title_, lead_word, skip=None):
    """The biggest movers, with one sentence naming the best and the worst."""
    items = big_names(stocks, field)
    ranked = sorted(stocks.items(), key=lambda kv: kv[1][field])
    worst, best = ranked[0], ranked[-1]
    names = [n for n, _ in items]
    for extra in (worst, best):
        if extra[0] not in names:
            items[-1 if extra is worst else -2] = extra
            names = [n for n, _ in items]
    w, b = worst[1][field], best[1][field]
    if w >= 0:
        n = f"{lead_word}, {best[0]} gained the most, and even the weakest, {worst[0]}, held up."
    elif b <= 0:
        n = f"{lead_word}, {worst[0]} fell the most, and not one of them closed higher."
    else:
        n = f"{lead_word}, {worst[0]} fell the most, while {best[0]} did best."
    data = [{"name": name, "pct": f"@{name}.{field}"} for name, _ in items]  # no cues: the card fills at once
    return {"type": "movers", "narration": n, "data": {"title": title_, "items": data}}


def plan_scene(date_str, m):
    n = m["nifty"]
    nxt = cal.next_session(date_str)
    hi, lo = round_above(n["high"]), round_below(n["low"])
    return {"type": "tradePlan", "hold": 1.2,
            "narration": "Next session: above today's high is a breakout, below today's low is a breakdown. In between, it's a no-trade zone.",
            "data": {"title": f"Nifty map · **{nxt.strftime('%a')} {nxt.day} {nxt.strftime('%b')}**",
                     "sub": "Observed levels from today's session",
                     "resistance": {"cue": "Next", "items": [{"price": hi, "label": "Round number"}, {"price": "@nifty.high", "label": "Today's high"}]},
                     "support": {"cue": "above", "items": [{"price": "@nifty.low", "label": "Today's low"}, {"price": lo, "label": "Round number"}]},
                     "triggers": {"cue": "breakout", "above": "@nifty.high", "below": "@nifty.low"},
                     "zone": {"cue": "no-trade", "from": "@nifty.low", "to": "@nifty.high", "note": "Between today's low and high: no clear direction yet"},
                     "footnote": "Observed price levels from real NSE data · Educational, not a buy/sell recommendation"}}, hi, lo


# ---------- closing ----------
def closing(date_str, snap):
    m, st = snap["markets"], snap["stocks"]
    n, bn, it = m["nifty"], m.get("banknifty"), m.get("niftyit")
    bars = n["bars"]
    prev_day = datetime.strptime(bars[-2]["date"], "%Y-%m-%d").strftime("%A")
    N, rng = n["change_pct"], (n["high"] - n["low"]) / n["prev_close"] * 100
    pts, swing = abs(n["change"]), n["high"] - n["low"]
    S = []

    name, s = max(st.items(), key=lambda kv: abs(kv[1]["change_pct"]))
    p = s["change_pct"]
    dn = p < 0
    against = (p < 0) != (N < 0)
    S.append({"key": "stock", "score": abs(p) * (1.15 if against else 1.0), "focus": name, "variants": [
        (f"{name} {'Sinks' if dn else 'Jumps'} {abs(p):.1f}% as Nifty {'Falls' if N < 0 else 'Rises'}",
         f"{name} just {'lost' if dn else 'gained'} {pct(p)} in one day.", f"**{name}** {'sinks' if dn else 'jumps'}"),
        (f"What Just Happened to {name}? {signed(p, 1)}% Today",
         f"What just happened to {name}? It {rose(p)} {pct(p)}.", f"What happened to **{name}**?"),
        (f"{name} Was Today's Biggest Mover: {signed(p, 1)}%",
         f"One big name moved more than the rest today: {name}.", f"**{name}** stole the show"),
    ]})
    S.append({"key": "big_day", "score": abs(N) * 2.3 if abs(N) >= 0.8 else 0, "variants": [
        (f"Nifty {'Drops' if N < 0 else 'Jumps'} {pts:,.0f} Points in One Day",
         f"Nifty {'lost' if N < 0 else 'added'} {pts:,.0f} points in a single day.", f"**{pts:,.0f} points** in one day"),
        (f"A {'Red' if N < 0 else 'Green'} Day: Nifty {signed(N, 1)}%",
         f"That was a big {'red' if N < 0 else 'green'} day. Nifty {rose(N)} {pct(N)}.", f"A big **{'red' if N < 0 else 'green'}** day"),
    ]})
    S.append({"key": "round_trip", "score": rng * 2.2 if rng >= 0.8 and abs(N) < 0.25 else 0, "variants": [
        (f"Nifty Swung {swing:,.0f} Points and Went Nowhere",
         f"Nifty swung {swing:,.0f} points today, and went almost nowhere.", "A **wild ride** to nowhere"),
        (f"Flat Close, Wild Day: Nifty's {swing:,.0f}-Point Swing",
         f"The close looks calm. The day wasn't: a {swing:,.0f} point swing.", "Calm close, **wild day**"),
    ]})
    gap = (n["open"] / n["prev_close"] - 1) * 100
    flipped = abs(gap) >= 0.25 and abs(N) >= 0.2 and (gap > 0) != (N > 0)
    S.append({"key": "reversal", "score": 1.6 + abs(gap - N) if flipped else 0, "variants": [
        (f"Nifty Opened {'Higher' if gap > 0 else 'Lower'}, Then Flipped",
         f"Nifty opened {'higher' if gap > 0 else 'lower'} today. Then it completely flipped.", "The day that **flipped**"),
        (f"{'Morning Gains, Evening Pain' if gap > 0 else 'From Red to Green'} for Nifty",
         f"{'The morning gains did not survive.' if gap > 0 else 'It started in the red, and ended in the green.'}",
         f"{'Gains **gone**' if gap > 0 else '**Red** to green'}"),
    ]})
    k = streak(bars)
    word = {3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}.get(abs(k), str(abs(k)))
    S.append({"key": "streak", "score": 1.2 + 0.45 * abs(k) if abs(k) >= 3 else 0, "variants": [
        (f"Nifty {'Rises' if k > 0 else 'Falls'} {abs(k)} Days in a Row",
         f"That's {word} days in a row. Nifty {'keeps climbing' if k > 0 else 'keeps falling'}.", f"**{abs(k)} days** in a row"),
        (f"{abs(k)} Straight {'Gains' if k > 0 else 'Losses'}: Can Nifty {'Keep Going' if k > 0 else 'Stop Falling'}?",
         f"Nifty has now {'gained' if k > 0 else 'dropped'} {word} sessions straight.", f"{abs(k)} straight **{'gains' if k > 0 else 'losses'}**"),
    ]})
    older = [b["close"] for b in bars[-21:-1]]
    if len(older) >= 15 and (n["close"] > max(older) or n["close"] < min(older)):
        up = n["close"] > max(older)
        S.append({"key": "extreme", "score": 3.0, "variants": [
            (f"Nifty Hits a One-Month {'High' if up else 'Low'}", f"Nifty just made its {'highest' if up else 'lowest'} close in about a month.",
             f"One-month **{'high' if up else 'low'}**"),
            (f"{'Highest' if up else 'Lowest'} Nifty Close in Weeks", f"We haven't seen Nifty close this {'high' if up else 'low'} in weeks.",
             f"{'Highest' if up else 'Lowest'} close in **weeks**")]})
    allowed = []
    a, b = math.floor(n["prev_close"] / 500), math.floor(n["close"] / 500)
    if a != b:
        lvl = max(a, b) * 500
        allowed.append(lvl)
        S.append({"key": "round_level", "score": 2.8, "variants": [
            (f"Nifty {'Reclaims' if b > a else 'Loses'} {lvl:,}", f"Nifty just closed {'above' if b > a else 'below'} {lvl:,}.", f"**{lvl:,}** {'reclaimed' if b > a else 'lost'}"),
            (f"{lvl:,} Is {'Back' if b > a else 'Gone'}: Nifty {signed(N, 1)}%", f"{lvl:,} is {'back' if b > a else 'gone'}. Nifty closed on the {'right' if b > a else 'wrong'} side of it.",
             f"{lvl:,} is **{'back' if b > a else 'gone'}**")]})
    if bn and it and (bn["change_pct"] > 0) != (it["change_pct"] > 0):
        d = abs(bn["change_pct"] - it["change_pct"])
        lead, lag = ("Banks", "IT") if bn["change_pct"] > 0 else ("IT", "Banks")
        S.append({"key": "split", "score": d * 1.15 if d >= 1 else 0, "variants": [
            (f"{lead} Up, {lag} Down: The Market Split in Two", f"{lead} went up, {lag} went down. The market split in two today.", "A market **split** in two"),
            (f"{lead} vs {lag}: Today's Tug of War", f"It was {lead} versus {lag} today, and they pulled opposite ways.", f"**{lead}** vs {lag}")]})
    S.append({"key": "plain", "score": 0.6, "variants": [
        (f"Nifty Ends {signed(n['change'], 0)} Points: What Moved It?", f"Nifty closed {rose(N, False)} today. But which stocks moved it?", "Who **moved** the market?"),
        (f"A Quiet Day? Look Inside Nifty's {signed(N, 1)}%", "It looked like a quiet day. Look a little closer.", "Look **closer**")]})

    story, vi, (title, line, head) = choose(S, "closing", date_str)
    focus = story.get("focus")
    scenes = [hook(line, head, f"{focus.upper()} · TODAY'S CLOSE" if focus else "NIFTY 50 · TODAY'S CLOSE", focus or "nifty")]

    if n["close"] > n["prev_high"]:
        rel, lv = f"Nifty closed above {prev_day}'s high", [("prev_high", f"{prev_day.upper()}'S HIGH", "support", prev_day), ("high", "TODAY'S HIGH", "key", "closed")]
    elif n["close"] < n["prev_low"]:
        rel, lv = f"Nifty closed below {prev_day}'s low", [("prev_low", f"{prev_day.upper()}'S LOW", "resistance", prev_day), ("low", "TODAY'S LOW", "key", "closed")]
    else:
        rel, lv = f"Nifty closed between {prev_day}'s high and low", [("prev_high", f"{prev_day.upper()}'S HIGH", "resistance", "high"), ("prev_low", f"{prev_day.upper()}'S LOW", "support", "low")]
    scenes.append({"type": "chart", "narration": f"{rel}, {where_closed(n)}.", "data": {
        "title": "Nifty's day on **one chart**", "close": "@nifty.close", "change": "@nifty.change", "changePct": "@nifty.change_pct",
        "bars": "@nifty.bars[-12:]",
        "levels": [{"price": f"@nifty.{f}", "label": l, "kind": kd, "cue": c, **({"labelBelow": True} if "low" in f else {})} for f, l, kd, c in lv]}})
    scenes.append(movers_scene(st, "change_pct", "Big names **today**", "Among the big names"))

    # Behind the numbers: other data points in the same direction, never a claimed cause
    facts = []
    if bn and abs(bn["change_pct"]) >= 0.3:
        facts.append(("Bank", f"Bank Nifty {rose(bn['change_pct'])} {pct(bn['change_pct'])}", f"Bank Nifty {signed(bn['change_pct'])}%", "Banks are the biggest weight in Nifty"))
    if it and abs(it["change_pct"]) >= 0.3:
        facts.append(("IT", f"IT stocks {rose(it['change_pct'])} {pct(it['change_pct'])}", f"Nifty IT {signed(it['change_pct'])}%", "Large technology exporters"))
    vix, inr = m.get("indiavix"), m.get("usdinr")
    if vix and vix["date"] == n["date"] and abs(vix["change_pct"]) >= 4:
        facts.append(("fear", f"the fear gauge, India VIX, went {rose(vix['change_pct'], False)} {pct(vix['change_pct'])}", f"India VIX {signed(vix['change_pct'])}%", "Measures how much movement traders expect"))
    if inr and abs(inr["change_pct"]) >= 0.25:
        facts.append(("rupee", f"the rupee {'weakened' if inr['change_pct'] > 0 else 'strengthened'} to {inr['close']:.2f}", f"USD/INR {inr['close']:.2f}", "Rupees per US dollar"))
    dow = m.get("dow")
    if dow and abs(dow["change_pct"]) >= 0.5 and dow["date"] < n["date"]:
        facts.append(("Wall", f"Wall Street had last closed {'higher' if dow['change_pct'] > 0 else 'lower'}", f"Dow Jones {signed(dow['change_pct'])}%", "Last US close before today's session"))
    if len(facts) < 2 and story["key"] != "round_trip":
        facts.append(("range", f"the whole day's range was {swing:,.0f} points", f"Day range: {swing:,.0f} points", f"{n['low']:,.2f} – {n['high']:,.2f}"))
    facts = facts[:2]
    say = " and ".join(f[1] for f in facts)
    scenes.append({"type": "reasons", "narration": f"Behind the numbers: {say}.", "data": {
        "title": "Behind the **numbers**", "items": [{"cue": c, "text": t, "detail": d} for c, _, t, d in facts]}})
    plan, hi, lo = plan_scene(date_str, m)
    scenes.append(plan)

    nxt = cal.next_session(date_str)
    gap_days = (nxt - datetime.strptime(date_str, "%Y-%m-%d").date()).days
    when = "tomorrow" if gap_days == 1 else f"on {nxt.strftime('%A')}"
    q = pick([f"Will Nifty close higher {when}?", f"Does Nifty break today's high {when}?", f"Green or red {when}?"], date_str)
    ans = "Comment green or red" if q.startswith("Green") else "Comment yes or no"
    friday = datetime.strptime(date_str, "%Y-%m-%d").weekday() == 4
    scenes.append(outro(f"{q} {ans}, and follow for the next update.", f"What happens **{when}**?", ans,
                        "SAT 10 AM" if friday else "7:30 AM"))
    movers_txt = " · ".join(f"{k} {signed(v['change_pct'])}%" for k, v in big_names(st, "change_pct", 4))
    lines = [f"📊 Nifty 50: {n['close']:,.2f} ({signed(n['change'])}, {signed(N)}%)", f"↕️ Day range: {n['low']:,.2f} – {n['high']:,.2f}"]
    if m.get("sensex"):
        lines.append(f"📊 Sensex: {m['sensex']['close']:,.2f} ({signed(m['sensex']['change_pct'])}%)")
    if bn:
        lines.append(f"🏦 Bank Nifty: {bn['close']:,.2f} ({signed(bn['change_pct'])}%)")
    lines += [f"🔎 Movers: {movers_txt}", "", f"🗺️ Observed levels for {nxt.strftime('%a')} {nxt.day} {nxt.strftime('%b')}: {n['high']:,.2f} / {hi:,} above, {n['low']:,.2f} / {lo:,} below."]
    top = max(st, key=lambda k_: abs(st[k_]["change_pct"]))
    pub = publishing(title, line + "\n\n" + "\n".join(lines), [tag(focus or top), "#BankNifty" if bn and abs(bn["change_pct"]) >= 0.5 else "#Sensex"], q)
    return wrap("closing", date_str, scenes, pub, allowed + [round(swing), round(pts)]), story["key"], vi, title


# ---------- morning ----------
def morning(date_str, snap):
    m = snap["markets"]
    d = datetime.strptime(date_str, "%Y-%m-%d").date()
    # Yahoo sometimes misses a symbol: every block below works with whatever arrived (only Nifty is required)
    dow, ndq, brent, inr, gold, nif = m.get("dow"), m.get("nasdaq"), m.get("brent"), m.get("usdinr"), m.get("gold"), m["nifty"]
    us = [k for k in ("dow", "sp500", "nasdaq") if m.get(k)]
    us_date = datetime.strptime(m[us[-1]]["date"], "%Y-%m-%d").date() if us else d - timedelta(days=1)
    when = "overnight" if us_date == d - timedelta(days=1) else f"on {us_date.strftime('%A')}"
    When = when[0].upper() + when[1:]
    crude_ok = bool(brent) and not crude_suspect(brent)
    avg = sum(m[k]["change_pct"] for k in us) / len(us) if us else 0.0
    S = []
    p = ndq["change_pct"] if ndq else 0.0
    if ndq:
      S.append({"key": "nasdaq", "score": abs(p) * 1.5, "focus": ("nasdaq", "NASDAQ COMPOSITE"), "variants": [
        (f"Nasdaq {'Drops' if p < 0 else 'Jumps'} {abs(p):.1f}%: Will Indian IT Follow?", f"US tech stocks {'dropped' if p < 0 else 'jumped'} {when}. Will Indian IT follow?", f"US tech **{'drops' if p < 0 else 'jumps'}**"),
        (f"US Tech {'Sells Off' if p < 0 else 'Rallies'}: Watch IT Stocks Today", f"Watch IT stocks today. The Nasdaq {rose(p)} {pct(p)} {when}.", "Watch **IT stocks** today")]})
    if us:
      S.append({"key": "wall_street", "score": abs(avg) * 1.6, "focus": ("dow", "DOW JONES"), "variants": [
        (f"Wall Street {'Slides' if avg < 0 else 'Climbs'}: Trouble or Relief for Nifty?" if avg < 0 else "Wall Street Climbs: Does Nifty Get a Boost?",
         f"Wall Street closed {'in the red' if avg < 0 else 'in the green'} {when}. Does Nifty care?", f"Wall Street in the **{'red' if avg < 0 else 'green'}**"),
        (f"{'Red' if avg < 0 else 'Green'} Screens in the US Before Nifty Opens", f"{'Red' if avg < 0 else 'Green'} screens across Wall Street {when}. Now it's India's turn.", "Now it's **India's turn**")]})
    us_focus = ("nasdaq", "NASDAQ COMPOSITE") if ndq else ("dow", "DOW JONES") if dow else ("sp500", "S&P 500") if us else ("nifty", "NIFTY 50 · LAST CLOSE")
    if crude_ok:
        c = brent["change_pct"]
        S.append({"key": "crude", "score": abs(c) * 0.85 if abs(c) >= 1 else 0, "focus": ("brent", "BRENT CRUDE · $"), "variants": [
            (f"Oil {'Falls' if c < 0 else 'Jumps'} {abs(c):.1f}%: Why India Cares", f"Oil just {'fell' if c < 0 else 'jumped'} {pct(c)}. Here's why India cares.", f"Oil **{'falls' if c < 0 else 'jumps'}**"),
            (f"{'Cheaper' if c < 0 else 'Costlier'} Oil: {'Good' if c < 0 else 'Bad'} News for India?", f"{'Cheaper' if c < 0 else 'Costlier'} oil this morning. {'Good' if c < 0 else 'Bad'} news for India?", f"**{'Cheaper' if c < 0 else 'Costlier'}** oil")]})
    r = inr["change_pct"] if inr else 0.0
    if inr:
      S.append({"key": "rupee", "score": abs(r) * 4 if abs(r) >= 0.3 else 0, "focus": ("usdinr", "RUPEES PER US DOLLAR"), "variants": [
        (f"The Rupee {'Weakens' if r > 0 else 'Gains'}: What It Changes for You", f"The rupee just {'got weaker' if r > 0 else 'got stronger'}. One dollar is now {inr['close']:.2f}.", f"The rupee **{'weakens' if r > 0 else 'gains'}**"),
        (f"One Dollar = {inr['close']:.2f} Rupees", f"One dollar now costs {inr['close']:.2f} rupees.", "**Dollar** vs rupee")]})
    if gold:
        g = gold["change_pct"]
        S.append({"key": "gold", "score": abs(g) * 1.2 if abs(g) >= 1 else 0, "focus": ("gold", "GOLD · $ PER OUNCE"), "variants": [
            (f"Gold {'Drops' if g < 0 else 'Jumps'} {abs(g):.1f}% Before the Market Opens", f"Gold {'dropped' if g < 0 else 'jumped'} {pct(g)}. That's a big move for gold.", f"Gold **{'drops' if g < 0 else 'jumps'}**"),
            (f"Why Everyone Is Watching Gold: {signed(g, 1)}%", f"Holding gold? It just {rose(g)} {pct(g)}.", "Holding **gold**?")]})
    S.append({"key": "plain", "score": 0.5, "focus": us_focus, "variants": [
        ("No Clear Signal From the US: Nifty Is on Its Own", "No clear signal from Wall Street. Nifty is on its own today.", "Nifty is **on its own**"),
        ("Three Numbers to Know Before Nifty Opens", "Three numbers to know before Nifty opens.", "**Three numbers** to know")]})
    story, vi, (title, line, head) = choose(S, "morning", date_str)
    key, label = story["focus"]
    h = hook(line, head, label, key)
    h["data"]["badge"] = f"US close · {us_date.strftime('%a')} {us_date.day} {us_date.strftime('%b')}" if key in ("dow", "nasdaq") else "Latest price"
    scenes = [h]

    asia = [k for k in ("nikkei", "kospi", "hangseng") if m.get(k, {}).get("date") == date_str]
    tiles = {"nikkei": "Nikkei 225", "kospi": "KOSPI", "hangseng": "Hang Seng"}
    names = {"dow": ("Dow Jones", "Dow"), "sp500": ("S&P 500", None), "nasdaq": ("Nasdaq", "Nasdaq")}
    said = lambda x: "was flat" if abs(x) < 0.05 else f"{rose(x)} {pct(x)}"  # noqa: E731
    if dow and ndq:
        same = (dow["change_pct"] > 0) == (ndq["change_pct"] > 0)
        nar = f"{When}, the Dow {said(dow['change_pct'])}, {'and' if same else 'while'} the Nasdaq {said(ndq['change_pct'])}."
    elif dow or ndq:
        k = "dow" if dow else "nasdaq"
        nar = f"{When}, the {names[k][1]} {said(m[k]['change_pct'])}."
    else:
        nar = ""
    cues = {k for k in ("dow", "nasdaq") if m.get(k) and names[k][1] in nar}
    items = [{"name": names[k][0], "pct": f"@{k}.change_pct", **({"cue": names[k][1]} if k in cues else {})} for k in us]
    items += [{"name": tiles[k], "pct": f"@{k}.change_pct", **({"cue": "Asia"} if i == 0 else {})} for i, k in enumerate(asia)]
    if asia:
        ups = sum(m[k]["change_pct"] > 0 for k in asia)
        nar += f" Asia is {'higher' if ups == len(asia) else 'lower' if ups == 0 else 'mixed'} this morning."
    if items and nar.strip():
        scenes.append({"type": "movers", "narration": nar.strip(), "data": {"title": "Global **scoreboard**", "sub": "Latest session · % change", "items": items}})

    rup = "stronger" if r < -0.05 else "weaker" if r > 0.05 else "steady"
    cur_items = ([{"name": "USD/INR", "value": "@usdinr.close", "pct": "@usdinr.change_pct", "cue": "rupee"}] if inr else []) + \
                ([{"name": "Dollar index", "value": "@dxy.close", "pct": "@dxy.change_pct", **({"cue": "at"} if inr else {})}] if m.get("dxy") else [])
    cur = [{"label": "CURRENCY", "items": cur_items}] if cur_items else []
    rupee_line = f"The rupee is {rup} at {inr['close']:.2f}." if inr else ""
    if crude_ok:
        c = brent["change_pct"]
        mv = "flat" if abs(c) < 0.05 else f"{rose(c, False)} {pct(c)}"
        com = [{"name": "Brent crude $", "value": "@brent.close", "pct": "@brent.change_pct", "cue": "Crude"}]
        if gold:
            com.append({"name": "Gold $", "value": "@gold.close", "pct": "@gold.change_pct", "decimals": 0, "cue": "near"})
        scenes.append({"type": "globalGrid", "narration": f"Crude is {mv}, near {brent['close']:.0f} dollars. {rupee_line}".strip(),
                       "data": {"title": "Crude **& rupee**" if inr else "**Crude** oil", "groups": [{"label": "COMMODITIES", "items": com}] + cur}})
    elif inr:
        scenes.append({"type": "globalGrid", "narration": f"The rupee is {rup} at {inr['close']:.2f} to the dollar.",
                       "data": {"title": "Rupee **& dollar**", "groups": cur}})

    take, it2 = [], []
    if crude_ok and abs(brent["change_pct"]) >= 0.3:
        low = brent["change_pct"] < 0
        take.append(f"India imports most of its oil, so {'cheaper' if low else 'costlier'} crude {'helps' if low else 'hurts'}.")
        it2.append({"cue": "oil", "text": f"{'Cheaper crude helps' if low else 'Costlier crude hurts'}", "detail": "India imports most of its oil"})
    exp = cal.expiry_on(d)
    if exp:
        take.append(f"Today is {exp} expiry, so expect quick swings.")
        it2.append({"cue": "expiry", "text": f"Nifty {exp} expiry today", "detail": "Positions close out; moves can be sharp"})
    hol = US_HOLIDAYS.get(date_str)
    if hol:
        take.append(f"US markets are shut today for {hol}.")
        it2.append({"cue": "shut", "text": f"US shut today: {hol}", "detail": "No fresh Wall Street lead tonight"})
    prev = datetime.strptime(nif["date"], "%Y-%m-%d").strftime("%A")
    take.append(f"For Nifty, {prev}'s high and low are the lines to watch.")
    it2.append({"cue": prev, "text": f"{prev}'s range", "detail": f"Nifty {nif['low']:,.0f} – {nif['high']:,.0f}"})
    scenes.append({"type": "reasons", "narration": " ".join(take), "data": {"title": "What it means for **India**", "items": it2}})
    q = pick(["Will Nifty end higher today?", "Green or red for Nifty today?", "Does Nifty hold up today?"], date_str)
    ans = "Comment green or red" if q.startswith("Green") else "Comment yes or no"
    scenes.append(outro(f"{q} {ans}. The full story drops at 7 PM.", "Higher or lower **today**?", f"{ans} · closing story at 7 PM", "7 PM"))
    body = [line, ""] + (["🇺🇸 " + " · ".join(f"{names[k][0]} {signed(m[k]['change_pct'])}%" for k in us)] if us else [])
    if asia:
        body.append("🌏 " + " · ".join(f"{tiles[k]} {signed(m[k]['change_pct'])}%" for k in asia))
    if crude_ok:
        body.append(f"🛢️ Brent ${brent['close']:.2f} ({signed(brent['change_pct'])}%)")
    body += ([f"💱 USD/INR {inr['close']:.2f}"] if inr else []) + [f"📊 Nifty's last range: {nif['low']:,.2f} – {nif['high']:,.2f}"]
    tags = {"nasdaq": ["#ITStocks", "#Nasdaq"], "crude": ["#CrudeOil", "#WallStreet"], "rupee": ["#Rupee", "#Dollar"], "gold": ["#Gold", "#WallStreet"]}
    pub = publishing(title, "\n".join(body), (["#NiftyExpiry"] if exp else []) + tags.get(story["key"], ["#WallStreet", "#GlobalMarkets"]), q)
    return wrap("morning", date_str, scenes, pub), story["key"], vi, title


# ---------- weekly ----------
def weekly(date_str, snap):
    m = snap["markets"]
    st = {k: v for k, v in snap["stocks"].items() if "week_change_pct" in v}
    n, bn, it = m["nifty"], m.get("banknifty", {}), m.get("niftyit", {})
    W, pts = n["week_change_pct"], abs(n["week_change"])
    swing = n["week_high"] - n["week_low"]
    name, s = max(st.items(), key=lambda kv: abs(kv[1]["week_change_pct"]))
    p = s["week_change_pct"]
    S = [{"key": "stock", "score": abs(p) * 0.7, "focus": name, "variants": [
            (f"{name} {'Lost' if p < 0 else 'Gained'} {abs(p):.1f}% in One Week", f"{name} {'lost' if p < 0 else 'gained'} {pct(p)} in just one week.", f"**{name}**'s big week"),
            (f"The Stock of the Week: {name} {signed(p, 1)}%", f"One stock stood out this week: {name}, {rose(p, False)} {pct(p)}.", f"Stock of the week: **{name}**")]},
         {"key": "index", "score": abs(W) * 2, "variants": [
            (f"Nifty {'Lost' if W < 0 else 'Gained'} {pts:,.0f} Points This Week", f"Nifty {'lost' if W < 0 else 'gained'} {pts:,.0f} points this week.", f"**{pts:,.0f} points** in a week"),
            (f"Was It a {'Bad' if W < 0 else 'Good'} Week? Nifty {signed(W, 1)}%", f"Did your portfolio feel it? Nifty {rose(W)} {pct(W)} this week.", "Did you **feel** it?")]},
         {"key": "swing", "score": swing / n["week_prev_close"] * 100 if abs(W) < 0.5 else 0, "variants": [
            (f"Nifty Moved {swing:,.0f} Points and Ended Almost Flat", f"Nifty travelled {swing:,.0f} points this week, and ended almost where it began.", "A long trip to **nowhere**")]}]
    story, vi, (title, line, head) = choose(S, "weekly", date_str)
    f = story.get("focus")
    wk = [b for b in n["bars"] if b["date"] >= n["week_start"]]
    hi_day = datetime.strptime(max(wk, key=lambda b: b["high"])["date"], "%Y-%m-%d").strftime("%A")
    lo_day = datetime.strptime(min(wk, key=lambda b: b["low"])["date"], "%Y-%m-%d").strftime("%A")
    where = f"The week's high and low both came on {hi_day}." if hi_day == lo_day else f"The week's high came on {hi_day}, and the low on {lo_day}."
    scenes = [hook(line, head, f"{(f or 'Nifty 50').upper()} · THIS WEEK", f or "nifty", week=True),
              {"type": "chart", "narration": where, "data": {
                  "title": "The week on **one chart**", "close": "@nifty.close", "change": "@nifty.week_change", "changePct": "@nifty.week_change_pct",
                  "bars": "@nifty.bars[-10:]", "levels": [{"price": "@nifty.week_high", "label": "WEEK HIGH", "kind": "resistance", "cue": "high"},
                                                           {"price": "@nifty.week_low", "label": "WEEK LOW", "kind": "support", "cue": "low", "labelBelow": True}]}},
              movers_scene(st, "week_change_pct", "The week's **movers**", "Across the week")]
    facts = []
    if "week_change_pct" in bn:
        facts.append(("Bank", f"Bank Nifty {rose(bn['week_change_pct'])} {pct(bn['week_change_pct'])}", f"Bank Nifty {signed(bn['week_change_pct'])}%", "Change over the week"))
    if "week_change_pct" in it:
        facts.append(("IT", f"IT stocks {rose(it['week_change_pct'])} {pct(it['week_change_pct'])}", f"Nifty IT {signed(it['week_change_pct'])}%", "Change over the week"))
    if facts:
        scenes.append({"type": "reasons", "narration": "By sector, " + " and ".join(x[1] for x in facts) + ".", "data": {
            "title": "Sector **check**", "items": [{"cue": c, "text": t, "detail": d} for c, _, t, d in facts]}})
    idea = cal.idea_for(date_str, offset=7)
    scenes.append({"type": "reasons", "narration": idea["say"], "data": {"title": "One idea, **made simple**", "items": idea["items"]}})
    q = "Was your week green or red?"
    scenes.append(outro(f"{q} Comment below. Next week's calendar comes tomorrow at 6 PM.", "Your week: **green or red**?", "Comment below", "SUN 6 PM"))
    body = [line, "", f"📊 Nifty 50: {n['close']:,.2f} ({signed(n['week_change'])}, {signed(W)}% this week)", f"↕️ Week range: {n['week_low']:,.2f} – {n['week_high']:,.2f}",
            "🔎 Week's movers: " + " · ".join(f"{k} {signed(v['week_change_pct'])}%" for k, v in big_names(st, "week_change_pct", 4)), "", f"💡 {idea['title']}: {idea['text']}"]
    pub = publishing(title, "\n".join(body), [tag(f or name), "#WeeklyRecap"], q)
    return wrap("weekly", date_str, scenes, pub, [round(pts), round(swing)] + idea.get("numbers", [])), story["key"], vi, title


# ---------- week ahead ----------
def weekahead(date_str, snap):
    n = snap["markets"]["nifty"]
    d = datetime.strptime(date_str, "%Y-%m-%d").date()
    ev = cal.week_events(d + timedelta(days=1))
    sessions = ev["sessions"]
    idea = cal.idea_for(date_str)
    word = {1: "one session", 2: "two sessions", 3: "three sessions", 4: "four sessions", 5: "five sessions"}[max(1, sessions)]
    S = [{"key": "idea", "score": 2.0, "variants": [(idea["title"], idea["hook"], idea["headline"])]}]
    if ev["holidays"]:
        hd, hname = ev["holidays"][0]
        S.append({"key": "short_week", "score": 3.0, "variants": [
            (f"Market Shut on {hd.strftime('%A')}: Your Week Ahead", f"The market is shut on {hd.strftime('%A')}. Only {word} next week.", f"Only **{word}**"),
            (f"Only {sessions} Trading Days Next Week", f"Only {word} next week. Here's the calendar.", f"**{sessions} trading days**")]})
    if ev["big"]:
        bd, btext, bsay, _ = ev["big"][0]
        S.append({"key": "event", "score": 4.0, "variants": [(f"{btext}: The Week's Big Event", f"One event could move markets next week: {bsay}.", f"**{btext}**")]})
    if ev["monthly"]:
        S.append({"key": "monthly", "score": 2.6, "variants": [
            ("Monthly Expiry Week: What to Know", f"It's monthly expiry week, and it lands on {ev['monthly'].strftime('%A')}.", "**Monthly expiry** week")]})
    story, vi, (title, line, head) = choose(S, "weekahead", date_str)
    scenes = [hook(line, head, "NIFTY 50 · LAST CLOSE", "nifty", week=True)]
    rows, say = [], []
    for dt_, kind, text, spoken, detail in ev["rows"][:4]:
        day = dt_.strftime("%A")
        rows.append({"cue": day, "text": f"{dt_.strftime('%a')} {dt_.day} {dt_.strftime('%b')}: {text}", "detail": detail})
        say.append(f"{day}, {spoken}.")
    scenes.append({"type": "reasons", "narration": "On the calendar: " + " ".join(say) if say else "On the calendar: no major scheduled event, just a normal week of trading.",
                   "data": {"title": "Next week's **calendar**", "items": rows or [{"cue": "calendar", "text": "No major scheduled event", "detail": f"{sessions} normal trading sessions"}]}})
    scenes.append({"type": "chart", "narration": "On the chart, last week's high is the ceiling, and last week's low is the floor.", "data": {
        "title": "The **weekly** map", "close": "@nifty.close", "change": "@nifty.week_change", "changePct": "@nifty.week_change_pct", "bars": "@nifty.bars[-10:]",
        "levels": [{"price": "@nifty.week_high", "label": "LAST WEEK'S HIGH", "kind": "resistance", "cue": "ceiling"},
                   {"price": "@nifty.week_low", "label": "LAST WEEK'S LOW", "kind": "support", "cue": "floor", "labelBelow": True}]}})
    scenes.append({"type": "reasons", "narration": idea["say"], "data": {"title": "One idea, **made simple**", "items": idea["items"]}})
    q = "Will Nifty end next week higher?"
    first = cal.next_session(date_str)
    scenes.append(outro(f"{q} Comment yes or no, and follow for {first.strftime('%A')}'s update.", "Higher or lower **next week**?", "Comment yes or no",
                        f"{first.strftime('%a').upper()} 7:30 AM"))
    body = [line, ""] + [f"🗓️ {dt_.strftime('%a')} {dt_.day} {dt_.strftime('%b')}: {text}" for dt_, _, text, _, _ in ev["rows"]]
    body += [f"🔴 Last week's high: {n['week_high']:,.2f}", f"🟢 Last week's low: {n['week_low']:,.2f}", "", f"💡 {idea['title']}: {idea['text']}", "",
             "Scheduled events and observed levels only, not predictions."]
    pub = publishing(title, "\n".join(body), [idea["tag"], "#NiftyExpiry" if ev["expiry"] else "#WeekAhead"], q)
    return wrap("weekahead", date_str, scenes, pub, idea.get("numbers", [])), story["key"], vi, title


WRITERS = {"morning": morning, "closing": closing, "weekly": weekly, "weekahead": weekahead}


def fit(script, limit=98):
    """Too many words for 45 s: drop optional scenes, least important first."""
    count = lambda: sum(len(s["narration"].split()) for s in script["scenes"])  # noqa: E731
    order = {"closing": [3], "weekly": [3], "morning": [2], "weekahead": [2]}.get(script["video"]["id"], [])
    for i in order:
        if count() > limit and i < len(script["scenes"]) - 1:
            script["scenes"].pop(i)
    return script


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    date_str, slot = args[0], args[1]
    if slot not in WRITERS:
        print(f"no built-in writer for {slot}")
        return 1
    py = sys.executable
    keep = ["--keep-all"] if "--keep-all" in sys.argv else []
    dd = day_dir(date_str)
    if "--no-snapshot" not in sys.argv:
        r = subprocess.run([py, str(ROOT / "ENGINE" / "market_snapshot.py"), date_str, *keep], cwd=ROOT)
        if r.returncode:
            return r.returncode
    snap = json.loads((dd / "01_RESEARCH_VALIDATION" / "market_snapshot.json").read_text(encoding="utf-8"))
    stale = [w for w in snap.get("warnings", []) if w.startswith("STALE")]
    if stale:
        print("BLOCKED:", stale[0])
        return 2
    if slot == "closing" and snap["markets"]["nifty"]["date"] != date_str:
        print("BLOCKED: no Nifty session for", date_str)
        return 2
    script, key, variant, title = WRITERS[slot](date_str, snap)
    fit(script)
    out = dd / "V2" / "02_FINAL_SCRIPTS"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{slot}.json"
    path.write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Story: {key} (wording {variant + 1}) | {title}")
    for s in script["scenes"]:
        print(" -", s["narration"])
    if "--script-only" in sys.argv:
        return 0
    code = subprocess.run([py, str(ROOT / "ENGINE" / "produce.py"), date_str, slot, "--version=v2", "--no-render", *keep], cwd=ROOT).returncode
    if code == 0:
        remember(slot, date_str, key, variant, title)
    return code


if __name__ == "__main__":
    sys.exit(main())
