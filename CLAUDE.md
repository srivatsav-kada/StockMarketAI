# Stock Market AI: Daily Shorts Production

**Production System Version: 2.0** (see CHANGELOG.md). New videos use V2: `--version=v2`, outputs in `<date>/V2/`.

## V2 standards (owner feedback, 26 Nov 2026)
- **Duration 35â€“45 s, hard maximum 45 s.** `produce.py` exits with code 3 and doesn't render if longer. Fix it by cutting words, never by speeding up the voice.
- **Narration 80â€“100 words.** Hook in the first sentence, no "welcome back" or "in today's video". Speak the story; the screen carries exact numbers.
- **Voice must sound human:** Edge `en-IN-PrabhatNeural` at **+14%** with trailing silence trimmed (`"voice": {"engine": "edge", "voice": "en-IN-PrabhatNeural", "rate": "+14%", "trail": 0.12}`, `"scene_gap": 0.12`), the owner's choice. Kokoro remains available, loudness-normalised to âˆ’14 LUFS with peaks under âˆ’1 dBFS. Samples to compare are in `ASSETS/voice_samples/`. Add new tickers to `KOKORO_PRONUNCIATION` in produce.py.
- **Levels video uses `chart` scenes:** real OHLC candlesticks with resistance/support zones and levels that light up on their voice cue. Never draw candles that didn't come from the snapshot.

English-language YouTube Shorts + Instagram Reels about the Indian stock market. Three videos per trading day, fully AI (voice + animated data visuals). Brand: **The Market Gossips** (`@themarketgossips`), set once in `ENGINE/brand.json`; V2 renders always take the brand from there. Daily slots as the owner names them: pre-market, post-market (closing bell), overnight (overseas). Videos also carry a daily Nifty plan card (`tradePlan` scene: resistance/support/breakout/breakdown/no-trade zone, observed levels only, no buy/sell targets or stop-losses).

| Slot | Publish (IST) | Accent | Content |
|---|---|---|---|
| `closing` | 7:00 PM | blue | What moved today and why, then tomorrow's observed levels (one evening video since 20 Dec 2026; levels compliance applies) |
| `levels` | paused | amber | Paused 20 Dec 2026 for reach (merged into `closing`); cron lines commented out in deploy/crontab.txt |
| `morning` | 7:30 AM | teal | US close, Asia open, crude, rupee, what it means for India |
| `weekly` (Sat) | 10:00 AM | violet | The week in review: week change, range, movers, the one driver (owner, 20 Dec 2026) |
| `weekahead` (Sun) | 6:00 PM | pink | Next week's scheduled events, last week's observed range, one related idea explained (levels compliance rules) |

