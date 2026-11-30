# Changelog

## 2.0 (26 Nov 2026)
Owner feedback on V1: voice sounded like AI, videos were too long (54–74 s), and levels needed real charts.

- **Voice:** switched from Edge TTS `en-IN-PrabhatNeural` at +12% to local **Kokoro-82M** (Apache-2.0, runs on CPU, no API key) at normal speed, with a pronunciation dictionary for HDFC, ICICI, Sensex, Nasdaq and more. Edge stays as a fallback (`"engine": "edge"`). Chatterbox was skipped: it's ~0.5B parameters and needs a GPU to be practical, while this PC has 7.7 GB RAM and no GPU. ElevenLabs/OpenAI were skipped because they're paid.
- **Audio:** whole-video loudness normalisation to −14 LUFS and a sample peak ≤ −1 dBFS (pyloudnorm). Scene gap cut from 0.35 s to 0.2 s.
- **Duration gate:** hard 45 s maximum, enforced before rendering (exit code 3).
- **Scripts:** 80–100 words, story-first narration, fewer spoken numbers.
- **Chart engine:** new `chart` scene: candlesticks from snapshot OHLC, price axis, resistance/support zones, levels that flash on their voice cue, close-price tag. Used for Nifty, Bank Nifty and Sensex in the levels video and for Nifty in the closing video.
- **Morning:** `build_morning.py --version=v2` makes a shorter script with a global % comparison chart.
- **Versioned output:** `produce.py --version=v2` writes to `<date>/V2/...` with `_v2` file names; V1 files are untouched.
- **Background music:** not added. No licensed track is in the project yet; drop a royalty-free file into `ASSETS/audio/` and it can be mixed with ducking.

## 1.0 (25 Nov 2026)
First working pipeline: yfinance snapshot + local cache, number verification, Edge TTS, Remotion templates, three daily slots.
