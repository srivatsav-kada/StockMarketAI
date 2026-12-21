"""Indian market calendar + the explainer bank, for the built-in writer (autowrite.py) and the date check.

Rules used: Nifty weekly options expire on Tuesday; the last Tuesday of the month is the monthly expiry (the only
Bank Nifty expiry); an expiry on a holiday moves to the previous trading day. Holidays come from NSE_HOLIDAYS in
market_snapshot.py. BIG_EVENTS holds only dates confirmed by the institution itself.
"""
import re
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# date in India -> (on-screen text, spoken, source)
BIG_EVENTS = {
    "2027-01-28": ("US Fed decision reaction", "markets react to the US Fed decision", "Fed meets 26-27 Jan; the decision lands after midnight IST"),
    "2027-02-05": ("RBI rate decision", "the RBI rate decision", "RBI policy meeting 3-5 Feb"),
}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
DAYS = "Mon Tue Wed Thu Fri Sat Sun".split()


def holidays() -> dict:
    """{date: name} from NSE_HOLIDAYS (read as text, so no yfinance import)."""
    src = (ROOT / "ENGINE" / "market_snapshot.py").read_text(encoding="utf-8")
    block = src.split("NSE_HOLIDAYS = {", 1)[1].split("\n}", 1)[0]
    out = {}
    for m in re.finditer(r'"(\d{4}-\d{2}-\d{2})",?\s*(?:#\s*([^(\n]+))?', block):
        out[date.fromisoformat(m.group(1))] = (m.group(2) or "market holiday").strip()
    return out


def is_session(d: date) -> bool:
    return d.weekday() < 5 and d not in holidays()


def next_session(date_str: str) -> date:
    d = date.fromisoformat(date_str) + timedelta(days=1)
    while not is_session(d):
        d += timedelta(days=1)
    return d


def _tuesday_expiry(tue: date) -> date:
    d = tue
    while not is_session(d):
        d -= timedelta(days=1)
    return d


def expiry_on(d: date):
    """'weekly' / 'monthly' if Nifty options expire on d, else None."""
    for k in range(0, 5):
        tue = d + timedelta(days=k)
        if tue.weekday() == 1 and _tuesday_expiry(tue) == d:
            return "monthly" if (tue + timedelta(days=7)).month != tue.month else "weekly"
    return None


def week_events(monday: date) -> dict:
    """Everything scheduled Mon-Fri of that week. rows = (date, kind, on-screen, spoken, detail) in date order."""
    days = [monday + timedelta(days=i) for i in range(5)]
    hol = holidays()
    rows, big, expiry, monthly = [], [], None, None
    for d in days:
        if d in hol:
            rows.append((d, "holiday", "market holiday", f"the market is shut for {hol[d]}", f"NSE and BSE closed: {hol[d]}"))
            continue
        x = expiry_on(d)
        if x:
            expiry = d
            monthly = d if x == "monthly" else monthly
            rows.append((d, "expiry", f"{x} options expiry", f"Nifty {x} expiry",
                         "Nifty and Bank Nifty monthly contracts" if x == "monthly" else "Nifty weekly contracts"))
        e = BIG_EVENTS.get(d.isoformat())
        if e:
            rows.append((d, "event", e[0], e[1], e[2]))
            big.append((d, e[0], e[1], e[2]))
    return {"rows": rows, "holidays": [(d, hol[d]) for d in days if d in hol], "sessions": sum(is_session(d) for d in days),
            "expiry": expiry, "monthly": monthly, "big": big}


DATE_RE = re.compile(r"\b(Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*\.?,?\s*(?:·\s*)?(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*", re.I)


def wrong_weekdays(text: str, near: str) -> list:
    """Dates written with the wrong weekday, e.g. "Thu 25 Dec" in 2026 (it is a Friday). near = production date."""
    base, bad = date.fromisoformat(near), []
    for m in DATE_RE.finditer(text):
        day, dd, mon = m.group(1).title(), int(m.group(2)), MONTHS.index(m.group(3).title()) + 1
        opts = []
        for y in (base.year - 1, base.year, base.year + 1):
            try:
                opts.append(date(y, mon, dd))
            except ValueError:
                pass
        if not opts:
            bad.append(f"'{m.group(0)}' is not a real date")
            continue
        d = min(opts, key=lambda x: abs((x - base).days))
        if DAYS[d.weekday()] != day:
            bad.append(f"'{m.group(0)}' is wrong: {d.isoformat()} is a {d.strftime('%A')}")
    return bad


