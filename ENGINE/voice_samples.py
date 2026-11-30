"""Generate the same narration with several voices so a human can pick by ear.

Usage: python ENGINE/voice_samples.py
Writes ASSETS/voice_samples/<engine>_<voice>.wav|mp3 and prints generation time.
"""
import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ASSETS" / "voice_samples"
OUT.mkdir(parents=True, exist_ok=True)

TEXT = ("Nifty just erased Monday's entire fall in a single session. "
        "It jumped four hundred and seventy points, with HDFC Bank and ICICI Bank doing the heavy lifting. "
        "But here's the catch. Twenty-six thousand is still the wall.")

EDGE_VOICES = ["en-IN-PrabhatNeural", "en-US-AndrewMultilingualNeural", "en-US-BrianMultilingualNeural", "en-GB-RyanNeural"]
KOKORO_VOICES = [("a", "am_michael"), ("a", "am_fenrir"), ("b", "bm_george"), ("b", "bm_fable")]


async def edge(voice):
    import edge_tts
    t = time.time()
    await edge_tts.Communicate(TEXT, voice, rate="+0%").save(str(OUT / f"edge_{voice}.mp3"))
    return time.time() - t


def kokoro_all():
    from kokoro import KPipeline
    import numpy as np
    import soundfile as sf
    pipes = {}
    for lang, voice in KOKORO_VOICES:
        t = time.time()
        pipe = pipes.setdefault(lang, KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M"))
        audio = np.concatenate([r.audio.numpy() for r in pipe(TEXT, voice=voice, speed=1.0)])
        sf.write(OUT / f"kokoro_{voice}.wav", audio, 24000)
        print(f"kokoro {voice:28s} {time.time() - t:5.1f}s  audio {len(audio) / 24000:4.1f}s")


if __name__ == "__main__":
    if "kokoro" in sys.argv:
        kokoro_all()
    else:
        for v in EDGE_VOICES:
            print(f"edge   {v:28s} {asyncio.run(edge(v)):5.1f}s")
