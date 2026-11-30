# How The Market Gossips videos are made

A plain-language guide to the whole system: what runs, in what order, which tools are installed, how the voice and the picture are built, how long each video is, and how you could run it on an Android phone with Termux.

Written 30 Nov 2026, Production System Version 2.0. The rules themselves (word counts, compliance, voice choice) live in [CLAUDE.md](CLAUDE.md). This file explains how the machine works.

---

## 1. The big picture

Every trading day the system makes three vertical videos (1080 × 1920, 30 frames per second) for YouTube Shorts and Instagram Reels:

| Slot | Name you use | Publish (IST) | Accent colour | What it covers |
|---|---|---|---|---|
| `morning` | pre-market | 8:00 AM | teal | US close, Asia this morning, crude, rupee, and what it means for India |
| `closing` | post-market / closing bell | ~4:30 PM | blue | What moved today and why, with a teaser for 8 PM |
| `levels` | overnight / levels | 8:00 PM | amber | Observed price levels to watch next session (stays **on HOLD** for SEBI/legal review) |

Each video goes through the same four stages:

```
 ┌──────────────┐   ┌──────────────┐   ┌───────────────────────┐   ┌────────────────┐
 │ 1. DATA      │──▶│ 2. SCRIPT    │──▶│ 3. VOICE + CHECKS     │──▶│ 4. VIDEO       │
 │ Yahoo Finance│   │ JSON file    │   │ Edge TTS voice,       │   │ Remotion draws │
 │ → snapshot   │   │ narration +  │   │ word timings, number  │   │ every frame in │
 │   .json      │   │ "@" data refs│   │ check, 45 s gate      │   │ Chrome → MP4   │
 └──────────────┘   └──────────────┘   └───────────────────────┘   └────────────────┘
 market_snapshot.py  Claude (closing,    produce.py                   npx remotion render
                     levels) or
                     build_morning.py
```

You start all of it with one command in Claude Code:

```
/produce closing 2026-11-30
/produce levels 2026-11-30
/produce morning 2026-12-01
```

The `/produce` command ([.claude/commands/produce.md](.claude/commands/produce.md)) tells Claude to run the stages in order, stop if anything fails, and report the result. Nothing is published automatically; you approve every video.

---

## 2. Project structure

```
StockMarketAI/
├── CLAUDE.md               Rules and standards (Claude reads this every session)
├── CHANGELOG.md            What changed between V1 and V2
├── HOW_IT_WORKS.md         This file
│
├── ENGINE/                 The Python pipeline
│   ├── market_snapshot.py  Stage 1: downloads market data → market_snapshot.json
│   ├── build_morning.py    Stage 2 (morning only): writes the morning script from data
│   ├── produce.py          Stage 3: voice, timings, number check, 45 s gate, props, subtitles
│   ├── voice_samples.py    Makes the voice comparison samples in ASSETS/voice_samples/
│   └── brand.json          Channel name and handle (change the brand here only)
│
├── VIDEO_ENGINE/           The Remotion (React) project that draws the video
│   ├── src/index.ts        Entry point
│   ├── src/Root.tsx        Declares the "Short" video: 1080×1920, 30 fps, length = sum of scenes
│   ├── src/Short.tsx       Background, header, spoken headline, scene sequence, audio
│   ├── src/scenes.tsx      One component per scene type (hook, chart, movers, …)
│   ├── src/theme.ts        Colours, fonts, slot accents and the layout grid (L)
│   ├── src/types.ts        Shape of the props file
│   └── public/runs/        Voice clips copied here so the renderer can load them
│
├── DATA_CACHE/             Every daily bar ever downloaded, per ticker (don't delete)
├── DAILY_PRODUCTION/       All outputs, one folder per date
├── 00_INPUT/               Your notes inbox (e.g. a creator's video summary)
├── ASSETS/voice_samples/   Voice samples to compare by ear
├── .venv/                  Python environment with all packages
└── .claude/commands/       The /produce command
```

### Where one day's output lands

`DAILY_PRODUCTION/2026/11_November/2026-11-30/`