## Server automation (owner decision, 4 Dec 2026)
The AWS server (Ubuntu, `ssh gossips`, repo at `~/apps/StockMarketAI`; each future app gets its own `~/apps/<name>`) makes and posts all three videos with no human approval. `deploy/install_cron.sh` installs `deploy/crontab.txt` as `/etc/cron.d/market-gossips` (one file per app, so apps never overwrite each other's schedules; `--off` removes it). It runs `ENGINE/daily.py`: weekday slots Mon–Fri skipping NSE holidays, `weekly` on Saturday and `weekahead` on Sunday (snapshot = Friday's session plus `week_*` fields). Each post has a catch-up run 40 min later that posts only to a platform still missing (Instagram blocked/dropped uploads on 14–15 Dec 2026). Retention keeps weekend folders and Friday until Monday's videos are made.
- `make <slot>` (morning 6:15, closing 4:10 PM, weekly Sat 8:00, weekahead Sun 3:30 PM; two retries each; levels paused) runs headless `claude -p "/produce <slot> <date> unattended"` (see `.claude/commands/produce.md`), then renders.
- **Works without Claude (owner, 21 Dec 2026):** `make` tries Claude first; if it can't run (plan ended, limit, timeout after 25 min, failed checks) `ENGINE/autowrite.py` writes the script from market data alone, through the same number check, date check and 45 s gate. When the plan is renewed Claude takes over again by itself. `WRITER=builtin` in `.env` skips Claude. The built-in writer never states a cause: its "Behind the numbers" scene lists other data only. It rotates stories and wordings (`logs/autowrite_history.json`). `ENGINE/calendar_in.py` holds the expiry/holiday calendar, `BIG_EVENTS` (add only confirmed dates) and the weekend explainers.
- **Voice:** `ENGINE/voice.json` sets one voice for every video: Google Gemini TTS "Charon" through `../_SHARED` (free tier ~10 takes a day, shared with the reel apps). If it fails or runs past 45 s, the script's Edge voice is used, and if that gives no audio, the next Edge voice. `"engine": "script"` goes back to Edge.
- **Failure handling (22 Dec 2026, no-Claude operation from the evening of 22 Dec):** each video has 3 makes before its post time plus a last-chance make after it (closing 8:05 PM, weekly 11:10, weekahead 7:05 PM), and posts retry: a catch-up 40 min later plus a final one (morning 9:00, closing 8:30 PM, weekly 11:35, weekahead 7:30 PM); a catch-up only fills in a platform still missing. The built-in writer works with whatever Yahoo returns (only Nifty is required; a missing Dow/Nasdaq/Brent/rupee/gold just leaves that line out; tested on 600 runs with random symbols missing). `ENGINE/accounts_check.py` (5:40 AM and 3:40 PM) proves the YouTube and Instagram logins work and writes `logs/accounts.json`; a failure shows as Critical on the status page. A make lock older than 2 h is taken over. `_SHARED/server/reels_queue.py` cleans old render copies/clips and stops making reels below 3 GB free, so the stock videos always have disk.
- **Date check:** `produce.py` fails any script where a written weekday doesn't match its date ("Thu 25 Dec").
- `post <slot>` (morning 7:30 AM, closing 7:00 PM; levels paused) runs `publish.py --approve --override-status`.
- Claude is denied `publish.py` during production; only the scheduled post step posts.
- Logs: `logs/<date>_<slot>.log`. Check a day with `python ENGINE/daily.py status`.
- **Status page** (`ENGINE/dashboard.py`, standard library only): `http://<server-ip>:8080`, password `DASHBOARD_PASSWORD` in `.env`. Shows slot states, posted links, messages in Critical / Failed / Doing good tabs, server checks and Claude token use (`logs/usage.jsonl`, one line per `make`, written by daily.py from `claude -p --output-format json`). A **Usage** tab shows the Claude plan's 5-hour and weekly limits with reset times, read every 15 min from the saved Claude login (owner approved, 7 Dec 2026; no tokens used) and kept in `logs/plan_usage.jsonl`; over 80% shows in Failed, over 95% in Critical. Service `market-gossips-dashboard`, installed with `bash deploy/install_dashboard.sh` (`--off` removes it); port 8080 must be open in the AWS security group.
- Setup and update: `bash deploy/setup_server.sh`. Secrets (`.env`, `SECRETS/`) are copied from the laptop by hand and never committed. The repo is public.

## Daily commands
```
/produce closing 2026-11-25
/produce levels 2026-11-25
/produce morning 2026-11-26
```
Outputs land in `DAILY_PRODUCTION/<yyyy>/<mm_Month>/<date>/` (e.g. `2026/11_November/2026-11-25/`).
**Only two days are kept** (owner, 3 Dec 2026): when `market_snapshot.py` or `produce.py` starts a new date, `ENGINE/retention.py` permanently deletes every day folder except that date and the previous production day (Friday, on a Monday). It never runs for an old date and never touches `DATA_CACHE`. Pass `--keep-all` to skip it; preview with `python ENGINE/retention.py <date> --dry-run`.

## Pipeline (what actually runs)
1. `ENGINE/market_snapshot.py <date>`: Yahoo Finance via yfinance â†’ `01_RESEARCH_VALIDATION/market_snapshot.json`. Bars merge over `DATA_CACHE/` because Yahoo sometimes drops the latest Indian bar after midnight. Writes a `STALE:` warning if the Nifty bar isn't the expected session.
2. Script JSON in `02_FINAL_SCRIPTS/<slot>.json`:
   - `closing` / `levels`: written by Claude from the snapshot + the owner's notes in `00_INPUT/` (e.g. Telugu Trader Shyam video summary) + research.
   - `morning`: generated by `ENGINE/build_morning.py <date>` (data-driven; exits 2 on stale data). Yahoo's Brent (`BZ=F`) jumps to the next futures contract around month-end and then reports a fake crash (1 Dec 2026: "−7.33%" when oil rose). `crude_suspect()` catches this and leaves crude out, marking the script PREVIEW ONLY. Check oil news before adding crude back.
   - Visual data uses references like `"@nifty.close"`, `"@nifty.bars[-10:]"`, `"@banknifty.closes[-3]"`, `"@HDFC Bank.change_pct"`, so on-screen numbers always come from the snapshot.
   - `"cue": "word"` on any item makes it appear when that word is spoken.
