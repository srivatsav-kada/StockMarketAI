"""Unattended daily runs on the server (called by cron, see deploy/crontab.txt).

  python ENGINE/daily.py make <slot> [--date=YYYY-MM-DD] [--force]   Claude makes the video, then it is rendered
  python ENGINE/daily.py post <slot> [--date=YYYY-MM-DD] [--force]   posts it to YouTube + Instagram
  python ENGINE/daily.py status [--date=YYYY-MM-DD]                  what exists / what was posted today

Slots: morning (overnight cues), closing (post-market), levels (next session) on trading days;
weekly (Saturday: the week in review) and weekahead (Sunday: what to watch next week).
The date defaults to today in IST. Weekday slots skip weekends and NSE holidays; weekend slots
run only on their own day (use --force to run anyway).

Owner's decision (4 Dec 2026): videos post automatically at the scheduled time with no human
approval, HOLD/PREVIEW statuses included. Claude never posts: it only writes and checks the script
(it is denied publish.py); posting is this script's `post` step, run by cron at the exact time.

Every run appends to logs/<date>_<slot>.log.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ENGINE"))
from social.package import day_dir, load_env  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
WEEKDAY_SLOTS = ("morning", "closing", "levels")
WEEKEND_SLOTS = {"weekly": 5, "weekahead": 6}  # slot -> weekday it runs on (Sat=5, Sun=6)
SLOTS = WEEKDAY_SLOTS + tuple(WEEKEND_SLOTS)
LOGS = ROOT / "logs"
LOCK = LOGS / ".make.lock"
WIN = sys.platform == "win32"
CLAUDE_TIMEOUT_S = 25 * 60  # longest real run so far is ~7 min; leaves time for the built-in writer
RENDER_TIMEOUT_S = 30 * 60
CLAUDE_TOOLS = "Bash Read Write Edit Glob Grep WebSearch WebFetch"
CLAUDE_DENY = "Bash(*publish.py*)"  # posting belongs to the scheduled `post` step only


# ---------- helpers ----------
def nse_holidays() -> set:
    """NSE_HOLIDAYS from market_snapshot.py, read as text so this file doesn't need yfinance."""
    src = (ROOT / "ENGINE" / "market_snapshot.py").read_text(encoding="utf-8")
    block = src.split("NSE_HOLIDAYS = {", 1)[1].split("}", 1)[0]
    return {line.split('"')[1] for line in block.splitlines() if line.strip().startswith('"')}


def is_trading_day(date_str: str) -> bool:
    return datetime.strptime(date_str, "%Y-%m-%d").weekday() < 5 and date_str not in nse_holidays()


def runs_on(date_str: str, slot: str) -> bool:
    """Weekday slots on trading days; each weekend slot only on its own weekday."""
    if slot in WEEKEND_SLOTS:
        return datetime.strptime(date_str, "%Y-%m-%d").weekday() == WEEKEND_SLOTS[slot]
    return is_trading_day(date_str)


