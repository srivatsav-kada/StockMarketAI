"""YouTube watch-time report: how long viewers watch each Short and where they leave.

  python ENGINE/yt_analytics.py                 every video since the channel started
  python ENGINE/yt_analytics.py --since=2026-12-14

Needs the Analytics permission (owner, 20 Dec 2026): run `python ENGINE/publish.py youtube-auth`
on a machine with a browser, then copy SECRETS/youtube_token.json to the server.
Writes logs/yt_analytics.json and prints one line per video plus the retention curve of each.
YouTube Analytics data lags by about 1-2 days.
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ENGINE"))
from social import youtube  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
OUT = ROOT / "logs" / "yt_analytics.json"


def uploads(yt) -> list:
    ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    pl, ids, tok = ch["contentDetails"]["relatedPlaylists"]["uploads"], [], None
    while True:
        r = yt.playlistItems().list(part="contentDetails", playlistId=pl, maxResults=50, pageToken=tok).execute()
        ids += [i["contentDetails"]["videoId"] for i in r["items"]]
        tok = r.get("nextPageToken")
        if not tok:
            break
    vids = []
    for k in range(0, len(ids), 50):
        vids += yt.videos().list(part="snippet", id=",".join(ids[k:k + 50])).execute()["items"]
    return [{"id": v["id"], "published": v["snippet"]["publishedAt"], "title": v["snippet"]["title"]} for v in vids]


def main() -> int:
    since = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--since=")), "2026-11-01")
    today = datetime.now(IST).strftime("%Y-%m-%d")
    try:
        ya = youtube.analytics_client()
    except PermissionError as e:
        print(f"NO ANALYTICS ACCESS: {e}")
        return 2
    vids = [v for v in uploads(youtube._client()) if v["published"][:10] >= since]
    rows = {}
    if vids:
        rep = ya.reports().query(
            ids="channel==MINE", startDate="2026-11-01", endDate=today, dimensions="video",
            metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,subscribersGained",
            filters="video==" + ",".join(v["id"] for v in vids[:200]), maxResults=200, sort="-views").execute()
        cols = [c["name"] for c in rep["columnHeaders"]]
        rows = {r[0]: dict(zip(cols, r)) for r in rep.get("rows", [])}
    out = []
    for v in sorted(vids, key=lambda x: x["published"]):
        m = rows.get(v["id"], {})
        curve = []
        if m.get("views", 0) >= 5:  # retention needs some views to mean anything
            ret = ya.reports().query(ids="channel==MINE", startDate="2026-11-01", endDate=today,
                                     dimensions="elapsedVideoTimeRatio", metrics="audienceWatchRatio",
                                     filters=f"video=={v['id']}").execute()
            curve = [[round(a, 2), round(b, 3)] for a, b in ret.get("rows", [])]
        out.append({**v, **{k: m.get(k) for k in ("views", "averageViewDuration", "averageViewPercentage",
                                                   "likes", "subscribersGained")}, "retention": curve})
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{'published':16} {'views':>5} {'avg s':>5} {'% viewed':>8}  title")
    for r in out:
        pct = f"{r['averageViewPercentage']:.0f}%" if r["averageViewPercentage"] is not None else "-"
        print(f"{r['published'][:16]} {r['views'] or 0:>5} {r['averageViewDuration'] or 0:>5} {pct:>8}  {r['title'][:60]}")
        if r["retention"]:
            # share of viewers still watching at 0%, 10%, 25%, 50%, 75%, 100% of the video
            pts = {round(a, 2): b for a, b in r["retention"]}
            marks = [min(pts, key=lambda x: abs(x - t)) for t in (0.0, 0.1, 0.25, 0.5, 0.75, 1.0)]
            print("    still watching at 0/10/25/50/75/100%: " + " ".join(f"{pts[k]:.0%}" for k in marks))
    print(f"Saved {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
