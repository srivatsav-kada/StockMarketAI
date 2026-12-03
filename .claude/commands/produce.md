---
description: Produce one daily short (closing | levels | morning) for a date, V2 standard
argument-hint: <closing|levels|morning> <YYYY-MM-DD> [unattended]
---

Produce the `$1` short for `$2` to the **V2 standard** (CLAUDE.md). Python is `.venv\Scripts\python.exe` on Windows and `.venv/bin/python` on Linux (the server). Always pass `--version=v2`; outputs go to `<date>/V2/`.

1. **Data:** run `ENGINE/market_snapshot.py $2`. If the output has a `STALE:` warning, stop and tell me.
2. **Script** (in `<date>/V2/02_FINAL_SCRIPTS/$1.json`):
   - `morning`: run `ENGINE/build_morning.py $2 --version=v2`. If it exits with code 2, stop and report.
   - `closing` / `levels`: read the snapshot, `00_INPUT/` notes (any creator summary I've pasted) and do quick news research for the session. Copy the most recent `V2/02_FINAL_SCRIPTS/$1.json` in `DAILY_PRODUCTION/` as the template (if there is none, use `ENGINE/templates/$1.json`; keep its `voice`, `max_seconds` and `scene_gap`) and write fresh narration and `@` data refs. 80–100 words, hook first, at most 2–3 spoken numbers. Log any source claim the data contradicts in `01_RESEARCH_VALIDATION/source_log.md`.
   - **Publishing block** (the `publishing` object in the script; produce.py turns it into `10_PUBLISHING/$1_v2.md`, which is posted word for word): `title` (≤100 chars, ends with `#Shorts`), `description` (YouTube), `instagram` (caption ≤2,200 chars), `hashtags` (list, ≤15), `pinned_comment` (a question that invites comments, ends with `(Educational only · Not a buy/sell call)`), `status`. For `morning`, rewrite the title/description/caption that build_morning.py generated so they match the narration, and add the pinned comment. Publish times: morning 7:30 AM, closing 6:00 PM, levels 8:00 PM IST (the closing teaser points to "levels at 8 PM").
3. **Check:** run `ENGINE/produce.py $2 $1 --version=v2 --no-render`. Exit code 3 means too long or an unverified number: cut words (never speed up the voice) and repeat. Fix any `WARN cue` lines.
4. **Render:** run `npx remotion render src/index.ts Short <date>/V2/08_RENDERED_VIDEOS/$1_v2.mp4 --props=<date>/V2/03_STORYBOARD/$1_v2.props.json --codec=h264 --crf=18 --concurrency=2` from `VIDEO_ENGINE/` in the background (this reuses the checked voiceover). Then pull 4–5 frames with `npx remotion ffmpeg -ss <t> -i <mp4> -vframes 1` and look for overlaps or cut-off text.
5. **Report:** MP4 path, duration, number-check result, publishing status. `levels` keeps the compliance rules (observed levels only, no buy/sell calls, targets or stop-losses).

## Unattended runs (`$3` is `unattended`: the server's scheduler, ENGINE/daily.py)
No one is watching and no one can answer.
- Never ask a question or wait for a reply. Make the safe choice yourself and note it in `source_log.md`.
- Do steps 1–3 only. **Don't render** (the scheduler renders after you finish) and **never run `publish.py`** (the scheduler posts at the set time).
- If the data is stale or `build_morning.py` exits 2, stop: don't write a script from stale data. The scheduler retries later.
- Every rule still applies: number check, why-claims backed by data or a cited source, levels compliance.
- End with one line: `RESULT: OK <words> words, <seconds>s` or `RESULT: FAILED <reason>`.