```
01_RESEARCH_VALIDATION/
    market_snapshot.json        all numbers for the day (shared by every slot)
    source_log.md               notes where a source disagreed with the data
V2/
    02_FINAL_SCRIPTS/closing.json       the script: narration + visuals + data refs
    03_STORYBOARD/closing_v2.props.json the exact recipe Remotion renders
    04_VOICEOVER/closing/scene01.wav …  one voice clip per scene
    07_SUBTITLES/closing_v2.srt         subtitles from the real word timings
    08_RENDERED_VIDEOS/closing_v2.mp4   the finished video
    09_QUALITY_REPORT/closing_v2_quality.md  number check, loudness, duration
    10_PUBLISHING/closing_v2.md         title, YouTube description, Instagram caption, hashtags, status
```

The folders outside `V2/` in older dates are V1 outputs and are no longer produced.

---

## 3. Tools installed on this PC

| Tool | Version | Used for |
|---|---|---|
| Windows 11 | | Host |
| Python | 3.12.2 (in `.venv`) | Whole pipeline |
| Node.js / npm | 18.20.8 / 10.8.0 | Running Remotion |
| Remotion + @remotion/cli | 4.0.290 | Drawing and rendering the video |
| @remotion/google-fonts | 4.0.290 | Inter (text) and JetBrains Mono (numbers) |
| React / React DOM | 18.3.1 | Remotion scenes are React components |
| Remotion's bundled FFmpeg + compositor | ships with Remotion | Encoding frames + audio into MP4 (`npx remotion ffmpeg …`) |
| Chrome Headless Shell | downloaded by Remotion on first render | Takes a screenshot of every frame |
| Claude Code | | Writes closing/levels scripts, runs `/produce`, checks frames |

Main Python packages in `.venv`:

| Package | Version | Job |
|---|---|---|
| yfinance | 1.8.0 | Daily OHLC bars from Yahoo Finance |
| pandas, numpy | 3.1.1, 2.5.5 | Data handling, audio arrays |
| edge-tts | 7.3.1 | Microsoft Edge voice (**Prabhat, the current voice**) with word timings |
| soundfile | 0.14.0 | Reading the MP3 and writing WAV clips |
| pyloudnorm (+ scipy) | 0.2.0 | Loudness measurement (−14 LUFS) |
| mutagen | 1.48.1 | MP3 length (V1 path only) |
| kokoro, misaki, torch, spacy | 0.9.4, 0.9.4, 2.15.0, 3.8.18 | Local Kokoro voice (backup option, not the current choice) |

Nothing needs an API key. Yahoo Finance and Edge TTS are free but need internet. Google Fonts are fetched during rendering, so rendering needs internet too.

---

## 4. Stage by stage

### Stage 1: Market data (`ENGINE/market_snapshot.py <date>`)

- Downloads 3 months of daily bars for 16 markets and 12 heavyweight stocks:
  - India: Nifty 50, Bank Nifty, Sensex, India VIX, Nifty IT
  - US: Dow, S&P 500, Nasdaq · Asia: Nikkei, Hang Seng, KOSPI
  - Macro: Brent crude, gold, dollar index, USD/INR, US 10-year yield
  - Stocks: HDFC Bank, ICICI Bank, Reliance, Infosys, TCS, Bharti Airtel, L&T, SBI, ITC, Axis Bank, Kotak Bank, Bajaj Finance
- Merges fresh bars over `DATA_CACHE/`, because Yahoo sometimes drops the latest Indian bar after midnight. The cache remembers every bar ever seen.
- For each market it records the latest open/high/low/close, the previous close/high/low, the change, the % change, and the last 30 bars (5 for stocks).
- **Stale guard:** after 3:35 PM IST it expects today's Nifty bar; before that, the previous trading session's (skipping weekends and `NSE_HOLIDAYS`). If it's wrong it writes a `STALE:` warning and `/produce` stops.
- Output: `01_RESEARCH_VALIDATION/market_snapshot.json`.

### Stage 2: The script (`02_FINAL_SCRIPTS/<slot>.json`)

A script is a list of **scenes**. Each scene has:

- `type`: which visual to draw (see the table below)
- `narration`: the sentence(s) the voice speaks
- `data`: what's on screen. Numbers are written as references like `"@nifty.close"`, `"@nifty.bars[-10:]"` or `"@HDFC Bank.change_pct"`, so every on-screen number is pulled from the snapshot and none is typed by hand.
- `"cue": "word"` on any item makes it pop in exactly when that word is spoken.

Plus top-level settings: `voice`, `max_seconds` (45), `scene_gap` (0.12 s), `allowed_numbers` (round context numbers like 26,000) and `publishing` (title, captions, hashtags, status).

