---
description: Produce one short (closing | levels | morning | weekly | weekahead) for a date, V2 standard
argument-hint: <closing|levels|morning|weekly|weekahead> <YYYY-MM-DD> [unattended]
---

Produce the `$1` short for `$2` to the **V2 standard** (CLAUDE.md). Python is `.venv\Scripts\python.exe` on Windows and `.venv/bin/python` on Linux (the server). Always pass `--version=v2`; outputs go to `<date>/V2/`.

1. **Data:** run `ENGINE/market_snapshot.py $2`. If the output has a `STALE:` warning, stop and tell me.
2. **Script** (in `<date>/V2/02_FINAL_SCRIPTS/$1.json`):
   - `morning`: run `ENGINE/build_morning.py $2 --version=v2`. If it exits with code 2, stop and report.
   - `closing` / `levels` / `weekly` / `weekahead`: read the snapshot, `00_INPUT/` notes (any creator summary I've pasted) and do quick news research for the session. Copy the most recent `V2/02_FINAL_SCRIPTS/$1.json` in `DAILY_PRODUCTION/` as the template (if there is none, use `ENGINE/templates/$1.json`; keep its `voice`, `max_seconds` and `scene_gap`) and write fresh narration and `@` data refs. 80–100 words, hook first, at most 2–3 spoken numbers. Log any source claim the data contradicts in `01_RESEARCH_VALIDATION/source_log.md`.
   - **Publishing block** (the `publishing` object in the script; produce.py turns it into `10_PUBLISHING/$1_v2.md`, which is posted word for word): `title` (≤100 chars, ends with `#Shorts`), `description` (YouTube), `instagram` (caption ≤2,200 chars), `hashtags` (list, ≤15), `pinned_comment` (a question that invites comments, ends with `(Educational only · Not a buy/sell call)`), `status`. For `morning`, rewrite the title/description/caption that build_morning.py generated so they match the narration, and add the pinned comment. Publish times: morning 7:30 AM and closing 7:00 PM (Mon–Fri); weekly Saturday 10:00 AM; weekahead Sunday 6:00 PM IST. The separate `levels` video is paused (20 Dec 2026): don't tease it. Friday's closing outro points to Saturday's week in review.
   - **Weekend slots** (the snapshot holds Friday's session; every market and stock has `week_*` fields: `week_prev_close`, `week_open`, `week_high`, `week_low`, `week_change`, `week_change_pct`, `week_sessions`):
     - `weekly` (Saturday): the week in review. One story for the week (not a list of days): the week's change, the week's range on a chart (`@nifty.bars[-10:]` with `week_high`/`week_low`), the biggest movers by `@<Stock>.week_change_pct`, and the one driver behind it, with a cited source. Outro points to Sunday 6 PM.
     - `weekahead` (Sunday): what to watch next week. Scheduled events only (RBI/Fed dates, expiry, holidays, big results, economic data), each checked against an official calendar or a cited news source in `source_log.md`; last week's observed high/low as the map; and **one related idea explained simply** (e.g. what expiry week does, why FII flows matter, what a strong dollar means for IT). It follows the `levels` compliance rules: observed levels and scheduled events only, no predictions, targets or buy/sell calls. Outro points to Monday 7:30 AM.
   - **`closing` is the one evening video** (since 20 Dec 2026, posted 7 PM): the day's story first (hook, what moved and why), then tomorrow's map as a short `tradePlan` scene taken from the latest `levels` script or `ENGINE/templates/levels.json` (observed levels only). The `levels` compliance rules apply to it. Still 35–45 s: keep the plan narration to one or two sentences and let the card carry the numbers.
   - **Reach rules** (owner, 20 Dec 2026; views fell from a median of 24 to 2 per video in three weeks, most likely because viewers swipe away early):
     - **Hook in the first 2 seconds**: open with the single most surprising fact or a question, in under 12 words. Never open with the date, the brand or "Here are the levels".
     - **Title = the story, not the format.** Lead with what happened or a curiosity gap ("Nifty hit 26,000 and still fell"). Don't start with the date, and never reuse a title pattern used in the last 7 days (check `DAILY_PRODUCTION/` and avoid templates like "What It Means for Nifty Today"). Keep the date out of the title or at the very end.
     - **Hashtags**: 5 per post. YouTube `hashtags`/description: 3 core (`#Nifty`, `#StockMarketIndia`, `#Shorts`) + 2 specific to the story (the stock, sector or event: `#Reliance`, `#ITStocks`, `#RBIPolicy`, `#NiftyExpiry`). Instagram caption: the same 5 with `#ShareMarket` in place of `#Shorts`, always written with `#` (Instagram allows at most 5). Hashtags help categorise; the hook and watch time decide reach.
     - **Pinned comment**: a direct, easy question that invites a one-word or one-line answer.
     - **Ask in the video too**: the outro's spoken line asks that question ("Will Nifty hold 25,500 tomorrow? Comment yes or no."), then "Follow for tomorrow's update." Opinion questions only, never a buy/sell suggestion.
     - **Loop ending**: when it fits, the last sentence leads naturally back into the hook so a replay feels seamless.
     - **Title length**: aim for under 60 characters before `#Shorts` so it isn't cut off on phones.
     - **Pick the widest-appeal angle** (English only, owner 20 Dec 2026): lead with the story the most people care about, not index points. A famous company's big move (Reliance, TCS, HDFC Bank, Tata stocks, Adani, Zomato/Eternal), an IPO listing, a crash or record, a policy or Budget headline, or anything that touches everyday money (rupee, fuel, gold, FD/loan rates). Then bring it back to Nifty. Every claim still needs data or a cited source.
     - **Weekend idea topics** (`weekahead`'s explained idea and `weekly`'s angle): prefer evergreen, widely searched ideas tied to the week, e.g. how IPO allotment works, why FII selling moves Nifty, SIP vs lump sum, what a strong dollar does to IT stocks, what F&O expiry is. Explain them simply, with no buy/sell advice.
     - **Variety**: don't use the same hook structure as the previous video in the same slot (check its script).
3. **Check:** run `ENGINE/produce.py $2 $1 --version=v2 --no-render`. Exit code 3 means too long or an unverified number: cut words (never speed up the voice) and repeat. Fix any `WARN cue` lines.
4. **Render:** run `npx remotion render src/index.ts Short <date>/V2/08_RENDERED_VIDEOS/$1_v2.mp4 --props=<date>/V2/03_STORYBOARD/$1_v2.props.json --codec=h264 --crf=18 --concurrency=2` from `VIDEO_ENGINE/` in the background (this reuses the checked voiceover). Then pull 4–5 frames with `npx remotion ffmpeg -ss <t> -i <mp4> -vframes 1` and look for overlaps or cut-off text.
5. **Report:** MP4 path, duration, number-check result, publishing status. `levels`, `closing` (it carries tomorrow's levels) and `weekahead` keep the compliance rules (observed levels only, no buy/sell calls, targets or stop-losses).

## Unattended runs (`$3` is `unattended`: the server's scheduler, ENGINE/daily.py)
No one is watching and no one can answer.
- Never ask a question or wait for a reply. Make the safe choice yourself and note it in `source_log.md`.
- Do steps 1–3 only. **Don't render** (the scheduler renders after you finish) and **never run `publish.py`** (the scheduler posts at the set time).
- If the data is stale or `build_morning.py` exits 2, stop: don't write a script from stale data. The scheduler retries later.
- Every rule still applies: number check, why-claims backed by data or a cited source, levels compliance.
- End with one line: `RESULT: OK <words> words, <seconds>s` or `RESULT: FAILED <reason>`.

## Voice and dates (21 Dec 2026)
- `ENGINE/voice.json` picks the voice (Google Gemini TTS) for every video; keep the script's Edge `voice` block as the fallback. Each changed narration costs one of ~10 free Google takes a day, so get the words right before running `produce.py`.
- Check every weekday against `date -d <yyyy-mm-dd> +%A`; `produce.py` fails a wrong one. Expiries and holidays: `ENGINE/calendar_in.py`.
