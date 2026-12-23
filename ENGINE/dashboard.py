"""Phone-friendly status page for the server's daily runs (no extra packages, standard library only).

  python ENGINE/dashboard.py [--port=8080]     serves http://<server-ip>:8080 (password protected)

Shows, for any day: each slot's state (scheduled / making / ready / posted / failed), links to the
posted videos, Claude's token usage (from logs/usage.jsonl, written by daily.py), and every message
from logs/<date>_<slot>.log sorted into tabs: Good, Failed, Critical (a video will not go out, or
the server is missing something it needs).

Usage tab: the Claude plan's 5-hour session and weekly (7-day) limits, the same numbers /usage
shows. A background thread asks Anthropic every 15 minutes using the Claude login saved on this
server (~/.claude/.credentials.json, read only, never refreshed or changed here; it renews itself
whenever Claude runs). This is not a model call, so it uses no tokens and no plan quota. Readings
are kept in logs/plan_usage.jsonl. The address is the one /usage uses and isn't documented, so if
it changes the tab shows "unavailable" and the rest of the page keeps working.

Login: any user name, password = DASHBOARD_PASSWORD in .env. Installed as a service by
deploy/install_dashboard.sh, which also creates the password.
"""
import base64
import hmac
import json
import re
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from daily import IST, LOCK, LOGS, ROOT, SLOTS, USAGE, is_trading_day, nse_holidays, paths, runs_on  # noqa: E402
from social.package import load_env  # noqa: E402

CRON_FILE = Path("/etc/cron.d/market-gossips")
LINE = re.compile(r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) IST\] (.*)$")
TITLES = {"morning": "Morning (overseas)", "closing": "Closing bell", "levels": "Levels",
          "weekly": "Week in review (Sat)", "weekahead": "Week ahead (Sun)"}
PLAN_LOG = LOGS / "plan_usage.jsonl"
CREDENTIALS = Path.home() / ".claude" / ".credentials.json"
PLAN_URL = "https://api.anthropic.com/api/oauth/usage"
PLAN_EVERY_S = 15 * 60
PLAN = {"error": "not checked yet"}  # last attempt's outcome, shown on the page