Who writes it:

| Slot | Written by | How |
|---|---|---|
| `closing` | Claude | Reads the snapshot, your notes in `00_INPUT/` and news, copies the last closing script as a template, writes fresh narration |
| `levels` | Claude | Same, but only observed prices (prior high/low, round numbers, prior close). No targets, entries or stop-losses |
| `morning` | `build_morning.py <date> --version=v2` | Fully automatic: every word like "rose", "fell", "firmer" is chosen from the numbers. Exits with code 2 on stale data |

Scene types available in [VIDEO_ENGINE/src/scenes.tsx](VIDEO_ENGINE/src/scenes.tsx):

| Type | What it shows |
|---|---|
| `hook` | Big left-aligned opening headline with one key number counting up |
| `indexCards` | Nifty / Sensex / Bank Nifty cards with close and change |
| `chart` | Real candlesticks from the snapshot, price axis, resistance/support zones, levels that light up on their voice cue, close-price tag |
| `movers` | Top gainers and losers as horizontal bars |
| `reasons` | "Why it moved" / "What it means" checklist items |
| `globalGrid` | Grouped tiles: Wall Street, Asia, crude, rupee, bonds |
| `tradePlan` | The daily Nifty plan card: resistance, support, breakout, breakdown and no-trade zone (observed levels only) |
| `outro` | Next video time and follow call-to-action |
| `candles`, `ladder` | V1 only, not used any more |

### Stage 3: Voice and checks (`ENGINE/produce.py <date> <slot> --version=v2 --no-render`)

In order:

1. **Fill in data refs.** Every `@…` reference is replaced with the real number from the snapshot.
2. **Number check.** Every number in the narration must match the snapshot (any market's close, change, % change, or a day-on-day change of any bar) or be listed in `allowed_numbers`. Small counts under 10 ("two", "8 PM") are skipped. Anything else is marked `UNVERIFIED` and fails the video.
3. **Voice** (details in section 5).
4. **Cues.** Each `"cue": "word"` is matched to the first time that word is spoken and gets an exact start time in seconds.
5. **Scene length.** For each scene: `frames = ceil((voice seconds + scene_gap + hold) × 30)`.
6. **45-second gate.** If the total is over 45 s, or any number is unverified, it writes the report and exits with **code 3**. The fix is always to cut words, never to speed up the voice.
7. **Writes** the props file (`03_STORYBOARD`), subtitles (`07_SUBTITLES`), quality report (`09_QUALITY_REPORT`) and publishing notes (`10_PUBLISHING`). It also copies the voice clips into `VIDEO_ENGINE/public/runs/<date>/<slot>_v2/` so Remotion can play them.
8. The brand name and handle always come from `ENGINE/brand.json`.

### Stage 4: Render (Remotion)

Run from `VIDEO_ENGINE/`:

```
npx remotion render src/index.ts Short <…>/V2/08_RENDERED_VIDEOS/closing_v2.mp4 ^
    --props=<…>/V2/03_STORYBOARD/closing_v2.props.json --codec=h264 --crf=18 --concurrency=2
```

Then Claude pulls 4–5 still frames (`npx remotion ffmpeg -ss <t> -i <mp4> -vframes 1 frame.png`) and looks at them for overlaps or cut-off text.

---

## 5. How the audio is made

Current voice (your choice): **Microsoft Edge `en-IN-PrabhatNeural` at +14 % speed**, set in each script:

```json
"voice": { "engine": "edge", "voice": "en-IN-PrabhatNeural", "rate": "+14%", "trail": 0.12 },
"scene_gap": 0.12
```

Step by step, for each scene:

1. **Pronunciation fixes.** A few words are swapped only in what gets spoken (captions keep the written form), for example `FII` → "F I I", `USD/INR` → "dollar rupee".
2. **Edge TTS** sends the sentence to Microsoft's free Edge voice service and gets back a 24 kHz MP3 plus a **word boundary** event for every word (start time and length). Those timings drive the highlighted word on screen, the cues and the subtitles.
3. **Punctuation is re-attached** to the words so subtitles split on full stops.
4. **Silence trim.** Edge pads every clip with silence, which made V1 feel slow. Each clip is cut 0.12 s after its last spoken word.
5. **Loudness.** All scenes are measured together and get *one* gain, so every scene sounds equally loud: target **−14 LUFS** (the YouTube/Instagram standard) with the peak kept under **−1 dBFS** so it never clips. (Edge comes in around −17 LUFS.)
6. Saved as `04_VOICEOVER/<slot>/sceneNN.wav` (24 kHz, 16-bit, mono).
7. During rendering Remotion places each clip at the start of its scene and FFmpeg encodes the final mix as AAC audio inside the MP4.

There is no background music yet. Once a royalty-free track is added to `ASSETS/audio/`, it can be mixed in under the voice.

**Backup voice:** Kokoro-82M runs locally on the CPU (`"engine": "kokoro", "voice": "am_michael"`). It uses its own pronunciation list (`KOKORO_PRONUNCIATION` in produce.py: HDFC → "H.D.F.C.", Sensex → "Sensecks", and so on). Add new tickers there if you ever use it.

---

## 6. How the frames are made

Remotion is a React library that treats a video as a web page that changes with the frame number. For every frame (0, 1, 2 … about 1,100 for a 36 s video) it:

1. Opens the page in headless Chrome at 1080 × 1920,
2. Tells every component "you are on frame N" (`useCurrentFrame()`), and each one calculates its own position, opacity and value for that moment,
3. Takes a screenshot,
4. Hands the screenshots and voice clips to FFmpeg, which encodes **H.264 video (CRF 18, high quality)** with AAC audio into the MP4.

`--concurrency=2` means two Chrome tabs render frames in parallel (more would run out of memory on this 7.7 GB PC).

### Screen layout (from [VIDEO_ENGINE/src/theme.ts](VIDEO_ENGINE/src/theme.ts), one layout for both platforms)

```
y=0     ┌──────────────────────────────┐
        │  (platform top icons)        │
y≈196   │  ● THE MARKET GOSSIPS  [chip]│  header: brand + topic chip
y≈284   │  ━━━━━━━━━━━━──────────────  │  progress line
y≈304   │  30 NOV 2026 · disclaimer    │  date / disclaimer row
y=372   │                              │
        │  The sentence being spoken,  │  big headline: whole sentence,
        │  with the [current] word in  │  current word in a filled
        │  a filled accent box         │  accent box
y=672   │                              │
y=700   │ ┌──────────────────────────┐ │
        │ │   ONE FIXED DATA CARD    │ │  charts, cards, tiles;
        │ │   (stays put across      │ │  persists across
        │ │    data scenes)          │ │  consecutive data scenes
y=1440  │ └──────────────────────────┘ │
        │                              │  kept empty: platform
        │  (username, caption, like/   │  username, caption and
        │   share column go here)      │  buttons sit here
y=1920  └──────────────────────────────┘
```

What moves on screen:

- **Background:** dark navy gradient, a slow-drifting grid and two softly moving glows (one in the slot's accent colour).
- **Scene transitions:** each scene fades in over 8 frames (0.27 s), fades out over its last 6 frames (0.2 s), and its data slides up 40 px as it enters. The headline only fades, so the text never jumps.
- **Headline:** the full sentence appears at once and the word being spoken gets a filled accent box, timed from the voice's word timings. `**accent**` words and numbers in titles are coloured.
- **Data:** numbers count up, bars grow, candles draw in, and items with a `cue` appear on their spoken word.
- **Accent colour per slot:** closing blue `#3B82F6`, levels amber `#F59E0B`, morning teal `#14B8A6`. Up is green, down is red.
- **Fonts:** Inter for text, JetBrains Mono for numbers.

---

## 7. Timing: when to run and how long each video is

### Daily schedule (IST)

| Slot | Run data after | Why | Publish |
|---|---|---|---|
| `morning` | ~7:15 AM | US closes at 2:30 AM IST (winter) and Asia has opened | 8:00 AM |
| `closing` | 3:35 PM | NSE closes 3:30 PM; the stale guard expects today's bar after 3:35 | ~4:30 PM |
| `levels` | evening, after closing | Uses the same day's snapshot | 8:00 PM (on HOLD) |

### Length rules

- **35–45 s, hard maximum 45 s** (exit code 3 above that).
- **80–100 words** of narration. Prabhat at +14 % speaks roughly 2.1–2.5 words per second.
- At most **2–3 spoken numbers**. A spoken five-digit number takes about 2.5 s.

### Real examples from the V2 quality reports

| Video | Scenes | Words | Voice | Length |
|---|---|---|---|---|
| closing, 30 Nov | hook → indexCards → chart → movers → reasons → outro | 75 | Prabhat +14 % | **35.9 s** |
| levels, 25 Nov | hook → chart (Nifty) → chart (Bank Nifty) → chart (Sensex) → reasons → outro | 78 | Kokoro | **40.5 s** |
| morning, 26 Nov | hook → movers → globalGrid → reasons → outro | 73 | Kokoro | **36.7 s** |

Frame breakdown of the 30 Nov closing video (30 fps):

| # | Scene | Frames | Seconds |
|---|---|---|---|
| 1 | hook | 164 | 5.5 |
| 2 | indexCards | 196 | 6.5 |
| 3 | chart | 189 | 6.3 |
| 4 | movers | 209 | 7.0 |
| 5 | reasons | 164 | 5.5 |
| 6 | outro | 156 | 5.2 |
| | **Total** | **1,078** | **35.9** |

Finished files are 3–13 MB each.

**Render time** isn't logged. To measure it, wrap the render in PowerShell's `Measure-Command { npx remotion render … }`.

---

## 8. Quality and safety checks built in

| Check | Where | What happens on failure |
|---|---|---|
| Stale market data | market_snapshot.py / build_morning.py | `STALE:` warning; morning exits with code 2; `/produce` stops |
| Every spoken number traced to data | produce.py → quality report | `UNVERIFIED` → exit code 3, no render |
| Length ≤ 45 s | produce.py | exit code 3, no render |
| Cue words found in narration | produce.py | `WARN cue` line, which Claude fixes |
| Visual check | 4–5 frames pulled after render | Claude looks for overlaps or cut-off text |
| Compliance | levels videos | Observed levels only; status stays HOLD |
| Human approval | `10_PUBLISHING/<slot>_v2.md` status | Nothing posts without you |

---

## 9. Known gaps (worth fixing)

1. **The morning script still asks for Kokoro.** `build_morning.py` sets `V2_VOICE = {"engine": "kokoro", "voice": "am_michael", …}`, while your chosen voice is Prabhat. Until that line is changed to the Edge/Prabhat block, morning videos come out in the Kokoro voice.
2. **The last levels script (25 Nov) also uses Kokoro.** `/produce` copies the previous script as a template, so the next levels video inherits Kokoro unless its `voice` block is switched to Prabhat.
3. **`produce.py` without `--version=v2` runs the old V1 path** (Edge at +12 %, no 45 s gate). Always pass `--version=v2`.
4. **Holiday lists are manual.** `NSE_HOLIDAYS` (market_snapshot.py) only lists 24 Nov and 25 Dec 2026, and `US_HOLIDAYS` (build_morning.py) ends at 1 Jan 2027. Both need updating for 2027.
5. **Render call only works on Windows.** `produce.py` starts the render with `subprocess.run([...], shell=True)`. On Linux/Android that runs just `npx` with no arguments. The `/produce` command avoids this by using `--no-render` and rendering separately (see section 10).

---

## 10. Running it on Android with Termux

### Short answer

| Part | On a phone? |
|---|---|
| Market data (yfinance) | ✅ Works |
| Morning script builder | ✅ Works |
| Edge voice (Prabhat), number check, 45 s gate, subtitles | ✅ Works (needs internet) |
| Kokoro voice (torch) | ❌ Skip it. Too heavy for a phone, and Prabhat is the chosen voice anyway |
| Remotion rendering | ⚠️ Only inside a Linux (Debian) container via `proot-distro`, and slow |
| Claude Code (`/produce`, writing closing/levels scripts) | ⚠️ Works in the Debian container (unofficial setup) |

The hard part is rendering. Remotion needs a normal Linux system (glibc) to run headless Chrome and its compositor. Plain Termux uses Android's own C library, so Remotion won't render there directly. The fix is to run a real Debian userland inside Termux with `proot-distro`. Debian 12's packages also happen to match this project well: Node 18 and Python 3.11.

### What you need

- A 64-bit (arm64) Android phone, **6 GB RAM or more** (8 GB recommended), about **5 GB free storage**
- **Termux from F-Droid or GitHub**, not the Play Store version (that one is outdated)
- Wi-Fi, and the phone plugged in while rendering

### Step 1: Termux base

```bash
pkg update && pkg upgrade -y
pkg install -y proot-distro git openssh termux-api
termux-setup-storage            # lets Termux see /sdcard (to pick up finished MP4s)
termux-wake-lock                # stops Android from sleeping Termux during a render
```

### Step 2: Install Debian inside Termux

```bash
proot-distro install debian
proot-distro login debian       # from now on you are "inside" Debian
```

### Step 3: Tools inside Debian

```bash
apt update && apt upgrade -y
apt install -y python3 python3-venv python3-pip nodejs npm git \
               libsndfile1 ffmpeg chromium fonts-noto-color-emoji
node --version                  # Debian 12 gives v18.x, which matches the PC
```

Debian's `chromium` is a normal package. Ubuntu's is a snap, which doesn't work under proot, so use Debian.

### Step 4: Copy the project

Copy everything **except** `.venv/` and `VIDEO_ENGINE/node_modules/` (those are Windows builds and must be reinstalled). Make sure `DATA_CACHE/` comes across. Options:

- Put the project in a private Git repo and `git clone` it, or
- Zip it on the PC, copy the zip to the phone's Downloads, then:
  ```bash
  mkdir -p ~/StockMarketAI && cd ~/StockMarketAI
  unzip /sdcard/Download/StockMarketAI.zip   # Debian sees /sdcard if Termux storage is set up
  ```

### Step 5: Python environment (Edge voice only, no Kokoro)

```bash
cd ~/StockMarketAI
python3 -m venv .venv
. .venv/bin/activate
pip install yfinance pandas numpy edge-tts soundfile pyloudnorm scipy mutagen
```

On Linux the Python path is `.venv/bin/python` (not `.venv\Scripts\python.exe`). If a script uses the Kokoro voice, switch its `voice` block to the Prabhat/Edge block first.

### Step 6: Remotion

```bash
cd ~/StockMarketAI/VIDEO_ENGINE
npm install                      # pulls the Linux arm64 compositor automatically
```

Remotion may download its own Chrome Headless Shell for Linux arm64 on the first render. If that fails under proot, point it at Debian's Chromium with `--browser-executable=/usr/bin/chromium`.

### Step 7: Produce a video on the phone

```bash
cd ~/StockMarketAI
. .venv/bin/activate
python ENGINE/market_snapshot.py 2026-12-01
python ENGINE/build_morning.py 2026-12-01 --version=v2          # morning only
python ENGINE/produce.py 2026-12-01 morning --version=v2 --no-render

cd VIDEO_ENGINE
D=../DAILY_PRODUCTION/2026/12_December/2026-12-01/V2
npx remotion render src/index.ts Short $D/08_RENDERED_VIDEOS/morning_v2.mp4 \
    --props=$D/03_STORYBOARD/morning_v2.props.json \
    --codec=h264 --crf=18 --concurrency=1 \
    --browser-executable=/usr/bin/chromium      # only if the bundled browser fails

cp $D/08_RENDERED_VIDEOS/morning_v2.mp4 /sdcard/Download/   # now it's in your gallery/Downloads
```

Always use `--no-render` with `produce.py` on the phone and run the render command yourself (gap 5 in section 9).

### Step 8 (optional): Claude Code on the phone

Inside Debian: `npm install -g @anthropic-ai/claude-code`, then run `claude` in `~/StockMarketAI` and sign in. `/produce` and `CLAUDE.md` work the same way, but tell Claude it's on Linux: Python is `.venv/bin/python`, rendering uses `--concurrency=1`, and Chromium is at `/usr/bin/chromium`. This setup is not officially supported.

### Tips and limits on a phone

- **Speed:** expect rendering to be several times slower than the PC. Use `--concurrency=1` (or 2 on a phone with 8 GB+). Keep it plugged in and cool; phones slow themselves down when hot.
- **Android may kill Termux** in the background. `termux-wake-lock` helps, and so does turning off battery optimisation for Termux in Android settings.
- **Internet is needed** for Yahoo data, the Edge voice and Google Fonts during the render.
- **Keep `DATA_CACHE/` in sync** between PC and phone if you use both. It's the only memory of bars Yahoo later drops.

### An easier alternative

Keep the PC as the rendering machine and use the phone as the remote control. Leave the PC on, install Tailscale on both devices, and from Termux run `ssh` into the PC (Windows has an OpenSSH server you can enable), or use Claude Code's remote features. The phone starts `/produce` and the PC does the heavy lifting in a fraction of the time. When it's done, download the MP4 to the phone and post it.