class Log:
    def __init__(self, date_str, slot):
        LOGS.mkdir(exist_ok=True)
        self.path = LOGS / f"{date_str}_{slot}.log"

    def __call__(self, msg):
        line = f"[{datetime.now(IST):%Y-%m-%d %H:%M:%S} IST] {msg}"
        print(line, flush=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")


def run(cmd, log, cwd=ROOT, timeout=None, env=None):
    """Runs a command, copies its output into the log, returns the exit code."""
    log("$ " + " ".join(str(c) for c in cmd[:3]) + (" ..." if len(cmd) > 3 else ""))
    try:
        p = subprocess.run(cmd, cwd=cwd, timeout=timeout, env=env, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", shell=WIN and cmd[0] == "npx")
    except subprocess.TimeoutExpired:
        log(f"TIMEOUT after {timeout // 60} min")
        return 124
    out = (p.stdout or "") + (p.stderr or "")
    with log.path.open("a", encoding="utf-8") as f:
        f.write(out if out.endswith("\n") or not out else out + "\n")
    return p.returncode


USAGE = LOGS / "usage.jsonl"


def run_claude(cmd, log, date_str, slot, env) -> int:
    """Runs headless Claude with JSON output: writes its final message to the log and appends one
    line of token usage to logs/usage.jsonl (read by the dashboard, ENGINE/dashboard.py)."""
    log("$ claude -p ...")
    started = time.time()
    try:
        p = subprocess.run(cmd, cwd=ROOT, timeout=CLAUDE_TIMEOUT_S, env=env, capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        code, out, err = p.returncode, p.stdout or "", p.stderr or ""
    except subprocess.TimeoutExpired:
        code, out, err = 124, "", ""
        log(f"TIMEOUT after {CLAUDE_TIMEOUT_S // 60} min")
    try:
        data = json.loads(out.strip().splitlines()[-1]) if out.strip() else {}
    except (json.JSONDecodeError, IndexError):
        data = {}
    with log.path.open("a", encoding="utf-8") as f:
        text = data.get("result") if data else out
        if text:
            f.write(text if text.endswith("\n") else text + "\n")
        if err:
            f.write(err if err.endswith("\n") else err + "\n")
    u = data.get("usage") or {}
    record = {
        "time": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"), "date": date_str, "slot": slot,
        "exit": code, "ok": code == 0 and not data.get("is_error", False), "subtype": data.get("subtype"),
        "turns": data.get("num_turns"), "seconds": round(time.time() - started),
        "cost_usd": data.get("total_cost_usd"),
        "input": u.get("input_tokens", 0), "output": u.get("output_tokens", 0),
        "cache_write": u.get("cache_creation_input_tokens", 0), "cache_read": u.get("cache_read_input_tokens", 0),
        "models": sorted((data.get("modelUsage") or {}).keys()),
    }
    with USAGE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    total = record["input"] + record["output"] + record["cache_write"] + record["cache_read"]
    log(f"Claude usage: {total:,} tokens ({record['output']:,} output), {record['turns']} turns, "
        f"cost {record['cost_usd'] if record['cost_usd'] is not None else '?'} USD")
    return 1 if code == 0 and data.get("is_error") else code


def claude_bin() -> str:
    found = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude")
    if not Path(found).exists() and not shutil.which(found):
        raise FileNotFoundError("Claude Code CLI not found (install it, or add ~/.local/bin to PATH)")
    return found


class make_lock:
    """One make at a time: two renders at once collide in Remotion and starve the 2-vCPU server."""
    def __init__(self, log, wait_s=50 * 60):
        self.log, self.wait_s = log, wait_s

    def __enter__(self):
        LOGS.mkdir(exist_ok=True)
        deadline = time.time() + self.wait_s
        while True:
            try:
                fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return self
            except FileExistsError:
                if time.time() - LOCK.stat().st_mtime > 2 * 3600:  # left behind by a crash
                    LOCK.unlink(missing_ok=True)
                    continue
                if time.time() > deadline:
                    raise TimeoutError("another make is still running after 50 min")
                time.sleep(30)

    def __exit__(self, *exc):
        LOCK.unlink(missing_ok=True)


def paths(date_str, slot):
    base = day_dir(date_str) / "V2"
    return {
        "script": base / "02_FINAL_SCRIPTS" / f"{slot}.json",
        "props": base / "03_STORYBOARD" / f"{slot}_v2.props.json",
        "quality": base / "09_QUALITY_REPORT" / f"{slot}_v2_quality.md",
        "md": base / "10_PUBLISHING" / f"{slot}_v2.md",
        "video": base / "08_RENDERED_VIDEOS" / f"{slot}_v2.mp4",
        "posted": base / "10_PUBLISHING" / f"{slot}_v2_posted.json",
    }


# ---------- steps ----------
def script_problem(p) -> str:
    """Why this script can't be rendered, or '' if it's ready."""
    missing = [k for k in ("script", "props", "quality", "md") if not p[k].exists()]
    if missing:
        return f"these are missing: {', '.join(missing)}"
    if "FAIL" in p["quality"].read_text(encoding="utf-8").split("## Number check", 1)[-1]:
        return f"quality report has a FAIL: {p['quality']}"
    return ""


def clear_checks(p):
    """Remove an earlier attempt's outputs, so a failed writer can't pass on the old files."""
    for k in ("props", "quality", "md"):
        p[k].unlink(missing_ok=True)


def claude_script(date_str, slot, log, p) -> bool:
    env = {**load_env(), "CLAUDE_CODE_ENTRYPOINT": "daily-cron"}
    prompt = f"/produce {slot} {date_str} unattended"
    log(f"Claude: {prompt}")
    try:
        code = run_claude([claude_bin(), "-p", prompt, "--allowedTools", CLAUDE_TOOLS, "--disallowedTools", CLAUDE_DENY,
                           "--permission-mode", "acceptEdits", "--max-turns", "120", "--output-format", "json"],
                          log, date_str, slot, env)
    except Exception as e:  # CLI missing, not executable...
        log(f"WARN: Claude could not start ({e})")
        return False
    why = f"exit code {code}" if code else script_problem(p)
    if why:
        log(f"WARN: Claude unavailable or unfinished ({why})")
    return not why


def builtin_script(date_str, slot, log, p) -> bool:
    log("Built-in writer: making the script from market data (no Claude)")
    code = run([sys.executable, str(ROOT / "ENGINE" / "autowrite.py"), date_str, slot], log, timeout=20 * 60)
    why = f"exit code {code}" if code else script_problem(p)
    if why:
        log(f"FAILED: built-in writer ({why})")
    return not why


def make(date_str, slot, log, force=False) -> int:
    """Claude writes the script when it's available; otherwise the built-in writer does (owner, 21 Dec 2026).
    WRITER=builtin in .env skips Claude completely."""
    p = paths(date_str, slot)
    if p["video"].exists() and not force:
        log(f"Already made: {p['video']} (use --force to remake)")
        return 0
    with make_lock(log):
        if p["video"].exists() and not force:  # another run made it while this one waited
            log(f"Already made: {p['video']}")
            return 0
        clear_checks(p)
        ok = False
        if load_env().get("WRITER", "").strip().lower() != "builtin":
            ok = claude_script(date_str, slot, log, p)
        if not ok:
            clear_checks(p)
            ok = builtin_script(date_str, slot, log, p)
        if not ok:
            return 1
        p["video"].parent.mkdir(parents=True, exist_ok=True)
        log("Rendering")
        code = run(["npx", "remotion", "render", "src/index.ts", "Short", str(p["video"]), f"--props={p['props']}",
                    "--codec=h264", "--crf=18", "--concurrency=2"],
                   log, cwd=ROOT / "VIDEO_ENGINE", timeout=RENDER_TIMEOUT_S)
        if code != 0 or not p["video"].exists() or p["video"].stat().st_size < 500_000:
            log(f"FAILED: render exit code {code}")
            p["video"].unlink(missing_ok=True)
            return 1
        log(f"MADE: {p['video']} ({p['video'].stat().st_size / 1e6:.1f} MB)")
        return 0


def post(date_str, slot, log) -> int:
    p = paths(date_str, slot)
    if not p["video"].exists():
        log("NOT POSTED: no rendered video (check this log for the make step)")
        return 1
    code = run([sys.executable, str(ROOT / "ENGINE" / "publish.py"), date_str, slot, "--approve", "--override-status"],
               log, timeout=30 * 60)
    log("POSTED" if code == 0 else f"POST FAILED (exit {code}); see above")
    return code


def status(date_str):
    print(f"{date_str} ({'trading day' if is_trading_day(date_str) else 'no session'})")
    for slot in SLOTS:
        if not runs_on(date_str, slot):
            continue
        p = paths(date_str, slot)
        posted = json.loads(p["posted"].read_text(encoding="utf-8")) if p["posted"].exists() else {}
        where = ", ".join(f"{k} {v.get('url')}" for k, v in posted.items()) or "not posted"
        print(f"  {slot:<8} video {'yes' if p['video'].exists() else 'no ':<3} | {where}")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    date_str = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--date=")), datetime.now(IST).strftime("%Y-%m-%d"))
    force = "--force" in sys.argv
    if args[:1] == ["status"]:
        status(date_str)
        return 0
    if len(args) < 2 or args[0] not in ("make", "post") or args[1] not in SLOTS:
        print(__doc__)
        return 1
    step, slot = args
    log = Log(date_str, slot)
    if not runs_on(date_str, slot) and not force:
        log(f"SKIP {step}: {slot} does not run on {date_str}")
        return 0
    try:
        return make(date_str, slot, log, force) if step == "make" else post(date_str, slot, log)
    except Exception as e:  # cron has no screen: make sure the reason lands in the log
        log(f"ERROR in {step}: {type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
