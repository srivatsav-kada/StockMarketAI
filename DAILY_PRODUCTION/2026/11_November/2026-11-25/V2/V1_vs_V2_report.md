# V1 vs V2 comparison (25/26 Nov 2026)

| | Closing V1 → V2 | Levels V1 → V2 | Morning V1 → V2 |
|---|---|---|---|
| Duration | 73.4 s → **41.3 s** | 73.9 s → **40.5 s** | 54.2 s → **36.7 s** |
| Narration words | ~150 → **75** | ~110 → **78** | ~110 → **73** |
| Spoken numbers (all verified) | 9 → 4 | 10 → 3 | 7 → 5 |
| File size | 16.7 MB → 10.4 MB | ~17 MB → 11.5 MB | ~13 MB → 9.1 MB |
| Render time (this PC) | ~5 min → 4.4 min | ~5 min → 2.5 min | ~4 min → 1.9 min |

**Voice:** Edge TTS `en-IN-PrabhatNeural` at +12% speed → local **Kokoro `am_michael`** at normal speed, loudness-normalised to −14 LUFS (V1 audio was unnormalised; Kokoro raw is about −27 LUFS). The pronunciation dictionary makes the voice say "H D F C" / "I C I C I" while captions show HDFC / ICICI.

**Charts:** levels video now uses three full-height candlestick charts (Nifty, Bank Nifty, Sensex) built from real OHLC data. Each has a price axis, resistance/support/range zones, and level lines that flash when spoken. The closing video uses the same chart for the 26,000 rejection.

**Captions:** fixed word grouping after commas. Visual cues now land on the spoken word in all three videos (V1 had a few drifting cues).

**Quality gates (all pass):** ≤ 45 s · every spoken number matches the snapshot · 1080×1920 · 30 fps · H.264/AAC · compliance label on every frame.

**Remaining limitations**
- I can't listen to audio. The voice choice is based on Kokoro's published quality, not on hearing it. Compare the samples in `ASSETS/voice_samples/` and pick by ear.
- Kokoro has no Indian-English male voice. The options are American (michael, fenrir) or British (george, fable). Edge's Prabhat is the only Indian male option, and it's what sounded robotic.
- No background music yet (no licensed track in the project).
- Morning V2 is still a preview: the US market hadn't closed and Asia hadn't opened when the data was pulled.
- Levels V2 stays on HOLD for SEBI/legal review.
