---
description: Produce one daily short (closing | levels | morning) for a date, V2 standard
argument-hint: <closing|levels|morning> <YYYY-MM-DD>
---

Produce the `$1` short for `$2` to the **V2 standard** (CLAUDE.md). Python is `.venv\Scripts\python.exe`. Always pass `--version=v2`; outputs go to `<date>/V2/`.

1. **Data:** run `ENGINE/market_snapshot.py $2`. If the output has a `STALE:` warning, stop and tell me.
2. **Script** (in `<date>/V2/02_FINAL_SCRIPTS/$1.json`):
   - `morning`: run `ENGINE/build_morning.py $2 --version=v2`. If it exits with code 2, stop and report.
   - `closing` / `levels`: read the snapshot, `00_INPUT/` notes (any creator summary I've pasted) and do quick news research for the session. Copy the most recent `V2/02_FINAL_SCRIPTS/$1.json` as the template (keep its `voice` and `max_seconds`) and write fresh narration and `@` data refs. 75–90 words, hook first, at most 2–3 spoken numbers. Log any source claim the data contradicts in `01_RESEARCH_VALIDATION/source_log.md`.
3. **Check:** run `ENGINE/produce.py $2 $1 --version=v2 --no-render`. Exit code 3 means too long or an unverified number: cut words (never speed up the voice) and repeat. Fix any `WARN cue` lines.
4. **Render:** run `npx remotion render src/index.ts Short <date>/V2/08_RENDERED_VIDEOS/$1_v2.mp4 --props=<date>/V2/03_STORYBOARD/$1_v2.props.json --codec=h264 --crf=18 --concurrency=2` from `VIDEO_ENGINE/` in the background (this reuses the checked voiceover). Then pull 4–5 frames with `npx remotion ffmpeg -ss <t> -i <mp4> -vframes 1` and look for overlaps or cut-off text.
5. **Report:** MP4 path, duration, number-check result, publishing status. `levels` stays on HOLD (compliance).
