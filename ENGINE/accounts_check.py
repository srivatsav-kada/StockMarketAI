"""Checks that the posting logins still work, before the day's videos need them (cron, 5:40 AM and 3:40 PM IST).

    python ENGINE/accounts_check.py

YouTube: refreshes the saved login and reads the channel name. Instagram: reads the account's username with the
saved token. No secret is printed. Result in logs/accounts.json; the status page shows a failure as Critical, so an
expired login is fixed before a post fails. Exit code 1 if either login fails.
"""
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ENGINE"))
IST = timezone(timedelta(hours=5, minutes=30))
OUT = ROOT / "logs" / "accounts.json"


def env():
    e = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            e[k.strip()] = v.strip().strip('"')
    return e


def youtube():
    try:
        from social import youtube as yt
        me = yt.whoami()
        name = me.get("title") or me.get("snippet", {}).get("title") or "channel"
        return {"ok": True, "msg": f"YouTube login works ({name})"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "msg": f"YouTube login FAILED: {type(e).__name__}: {str(e)[:160]}. Sign in again: "
                                    "python ENGINE/publish.py youtube-auth (on the laptop), copy SECRETS/youtube_token.json"}


def instagram():
    e = env()
    if not e.get("IG_ACCESS_TOKEN") or not e.get("IG_USER_ID"):
        return {"ok": False, "msg": "Instagram token missing in .env"}
    base = f"https://{e.get('IG_GRAPH_HOST', 'graph.facebook.com')}/{e.get('IG_GRAPH_VERSION', 'v23.0')}"
    url = f"{base}/{e['IG_USER_ID']}?fields=username&access_token={e['IG_ACCESS_TOKEN']}"
    try:
        r = json.load(urllib.request.urlopen(url, timeout=30))
        return {"ok": True, "msg": f"Instagram login works (@{r.get('username', '?')})"}
    except urllib.error.HTTPError as err:
        try:
            m = json.loads(err.read()).get("error", {}).get("message", "")
        except Exception:  # noqa: BLE001
            m = ""
        m = m.replace(e["IG_ACCESS_TOKEN"], "***")
        return {"ok": False, "msg": f"Instagram login FAILED (HTTP {err.code}: {m[:160]}). Make a new long-lived token "
                                    "and put it in .env as IG_ACCESS_TOKEN"}
    except Exception as ex:  # noqa: BLE001  network: not a login problem, retried at the next check
        return {"ok": None, "msg": f"Instagram not reachable right now ({type(ex).__name__})"}


def main():
    res = {"time": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"), "youtube": youtube(), "instagram": instagram()}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1), encoding="utf-8")
    for k in ("youtube", "instagram"):
        print(res[k]["msg"])
    return 1 if any(res[k]["ok"] is False for k in ("youtube", "instagram")) else 0


if __name__ == "__main__":
    sys.exit(main())
