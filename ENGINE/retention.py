"""Keep only the two newest production days in DAILY_PRODUCTION; delete the rest permanently.

Owner's rule (3 Dec 2026): when work on a new date starts, keep that date and the previous
production day (on a Monday that is Friday, so the levels the morning video refers to are
still there) and delete every older day folder. Nothing is archived. Since the weekend videos
(20 Dec 2026) the Saturday/Sunday folders are kept too, until a weekday older than the current
date is among the kept days (Monday keeps Sun, Sat and Fri).

Safety:
- Runs only when the date being produced is the newest one, so re-making an old date
  never deletes newer work.
- Only touches DAILY_PRODUCTION/<yyyy>/<mm_Month>/<yyyy-mm-dd>/ folders and the renderer's voice
  copies in VIDEO_ENGINE/public/runs/<yyyy-mm-dd>/. DATA_CACHE is never
  touched (it keeps every price bar, so old snapshots aren't needed).
- A folder that can't be deleted (e.g. a video open in a player) is reported and skipped;
  it never stops production.

Called automatically by market_snapshot.py and produce.py. Skip with --keep-all.
Manual check: python ENGINE/retention.py 2026-12-04 --dry-run
"""
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROD = ROOT / "DAILY_PRODUCTION"
RUNS = ROOT / "VIDEO_ENGINE" / "public" / "runs"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
KEEP_DAYS = 2


def day_folders():
    """{date: path} for every DAILY_PRODUCTION/<yyyy>/<mm_Month>/<date> folder."""
    if not PROD.exists():
        return {}
    return {p.name: p for p in PROD.glob("*/*/*") if p.is_dir() and DATE_RE.match(p.name)}


def _is_weekday(d: str) -> bool:
    return datetime.strptime(d, "%Y-%m-%d").weekday() < 5


def keep_dates(dates: set, current_date: str, keep: int = KEEP_DAYS) -> set:
    """The current date, then older days newest first until `keep` days are kept AND at least one
    weekday (production day) older than the current date is among them. Weekend folders (the
    Saturday/Sunday videos) therefore never push Friday out before Monday's videos are made."""
    out = [current_date]
    for d in sorted((x for x in dates if x < current_date), reverse=True):
        if len(out) >= keep and any(_is_weekday(x) for x in out[1:]):
            break
        out.append(d)
    return set(out)


def cleanup(current_date: str, keep: int = KEEP_DAYS, dry_run: bool = False) -> list:
    folders = day_folders()
    newer = sorted(d for d in folders if d > current_date)
    if newer:
        print(f"Cleanup skipped: {current_date} is older than existing day(s) {', '.join(newer)}")
        return []
    keep_set = keep_dates(set(folders) | {current_date}, current_date, keep)
    if not dry_run:  # the renderer's copies of old voice clips (VIDEO_ENGINE/public/runs/<date>)
        for run in (RUNS.iterdir() if RUNS.exists() else []):
            if run.is_dir() and DATE_RE.match(run.name) and run.name not in keep_set:
                shutil.rmtree(run, ignore_errors=True)
    doomed = sorted(d for d in folders if d not in keep_set)
    if not doomed:
        return []
    if dry_run:
        print(f"Cleanup (dry run) would delete: {', '.join(doomed)} | keep: {', '.join(sorted(keep_set))}")
        return doomed

    removed, failed = [], []
    for d in doomed:
        try:
            shutil.rmtree(folders[d])
            removed.append(d)
        except OSError as e:
            failed.append(f"{d} ({e.strerror or e})")
    # drop month/year folders the deletions left empty
    for parent in sorted({folders[d].parent for d in removed} | {folders[d].parent.parent for d in removed},
                         key=lambda p: len(p.parts), reverse=True):
        if parent.exists() and parent != PROD and not any(parent.iterdir()):
            parent.rmdir()

    if removed:
        print(f"Cleanup: deleted {', '.join(removed)} | kept {', '.join(sorted(keep_set))}")
    if failed:
        print(f"Cleanup WARN: could not delete {'; '.join(failed)} (close any open files; it retries next run)")
    return removed


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print("Usage: python ENGINE/retention.py <yyyy-mm-dd> [--dry-run]")
        sys.exit(1)
    cleanup(args[0], dry_run="--dry-run" in sys.argv)