# ---------- Claude plan limits (5-hour session, weekly) ----------
def plan_fetch() -> dict:
    """One reading of the plan limits. Raises with a short reason if it can't be read."""
    try:
        o = json.loads(CREDENTIALS.read_text(encoding="utf-8")).get("claudeAiOauth") or {}
    except (OSError, json.JSONDecodeError):
        raise RuntimeError("no Claude login saved on the server")
    if not o.get("accessToken"):
        raise RuntimeError("no Claude login saved on the server")
    if o.get("expiresAt", 0) / 1000 < time.time() + 60:
        raise RuntimeError("Claude login is idle (it renews on the next Claude run)")
    req = urllib.request.Request(PLAN_URL, headers={"Authorization": f"Bearer {o['accessToken']}",
                                                    "anthropic-beta": "oauth-2025-04-20"})
    try:
        data = json.loads(urllib.request.urlopen(req, timeout=20).read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Anthropic answered HTTP {e.code}")
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        raise RuntimeError(f"could not reach Anthropic ({type(e).__name__})")
    win = lambda k: data.get(k) or {}  # noqa: E731
    if "utilization" not in win("five_hour") and "utilization" not in win("seven_day"):
        raise RuntimeError("usage format changed; tab unavailable")
    reading = {"time": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"), "plan": o.get("subscriptionType", "")}
    for key, name in (("five_hour", "session"), ("seven_day", "weekly"), ("seven_day_opus", "weekly_opus"),
                      ("seven_day_sonnet", "weekly_sonnet")):
        w = win(key)
        if w.get("utilization") is not None:
            reading[name] = {"pct": w.get("utilization_precise", w["utilization"]), "resets": w.get("resets_at")}
    return reading


def plan_loop():
    while True:
        try:
            r = plan_fetch()
            with PLAN_LOG.open("a", encoding="utf-8") as f:
                f.write(json.dumps(r) + "\n")
            PLAN.clear()
            PLAN.update(r)
        except Exception as e:  # the page must keep working whatever happens here
            PLAN.clear()
            PLAN.update(error=str(e), time=datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"))
        time.sleep(PLAN_EVERY_S)


def plan_history(days=7) -> list:
    if not PLAN_LOG.exists():
        return []
    since = (datetime.now(IST) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    out = []
    for line in PLAN_LOG.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("time", "") >= since:
            out.append(r)
    return out


def plan_state() -> dict:
    hist = plan_history()
    return {"last": hist[-1] if hist else None, "check": dict(PLAN), "history": hist, "every_min": PLAN_EVERY_S // 60}


def plan_messages(now) -> list:
    hist = plan_history(days=1)
    if not hist:
        return []
    r, out = hist[-1], []
    for key, label in (("session", "5-hour session"), ("weekly", "Weekly")):
        w = r.get(key)
        if not w:
            continue
        if w["pct"] >= 95:
            level = "critical"
        elif w["pct"] >= 80:
            level = "failed"
        else:
            continue
        out.append({"time": r["time"], "slot": "claude", "level": level,
                    "text": f"{'' if level == 'critical' else 'WARN '}{label} limit at {w['pct']:.0f}%: "
                            f"scheduled runs may be blocked until it resets"})
    return out


# ---------- schedule (read from deploy/crontab.txt so it never drifts) ----------
def schedule() -> dict:
    out = {s: {"make": [], "post": None} for s in SLOTS}
    for line in (ROOT / "deploy" / "crontab.txt").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^(\d+)\s+(\d+)\s.*daily\.py (make|post) (\w+)", line)
        if m and m.group(4) in out:
            hhmm = f"{int(m.group(2)):02d}:{int(m.group(1)):02d}"
            if m.group(3) == "make":
                out[m.group(4)]["make"].append(hhmm)
            elif out[m.group(4)]["post"] is None:  # the first post line is the publish time; later ones are catch-up retries
                out[m.group(4)]["post"] = hhmm
    for s in out.values():
        s["make"].sort()
    return out


# ---------- messages ----------
def classify(msg: str) -> str:
    m = msg.strip()
    if m.startswith(("POST FAILED", "NOT POSTED", "ERROR in")):
        return "critical"
    if m.startswith(("FAILED", "TIMEOUT", "WARN", "RESULT: FAILED")) or "WARN comment not posted" in m \
            or re.match(r"^(youtube|instagram): FAILED", m):
        return "failed"
    if m.startswith(("MADE:", "POSTED", "Already made", "RESULT: OK")) or re.match(r"^(youtube|instagram): POSTED", m):
        return "good"
    return "info"


def read_log(date_str: str, slot: str) -> tuple:
    """Returns (messages, last lines) for one slot's log."""
    path = LOGS / f"{date_str}_{slot}.log"
    if not path.exists():
        return [], []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    msgs, last_time = [], ""
    for line in lines:
        m = LINE.match(line)
        if m:
            last_time, text = m.group(1), m.group(2)
        else:
            text = line  # output copied from Claude / publish.py: keep only the lines that matter
            if classify(text) == "info":
                continue
        msgs.append({"time": last_time, "slot": slot, "text": text[:500], "level": classify(text)})
    return msgs, lines[-80:]


# ---------- slot state ----------
def slot_state(date_str, slot, sched, msgs, now) -> dict:
    p = paths(date_str, slot)
    today = date_str == now.strftime("%Y-%m-%d")
    past = date_str < now.strftime("%Y-%m-%d")
    hhmm = now.strftime("%H:%M")
    s = sched[slot]
    after = lambda t: past or (today and t is not None and hhmm >= t)  # noqa: E731
    posted = json.loads(p["posted"].read_text(encoding="utf-8")) if p["posted"].exists() else {}
    info = {"slot": slot, "title": TITLES[slot], "make": s["make"], "post": s["post"],
            "links": {k: v.get("url") for k, v in posted.items()},
            "posted_at": next((v.get("posted_at") for v in posted.values()), None),
            "video": p["video"].exists(), "status": "", "duration": "", "headline": ""}
    if p["md"].exists():
        md = p["md"].read_text(encoding="utf-8")
        info["headline"] = next((l[2:].strip() for l in md.splitlines() if l.startswith("# ")), "")
        st = re.search(r"^## Status\s*\n+(.+)$", md, re.M)
        info["status"] = st.group(1).strip() if st else ""
    if p["quality"].exists():
        d = re.search(r"## Duration\s*\n([\d.]+s)", p["quality"].read_text(encoding="utf-8"))
        info["duration"] = d.group(1) if d else ""
    last = msgs[-1]["text"] if msgs else ""
    making = LOCK.exists() and any(m["text"].startswith(("Claude:", "Built-in writer", "Rendering")) for m in msgs[-3:]) \
        and not any(m["level"] in ("good", "failed", "critical") for m in msgs[-1:])

    if not runs_on(date_str, slot):
        state, level, note = "No session", "info", "Not scheduled on this day"
    elif len(posted) >= 2:
        state, level, note = "Posted", "good", f"at {info['posted_at']}"
    elif posted:
        state, level, note = "Partly posted", "critical", f"only {', '.join(posted)}; check the log"
    elif info["video"] and after(s["post"]):
        state, level, note = "Not posted", "critical", f"video ready but the {s['post']} post did not go out"
    elif info["video"]:
        state, level, note = "Ready", "good", f"posts at {s['post']}"
    elif making:
        state, level, note = "Making…", "info", last[:120]
    elif any(m["level"] in ("failed", "critical") for m in msgs):
        if after(s["post"]) or (s["make"] and after(s["make"][-1]) and not making and _ran_after(msgs, s["make"][-1])):
            state, level, note = "Failed", "critical", "no video: every attempt failed"
        else:
            state, level, note = "Failed, retry pending", "failed", f"retry at {s['make'][-1]}"
    elif msgs and after(s["post"]):
        state, level, note = "No video", "critical", f"no video by the {s['post']} post time; last step: {last[:80]}"
    elif s["make"] and after(_plus(s["make"][0], 15)) and not msgs:
        state, level, note = "Did not run", "critical", f"nothing logged since the {s['make'][0]} start; is cron on?"
    elif not s["make"] or not after(s["make"][0]):
        state, level, note = "Scheduled", "info", f"make {s['make'][0] if s['make'] else '?'}, post {s['post']}"
    else:
        state, level, note = "Waiting", "info", last[:120] or "started"
    info.update(state=state, level=level, note=note)
    return info


def _plus(hhmm, minutes):
    t = datetime.strptime(hhmm, "%H:%M") + timedelta(minutes=minutes)
    return t.strftime("%H:%M")


def _ran_after(msgs, hhmm):
    return any(m["time"][11:16] >= hhmm for m in msgs if m["time"])


# ---------- health checks ----------
def health(now) -> list:
    env, out = load_env(), []
    add = lambda level, text: out.append({"time": now.strftime("%Y-%m-%d %H:%M:%S"), "slot": "server", "text": text, "level": level})  # noqa: E731
    if not CRON_FILE.exists():
        add("critical", "Schedule is OFF: /etc/cron.d/market-gossips is missing (run bash deploy/install_cron.sh)")
    if not (ROOT / "SECRETS" / "youtube_token.json").exists():
        add("critical", "YouTube login missing: SECRETS/youtube_token.json")
    if not env.get("IG_ACCESS_TOKEN") or not env.get("IG_USER_ID"):
        add("critical", "Instagram token missing in .env (IG_ACCESS_TOKEN / IG_USER_ID)")
    free_gb = shutil.disk_usage(ROOT).free / 1e9
    if free_gb < 3:
        add("critical", f"Disk almost full: {free_gb:.1f} GB free")
    elif free_gb < 6:
        add("failed", f"WARN disk getting full: {free_gb:.1f} GB free")
    if LOCK.exists() and time.time() - LOCK.stat().st_mtime > 2 * 3600:
        add("failed", "WARN a make lock is over 2 hours old (logs/.make.lock); a run may have crashed")
    yr = now.year + (now.month == 12)
    n_hol = sum(h.startswith(str(yr)) for h in nse_holidays())
    if yr >= 2027 and n_hol < 8:  # NSE usually closes on 13-16 weekdays a year
        add("failed", f"WARN NSE_HOLIDAYS has only {n_hol} dates for {yr} (market_snapshot.py): add the full list from the NSE circular")
    acc = ROOT / "logs" / "accounts.json"   # ENGINE/accounts_check.py, 5:40 AM and 3:40 PM
    if acc.exists():
        a = json.loads(acc.read_text(encoding="utf-8"))
        for k in ("youtube", "instagram"):
            r = a.get(k, {})
            if r.get("ok") is False:
                add("critical", r.get("msg", f"{k} login failed"))
        age_h = (now.replace(tzinfo=None) - datetime.strptime(a["time"], "%Y-%m-%d %H:%M:%S")).total_seconds() / 3600
        if age_h > 14:
            add("failed", f"WARN login check last ran {age_h:.0f} h ago (accounts_check.py in cron)")
    else:
        add("failed", "WARN login check has not run yet (ENGINE/accounts_check.py)")
    # Claude is optional since 21 Dec 2026: without it, ENGINE/autowrite.py writes the scripts
    if env.get("WRITER", "").strip().lower() == "builtin":
        add("good", "Scripts: built-in writer only (WRITER=builtin in .env)")
    elif PLAN.get("error") and PLAN["error"] != "not checked yet":
        add("good", f"Scripts: built-in writer takes over whenever Claude can't run (Claude: {PLAN['error']})")
    if not any(m["level"] != "good" for m in out):
        add("good", f"Server checks OK: schedule on, logins present, {free_gb:.0f} GB free")
    return out


# ---------- token usage ----------
def usage(date_str) -> dict:
    rows = []
    if USAGE.exists():
        for line in USAGE.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    tot = lambda r: r.get("input", 0) + r.get("output", 0) + r.get("cache_write", 0) + r.get("cache_read", 0)  # noqa: E731
    for r in rows:
        r["total"] = tot(r)
    d = datetime.strptime(date_str, "%Y-%m-%d")
    days = []
    for i in range(6, -1, -1):
        ds = (d - timedelta(days=i)).strftime("%Y-%m-%d")
        rs = [r for r in rows if r.get("date") == ds]
        days.append({"date": ds, "tokens": sum(r["total"] for r in rs), "output": sum(r.get("output", 0) for r in rs),
                     "cost": round(sum(r.get("cost_usd") or 0 for r in rs), 2), "runs": len(rs)})
    month = [r for r in rows if r.get("date", "").startswith(date_str[:7])]
    day_rows = [r for r in rows if r.get("date") == date_str]
    return {"runs": day_rows, "days": days,
            "day": {"tokens": sum(r["total"] for r in day_rows), "output": sum(r.get("output", 0) for r in day_rows),
                    "cost": round(sum(r.get("cost_usd") or 0 for r in day_rows), 2), "runs": len(day_rows)},
            "month": {"tokens": sum(r["total"] for r in month), "cost": round(sum(r.get("cost_usd") or 0 for r in month), 2),
                      "runs": len(month)}}


def build(date_str) -> dict:
    now = datetime.now(IST)
    sched = schedule()
    slots, messages, tails = [], [], {}
    for slot in SLOTS:
        if not runs_on(date_str, slot):
            continue
        msgs, tail = read_log(date_str, slot)
        if not sched[slot]["post"] and not msgs:
            continue  # paused slot (its cron lines are commented out) with nothing logged today
        tails[slot] = tail
        st = slot_state(date_str, slot, sched, msgs, now)
        slots.append(st)
        messages += msgs
        if st["level"] == "critical":
            messages.append({"time": now.strftime("%Y-%m-%d %H:%M:%S"), "slot": slot,
                             "text": f"{st['state']}: {st['note']}", "level": "critical"})
    if date_str == now.strftime("%Y-%m-%d"):
        messages += health(now) + plan_messages(now)
    messages = [m for _, m in sorted(enumerate(messages), key=lambda im: (im[1]["time"], im[0]), reverse=True)]
    dates = sorted({p.name[:10] for p in LOGS.glob("20??-??-??_*.log")} | {date_str, now.strftime("%Y-%m-%d")}, reverse=True)[:14]
    return {"date": date_str, "now": now.strftime("%Y-%m-%d %H:%M IST"), "trading": is_trading_day(date_str),
            "slots": slots, "messages": messages, "tails": tails, "usage": usage(date_str), "dates": dates,
            "plan": plan_state()}


# ---------- web ----------
class Handler(BaseHTTPRequestHandler):
    password = ""

    def log_message(self, *a):  # keep the service log quiet
        pass

    def _authed(self) -> bool:
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                pw = base64.b64decode(h[6:]).decode("utf-8", "replace").split(":", 1)[1]
            except (IndexError, ValueError):
                pw = ""
            if hmac.compare_digest(pw.encode(), self.password.encode()):
                return True
            time.sleep(1.5)  # slow down guessing
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Market Gossips"')
        self.end_headers()
        return False

    def _send(self, body: bytes, ctype: str):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._authed():
            return
        url = urlparse(self.path)
        if url.path == "/api/status":
            q = parse_qs(url.query).get("date", [""])[0]
            date_str = q if re.fullmatch(r"\d{4}-\d{2}-\d{2}", q) else datetime.now(IST).strftime("%Y-%m-%d")
            self._send(json.dumps(build(date_str)).encode(), "application/json")
        elif url.path == "/":
            self._send(PAGE.encode(), "text/html; charset=utf-8")
        else:
            self.send_error(404)


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Market Gossips · Status</title>
<style>
:root{--bg:#0f1115;--card:#181b22;--line:#262a33;--text:#e7e9ee;--dim:#8b93a3;
--good:#2fbf71;--fail:#f0a531;--crit:#f04d4d;--info:#5b8def}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--line);padding:12px 16px;display:flex;gap:10px;align-items:center;z-index:2}
header h1{font-size:17px;margin:0;flex:1}select,button{background:var(--card);color:var(--text);border:1px solid var(--line);border-radius:8px;padding:6px 8px;font-size:14px}
main{max-width:860px;margin:0 auto;padding:14px 14px 40px}
.sub{color:var(--dim);font-size:13px;margin:0 2px 12px}
h2{font-size:14px;text-transform:uppercase;letter-spacing:.06em;color:var(--dim);margin:22px 2px 8px}
.grid{display:grid;gap:10px;grid-template-columns:repeat(auto-fit,minmax(240px,1fr))}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;border-left:4px solid var(--info)}
.card.good{border-left-color:var(--good)}.card.failed{border-left-color:var(--fail)}.card.critical{border-left-color:var(--crit)}
.card .t{display:flex;justify-content:space-between;gap:8px;font-weight:600}
.pill{font-size:12px;font-weight:600;padding:2px 8px;border-radius:99px;background:#ffffff14;white-space:nowrap}
.good .pill{color:var(--good)}.failed .pill{color:var(--fail)}.critical .pill{color:var(--crit)}.info .pill{color:var(--info)}
.card .n{color:var(--dim);font-size:13px;margin-top:4px}.card .h{font-size:13px;margin-top:6px}
.card a{color:var(--info);margin-right:12px;font-size:13px}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 12px}
.stat b{display:block;font-size:20px}.stat span{color:var(--dim);font-size:12px}
.bars{display:flex;gap:6px;align-items:flex-end;height:90px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 10px 22px;margin-top:10px;position:relative}
.bar{flex:1;background:var(--info);border-radius:4px 4px 0 0;position:relative;min-height:2px}
.bar.sel{background:var(--good)}.bar i{position:absolute;bottom:-18px;left:50%;transform:translateX(-50%);font-style:normal;font-size:11px;color:var(--dim)}
table{width:100%;border-collapse:collapse;font-size:13px;margin-top:10px}td,th{padding:6px 4px;border-bottom:1px solid var(--line);text-align:left}th{color:var(--dim);font-weight:500}
.tabs{display:flex;gap:6px;overflow-x:auto;padding-bottom:2px}
.tab{flex:none;border-radius:99px;padding:6px 12px;cursor:pointer}
.tab.on{background:var(--text);color:var(--bg);border-color:var(--text)}
.tab .c{opacity:.7;margin-left:4px}
.msg{display:flex;gap:10px;padding:9px 2px;border-bottom:1px solid var(--line);font-size:13.5px}
.dot{flex:none;width:9px;height:9px;border-radius:50%;margin-top:6px;background:var(--info)}
.dot.good{background:var(--good)}.dot.failed{background:var(--fail)}.dot.critical{background:var(--crit)}
.msg .m{color:var(--dim);font-size:12px}.msg .x{word-break:break-word}
.empty{color:var(--dim);padding:14px 2px}
details{background:var(--card);border:1px solid var(--line);border-radius:10px;margin-top:8px}
.nav{display:flex;gap:8px;max-width:860px;margin:0 auto;padding:10px 14px 0}
.nav .tab{font-size:15px;padding:8px 18px}
.lim{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin-bottom:10px}
.lim .row{display:flex;justify-content:space-between;align-items:baseline}.lim b{font-size:24px}
.track{height:10px;border-radius:99px;background:#ffffff14;margin:8px 0 6px;overflow:hidden}
.fill{height:100%;border-radius:99px;background:var(--good)}
.fill.failed{background:var(--fail)}.fill.critical{background:var(--crit)}
.lim .r{color:var(--dim);font-size:13px}
.chart{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:8px}
.chart svg{width:100%;height:170px;display:block}
.legend{display:flex;gap:14px;font-size:12px;color:var(--dim);padding:4px 6px 0}
.legend i{display:inline-block;width:10px;height:3px;border-radius:2px;margin-right:5px;vertical-align:middle}
summary{padding:10px 12px;cursor:pointer}pre{margin:0;padding:10px 12px;overflow-x:auto;font-size:11.5px;color:#c9ced8;border-top:1px solid var(--line);white-space:pre-wrap;word-break:break-word}
</style></head><body>
<header><h1>Market Gossips</h1><select id="date"></select><button id="reload">↻</button></header>
<div class="nav"><button class="tab on" data-p="status">Status</button><button class="tab" data-p="usage">Usage</button></div>
<main>
<p class="sub" id="sub">Loading…</p>
<section id="p-status">
<h2>Today's videos</h2><div class="grid" id="slots"></div>
<h2>Messages</h2>
<div class="tabs" id="tabs"></div><div id="msgs"></div>
<h2>Logs</h2><div id="logs"></div>
</section>
<section id="p-usage" hidden>
<h2>Claude plan limits</h2>
<div id="limits"></div>
<h2>Last 7 days</h2>
<div class="chart"><svg id="hist" viewBox="0 0 600 170" preserveAspectRatio="none"></svg>
<div class="legend"><span><i style="background:var(--info)"></i>5-hour session</span><span><i style="background:var(--fail)"></i>Weekly</span></div></div>
<table id="daily"></table>
<h2>Claude token usage (scheduled runs)</h2>
<div class="stats" id="stats"></div><div class="bars" id="bars"></div>
<table id="runs"></table>
</section>
</main>
<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt=n=>n>=1e6?(n/1e6).toFixed(2)+"M":n>=1e3?(n/1e3).toFixed(1)+"k":String(n||0);
let tab="critical",data=null;
const TABS=[["critical","Critical"],["failed","Failed"],["good","Doing good"],["all","All"]];
async function load(){
  const d=$("date").value;
  const r=await fetch("api/status"+(d?"?date="+d:""),{cache:"no-store"});
  if(!r.ok){$("sub").textContent="Could not load ("+r.status+")";return}
  data=await r.json();render();
}
function render(){
  const D=data;
  $("date").innerHTML=D.dates.map(x=>`<option ${x==D.date?"selected":""}>${x}</option>`).join("");
  const crit=D.messages.filter(m=>m.level=="critical").length;
  $("sub").innerHTML=`${D.trading?"Trading day":"No session"} · updated ${esc(D.now)} · refreshes every minute`+(crit?` · <b style="color:var(--crit)">${crit} critical</b>`:"");
  $("slots").innerHTML=D.slots.map(s=>`<div class="card ${s.level}">
    <div class="t"><span>${esc(s.title)}</span><span class="pill">${esc(s.state)}</span></div>
    <div class="n">${esc(s.note)}</div>
    ${s.headline?`<div class="h">${esc(s.headline)}</div>`:""}
    <div class="n">make ${esc(s.make.join(" / "))} · post ${esc(s.post)}${s.duration?" · "+esc(s.duration):""}${s.status?" · "+esc(s.status):""}</div>
    ${Object.entries(s.links).map(([k,u])=>u?`<a href="${esc(u)}" target="_blank" rel="noopener">${esc(k)} ↗</a>`:"").join("")}
  </div>`).join("");
  if(!D.messages.some(m=>m.level==tab)&&tab=="critical"&&!crit) tab=D.messages.some(m=>m.level=="failed")?"failed":"good";
  $("tabs").innerHTML=TABS.map(([k,l])=>{const c=k=="all"?D.messages.length:D.messages.filter(m=>m.level==k).length;
    return `<button class="tab ${k==tab?"on":""}" data-k="${k}">${l}<span class="c">${c}</span></button>`}).join("");
  document.querySelectorAll(".tab").forEach(b=>b.onclick=()=>{tab=b.dataset.k;render()});
  const ms=D.messages.filter(m=>tab=="all"||m.level==tab);
  $("msgs").innerHTML=ms.length?ms.map(m=>`<div class="msg"><span class="dot ${m.level}"></span><div><div class="x">${esc(m.text)}</div>
    <div class="m">${esc(m.time.slice(11,16))} · ${esc(m.slot)}</div></div></div>`).join(""):`<div class="empty">Nothing here.</div>`;
  const U=D.usage;
  $("stats").innerHTML=`<div class="stat"><b>${fmt(U.day.tokens)}</b><span>tokens this day · ${U.day.runs} runs</span></div>
    <div class="stat"><b>${fmt(U.day.output)}</b><span>output tokens</span></div>
    <div class="stat"><b>$${U.month.cost.toFixed(2)}</b><span>${esc(D.date.slice(0,7))} · ${fmt(U.month.tokens)} tokens</span></div>`;
  const mx=Math.max(1,...U.days.map(x=>x.tokens));
  $("bars").innerHTML=U.days.map(x=>`<div class="bar ${x.date==D.date?"sel":""}" style="height:${Math.max(2,x.tokens/mx*100)}%" title="${x.date}: ${fmt(x.tokens)} tokens, $${x.cost}"><i>${x.date.slice(8)}</i></div>`).join("");
  $("runs").innerHTML=U.runs.length?`<tr><th>Time</th><th>Slot</th><th>Tokens</th><th>Turns</th><th>Min</th><th>$</th><th></th></tr>`+
    U.runs.map(r=>`<tr><td>${esc(r.time.slice(11,16))}</td><td>${esc(r.slot)}</td><td>${fmt(r.total)}</td><td>${r.turns??"-"}</td><td>${Math.round(r.seconds/60)}</td><td>${r.cost_usd!=null?r.cost_usd.toFixed(2):"-"}</td><td>${r.ok?"✓":"✗"}</td></tr>`).join("")
    :`<tr><td class="empty">No Claude runs recorded for this day.</td></tr>`;
  renderPlan(D.plan);
  $("logs").innerHTML=Object.entries(D.tails).map(([k,l])=>`<details><summary>${esc(k)} · last ${l.length} lines</summary><pre>${esc(l.join("\n")||"(no log)")}</pre></details>`).join("");
}
document.querySelectorAll(".nav .tab").forEach(b=>b.onclick=()=>{
  document.querySelectorAll(".nav .tab").forEach(x=>x.classList.toggle("on",x==b));
  $("p-status").hidden=b.dataset.p!="status";$("p-usage").hidden=b.dataset.p!="usage";
  if(b.dataset.p=="usage")$("date").style.visibility="hidden";else $("date").style.visibility="";});
const lv=p=>p>=95?"critical":p>=80?"failed":"";
function resetTxt(iso){if(!iso)return"";const d=new Date(Math.round(new Date(iso).getTime()/6e4)*6e4),n=new Date();
  const t=d.toLocaleTimeString("en-IN",{timeZone:"Asia/Kolkata",hour:"numeric",minute:"2-digit"}).toUpperCase();
  const day=x=>x.toLocaleDateString("en-IN",{timeZone:"Asia/Kolkata"});
  if(day(d)==day(n))return"Resets at "+t;
  return"Resets "+d.toLocaleDateString("en-US",{timeZone:"Asia/Kolkata",weekday:"short",month:"short",day:"numeric"})+" at "+t}
function renderPlan(P){
  const L=P.last,C=P.check;
  let h="";
  if(!L){h=`<div class="empty">No reading yet${C&&C.error?": "+esc(C.error):""}.</div>`}
  else{
    for(const [k,name] of [["session","Session (5hr)"],["weekly","Weekly (7 day)"],["weekly_opus","Weekly · Opus"],["weekly_sonnet","Weekly · Sonnet"]]){
      const w=L[k];if(!w)continue;const pct=Math.round(w.pct);
      h+=`<div class="lim"><div class="row"><span>${name}</span><b>${pct}%</b></div>
        <div class="track"><div class="fill ${lv(w.pct)}" style="width:${Math.min(100,Math.max(1,w.pct))}%"></div></div>
        <div class="r">${esc(resetTxt(w.resets))}</div></div>`}
    const old=C&&C.error?` · latest check: ${esc(C.error)}`:"";
    h+=`<p class="sub">Plan: ${esc(L.plan||"?")} · reading from ${esc(L.time.slice(0,16))} IST · checked every ${P.every_min} min, uses no tokens${old}</p>`}
  $("limits").innerHTML=h;
  // 7-day chart
  const H=P.history,W=600,Hh=170,pad=18,t0=Date.now()-7*864e5;
  const x=t=>pad+(t-t0)/(7*864e5)*(W-2*pad),y=p=>Hh-pad-(Math.min(100,p)/100)*(Hh-2*pad);
  const ts=r=>new Date(r.time.replace(" ","T")+"+05:30").getTime();
  const path=k=>{const pts=H.filter(r=>r[k]).map(r=>`${x(ts(r)).toFixed(1)},${y(r[k].pct).toFixed(1)}`);return pts.length?"M"+pts.join("L"):""};
  let g="";for(const p of [0,50,80,100])g+=`<line x1="${pad}" x2="${W-pad}" y1="${y(p)}" y2="${y(p)}" stroke="#262a33" ${p==80?'stroke-dasharray="4 4"':""}/><text x="2" y="${y(p)+4}" fill="#8b93a3" font-size="10">${p}</text>`;
  for(let i=0;i<=7;i++){const d=new Date(t0+i*864e5);g+=`<text x="${x(t0+i*864e5)}" y="${Hh-3}" fill="#8b93a3" font-size="10" text-anchor="middle">${d.toLocaleDateString("en-IN",{timeZone:"Asia/Kolkata",day:"numeric"})}</text>`}
  $("hist").innerHTML=g+`<path d="${path("session")}" fill="none" stroke="#5b8def" stroke-width="2" vector-effect="non-scaling-stroke"/>
    <path d="${path("weekly")}" fill="none" stroke="#f0a531" stroke-width="2" vector-effect="non-scaling-stroke"/>`+
    (H.length?"":`<text x="300" y="85" fill="#8b93a3" font-size="13" text-anchor="middle">History builds up from now on</text>`);
  // per-day summary
  const days={};for(const r of H){const d=r.time.slice(0,10);const o=days[d]||(days[d]={s:0,w:0,n:0});
    if(r.session)o.s=Math.max(o.s,r.session.pct);if(r.weekly)o.w=Math.max(o.w,r.weekly.pct);o.n++}
  const ks=Object.keys(days).sort().reverse();
  $("daily").innerHTML=ks.length?`<tr><th>Day</th><th>Peak 5-hour</th><th>Peak weekly</th><th>Readings</th></tr>`+
    ks.map(d=>`<tr><td>${d}</td><td>${Math.round(days[d].s)}%</td><td>${Math.round(days[d].w)}%</td><td>${days[d].n}</td></tr>`).join(""):"";
}
$("date").onchange=load;$("reload").onclick=load;
load();setInterval(()=>{if(!document.hidden)load()},60000);
</script></body></html>"""


def main():
    port = int(next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--port=")), load_env().get("DASHBOARD_PORT", "8080")))
    Handler.password = load_env().get("DASHBOARD_PASSWORD", "")
    if len(Handler.password) < 8:
        sys.exit("Set DASHBOARD_PASSWORD (8+ characters) in .env first (deploy/install_dashboard.sh creates one).")
    threading.Thread(target=plan_loop, daemon=True).start()
    print(f"Dashboard on http://0.0.0.0:{port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