# ---------- one idea, made simple (evergreen, no advice) ----------
def _i(title, hook, headline, say, items, tag, text, numbers=()):
    return {"title": title, "hook": hook, "headline": headline, "say": say, "tag": tag, "text": text, "numbers": list(numbers),
            "items": [{"cue": c, "text": t, "detail": d} for c, t, d in items]}


IDEAS = [
    _i("What F&O Expiry Really Means", "Why do markets go wild on expiry day?", "Why **expiry day** swings",
       "Every option has a last day, called expiry. Traders close their positions that day, so prices can jump quickly.",
       [("expiry", "Expiry = a contract's last day", "After it, the option no longer exists"), ("close", "Everyone exits together", "That rush can make prices jump")], "#OptionsTrading",
       "every option contract has a last day; positions close that day, so prices can move quickly."),
    _i("SIP vs Lump Sum, Explained Simply", "Invest all at once, or a little every month?", "**SIP** or lump sum?",
       "A SIP invests a fixed amount every month. You buy more units when prices fall, and fewer when they rise.",
       [("fixed", "Same amount every month", "No need to guess the right day"), ("more", "Buys more when prices fall", "This averages out your cost")], "#SIP",
       "a SIP invests a fixed amount regularly, so you buy more units when prices are low and fewer when they are high."),
    _i("Why Foreign Investors Move Nifty", "Why does Nifty care what foreigners do?", "The **FII** effect",
       "Foreign funds own a large part of India's biggest companies. When they sell in bulk, those heavy stocks pull the index down.",
       [("Foreign", "They hold the heavyweights", "Large banks and large companies"), ("sell", "Bulk selling moves the index", "Heavy stocks carry more weight")], "#FII",
       "foreign funds hold large stakes in index heavyweights, so their bulk buying or selling moves the index."),
    _i("How IPO Allotment Works", "Applied for an IPO and got nothing? Here's why.", "Why you **missed** the IPO",
       "When an IPO gets more small applications than lots, winners are picked by a computer draw. Bidding for more lots does not help much.",
       [("computer", "It's a computerised draw", "When retail demand is above supply"), ("lots", "One lot each, for as many as possible", "Extra retail lots rarely help")], "#IPO",
       "when the retail part is oversubscribed, a computerised draw decides who gets a minimum lot."),
    _i("What a Strong Dollar Does to IT Stocks", "Can a weak rupee be good news?", "A weak rupee's **winners**",
       "Indian IT companies earn in dollars and pay salaries in rupees. When the dollar rises, each dollar brings home more rupees.",
       [("earn", "Earn in dollars", "Most clients are in the US and Europe"), ("pay", "Pay costs in rupees", "A stronger dollar can lift margins")], "#ITStocks",
       "IT exporters earn dollars and spend rupees, so a stronger dollar can support their margins."),
    _i("What Is India VIX?", "There's a number that measures fear.", "The **fear** gauge",
       "India VIX shows how much movement traders expect in the next month. High means nervous. Low means calm.",
       [("movement", "Expected movement, not direction", "Built from Nifty option prices"), ("nervous", "High = nervous, low = calm", "It often jumps before big events")], "#IndiaVIX",
       "India VIX estimates the movement traders expect over the next 30 days. It says nothing about direction."),
    _i("What Is a Stop-Loss?", "The smallest habit that saves traders?", "What is a **stop-loss**?",
       "A stop-loss is an exit price you decide before you enter. If the price reaches it, the trade closes and the loss stays limited.",
       [("before", "Decided before you enter", "Not in the middle of a fall"), ("limited", "Keeps one loss small", "Fast gaps can still skip past it")], "#StockMarketBasics",
       "a stop-loss is an exit price chosen in advance to limit a loss; in fast markets the actual exit can be worse."),
    _i("P/E Ratio in 20 Seconds", "Is a cheap share really cheap?", "Price is not **value**",
       "Don't judge a share by its price. The P/E ratio shows how many rupees you pay for one rupee of yearly profit.",
       [("price", "Share price alone says little", "A low price can still be expensive"), ("profit", "P/E = price ÷ yearly profit per share", "Compare it within the same industry")], "#PERatio",
       "the P/E ratio compares a share's price with its yearly profit per share. Compare it within one industry."),
    _i("Why Oil Prices Hit Your Wallet", "Why does India watch oil so closely?", "**Oil** and your wallet",
       "India buys most of its oil from abroad, in dollars. Costly oil can push up transport costs, prices, and pressure the rupee.",
       [("abroad", "Most oil is imported", "And paid for in dollars"), ("transport", "Costly oil spreads everywhere", "Transport, prices and the rupee")], "#CrudeOil",
       "India imports most of its crude in dollars, so costly oil can raise prices and pressure the rupee."),
    _i("Repo Rate: Why Your EMI Changes", "Why did your loan EMI change?", "The rate behind your **EMI**",
       "The repo rate is what banks pay to borrow from the RBI. When it moves, many floating loan rates move with it.",
       [("repo", "Repo = the RBI's lending rate", "Reviewed about every two months"), ("floating", "Floating loans follow it", "Fixed-rate loans don't change")], "#RepoRate",
       "the repo rate is the RBI's lending rate to banks; many floating-rate loans are linked to it."),
    _i("Dividend: Free Money or Not?", "Is a dividend really free money?", "Dividend: **free money**?",
       "A dividend is a share of profit paid to shareholders. But on the ex-date, the share price usually drops by about the same amount.",
       [("profit", "A share of company profit", "Paid per share you hold"), ("ex-date", "Price adjusts on the ex-date", "So it isn't free money")], "#Dividend",
       "dividends pay out company profit, and the share price usually adjusts down on the ex-dividend date."),
    _i("What Is Market Cap?", "Which company is actually bigger?", "Bigger price, **bigger company**?",
       "A higher share price doesn't mean a bigger company. Multiply the price by the number of shares. That's market cap.",
       [("higher", "Share price can mislead", "Companies have different share counts"), ("Multiply", "Price × number of shares", "That is the company's market value")], "#MarketCap",
       "market cap is share price times number of shares; it is how companies are ranked by size."),
    _i("Why Nifty Can Rise When Your Stocks Fall", "Nifty is green, but your stocks are red?", "Index up, you **down**?",
       "Nifty gives more weight to bigger companies. A few heavy stocks can lift the index, even while most others fall.",
       [("weight", "Big companies count more", "Weighted by free-float market value"), ("few", "A few can lift the index", "Even if most stocks fall")], "#Investing",
       "Nifty is weighted by free-float market value, so a few giants can lift it while most stocks fall."),
    _i("Upper and Lower Circuits, Explained", "Why can't you sell a crashing stock?", "Stuck in a **circuit**",
       "Many stocks have a daily limit called a circuit. At the lower circuit there are almost no buyers, so sellers can get stuck.",
       [("limit", "A daily price limit", "Set by the exchange for each stock"), ("stuck", "Lower circuit = few buyers", "You may not be able to exit")], "#StockMarketBasics",
       "circuit limits cap how far many stocks can move in a day; at a lower circuit, sellers may find no buyers."),
    _i("What Is an Index Fund?", "Can you buy all of Nifty at once?", "All of Nifty, **in one**",
       "An index fund simply copies an index like Nifty. No star manager, usually lower fees, and it moves with the market, up or down.",
       [("copies", "Copies the index", "Same companies, similar weights"), ("fees", "Usually lower fees", "It still falls when the market falls")], "#IndexFund",
       "an index fund copies an index at usually low cost. Its value rises and falls with the market."),
    _i("Bonus Share vs Stock Split", "More shares, same money?", "**Bonus** or split?",
       "After a bonus or a split you hold more shares, but each is worth less. Your total value stays about the same that day.",
       [("more", "You hold more shares", "Bonus or split, both add shares"), ("less", "Each one is worth less", "Total value stays about the same")], "#BonusShares",
       "a bonus issue or a split raises the number of shares and lowers the price per share; total value is about unchanged."),
]


def idea_for(date_str: str, offset: int = 0) -> dict:
    """One idea per week; the Saturday video uses offset so it never matches the Sunday one."""
    wk = date.fromisoformat(date_str).toordinal() // 7
    return IDEAS[(wk + offset) % len(IDEAS)]