3. `ENGINE/produce.py <date> <slot> --version=v2 [--no-render]`: number check â†’ voice from the script's `voice` block (Kokoro by default in V2) with word timings â†’ loudness normalise â†’ 45 s gate â†’ `V2/03_STORYBOARD/<slot>_v2.props.json`, `07_SUBTITLES/`, `09_QUALITY_REPORT/<slot>_v2_quality.md`, `10_PUBLISHING/` â†’ Remotion render to `V2/08_RENDERED_VIDEOS/<slot>_v2.mp4`. Without `--version` it runs the old V1 path (Edge voice, no gate). Don't use that path.
4. **Posting:** `ENGINE/publish.py <date> <slot>` previews; add `--approve` (after a human has watched the video) to post to YouTube (`social/youtube.py`, Data API v3) and Instagram (`social/instagram.py`, Graph API Reels). The text posted is exactly the reviewed `10_PUBLISHING/<slot>_v2.md`. It refuses HOLD/PREVIEW statuses unless `--override-status`, logs each post to `<slot>_v2_posted.json` so re-runs never double-post, and posts the pinned-comment text as a comment (pin by hand; neither API can pin). Instagram gets a smaller copy (`<slot>_v2_ig.mp4`, about 6 MB; YouTube keeps the full file) uploaded in 4 MB pieces, with up to 4 fresh attempts, because Instagram's upload server randomly fails 11–12 MB uploads with `ProcessingFailedError` (4 and 7 Dec 2026). Credentials live in `SECRETS/` (YouTube OAuth client + token) and `.env` (`IG_USER_ID`, `IG_ACCESS_TOKEN`), both git-ignored. One-time YouTube login: `python ENGINE/publish.py youtube-auth`. Since 20 Dec 2026 the sign-in also asks for read-only YouTube Analytics; posting keeps working with an older login. `python ENGINE/yt_analytics.py` then reports views, average seconds watched, % viewed and the retention curve per video (`logs/yt_analytics.json`).
5. `VIDEO_ENGINE/` is the Remotion project. `src/scenes.tsx` holds the scene types: hook, indexCards, chart (V2 candlesticks), movers, reasons, globalGrid, outro. Candles and ladder are V1 only.
6. **Layout** (`L` in `src/theme.ts`, modelled on an owner-supplied reference reel, 27 Nov 2026): header (brand + topic chip) at y≈200, clear of the platform top icons, with a thin progress line and a date/disclaimer row under it. The **sentence being spoken is the big headline** (y 372–672; hook scenes use large left-aligned "hero" text), The whole sentence shows at once and the word being spoken gets a filled accent box (owner's preference). The scene title's `**accent**` words and numbers are coloured. All data sits in **one fixed card** (y 700–1440) that persists across consecutive data scenes. Below y 1440 stays empty for the platforms' username/caption overlay. One layout for both platforms, no separate versions.

Python: `.venv\Scripts\python.exe`. Node 18 works with Remotion 4.0.290; Remotion bundles its own FFmpeg (`npx remotion ffmpeg ...`).

## Non-negotiable rules
- **Every spoken number must pass the number check** (`09_QUALITY_REPORT`). Context numbers (round levels like 26,000) go in `allowed_numbers`. Never invent or "estimate" a market figure.
- Other creators' videos (Telugu Trader Shyam etc.) are inputs only: never copy their script, and never publish their levels/targets as ours. Where data disagrees with a source, the data wins; note the disagreement in the research log.
- Claims about *why* the market moved must be supported by data or a cited news source. If neither, leave it out.
- **Compliance:** owner/creators are not confirmed SEBI-registered. `levels` videos show only observed prices (session/prior high-low, round numbers, prior close). No targets, entries, stop-loss prices or buy/sell calls. `levels` videos are still marked HOLD (SEBI/legal review not done), but the owner decided on 4 Dec 2026 to post them anyway, so these wording rules are the only safeguard.
- Keep videos 35â€“45 s (V2 gate). Spoken 5-digit numbers cost ~2.5 s each, so speak at most 2â€“3 numbers per video.
- Publishing is automatic on the server (owner decision, 4 Dec 2026, see Server automation), so the script must be right before it's rendered: there is no human check after it. Use IST throughout.
- Holidays: update `NSE_HOLIDAYS` (market_snapshot.py) and `US_HOLIDAYS` (build_morning.py) each year. The server's schedule skips the days in `NSE_HOLIDAYS`, so add the 2027 list before January.

## Project layout (everything else is junk)
`ENGINE/` (Python pipeline) Â· `VIDEO_ENGINE/` (Remotion) Â· `DATA_CACHE/` (market bars; don't delete) Â· `DAILY_PRODUCTION/` (outputs) Â· `00_INPUT/` (owner's notes inbox) Â· `ASSETS/` (voice samples, `brand/` master logo; the render copy is `VIDEO_ENGINE/public/brand/logo.png`, set in brand.json, shown in the header and on the outro; the date row is large with a live dot so viewers see it's the latest) Â· `.venv/` Â· `.claude/commands/`.
