"""One Google (Gemini TTS) take for a whole video, cut into one clip per scene. Run by produce.py with the
_SHARED venv, because the voice toolkit lives there:

    ../_SHARED/.venv/bin/python ENGINE/google_voice.py job.json
job = {"scenes": [text, ...], "voice", "style", "max_pause", "out": dir}  ->  <out>/g01.wav ... + <out>/google.json
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_SHARED"))
from mediakit import audio as A, gemini, tts  # noqa: E402


def tighten(x, sr, max_pause):
    """Cut every pause longer than max_pause down to it (the words themselves are never sped up)."""
    s0, s1 = A.speech_bounds(x, sr)
    keep, pos = [], max(0, int((s0 - 0.03) * sr))
    for a, b in A.find_silences(x, sr, min_ms=int(max_pause * 1000), hop_ms=5):
        if a <= s0 or b >= s1:
            continue
        half = max_pause / 2
        keep.append(x[pos:int((a + half) * sr)])
        pos = int((b - half) * sr)
    keep.append(x[pos:int((s1 + 0.08) * sr)])
    return np.concatenate(keep)


def main():
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    out, sr = Path(job["out"]), gemini.SR
    prompt = job["style"] + "\n\n" + "\n\n".join(job["scenes"])
    x = gemini.synth(prompt, job["voice"])
    # scene boundaries come from the take's natural pauses, so find them before tightening
    _, _, bounds = gemini.align(x, [[t] for t in job["scenes"]])
    res = []
    for i, text in enumerate(job["scenes"]):
        clip = tighten(x[int(bounds[i] * sr):int(bounds[i + 1] * sr)], sr, job["max_pause"])
        words = tts.estimate_words(text, clip, sr, t0=0.0, t1=len(clip) / sr)
        path = out / f"g{i + 1:02d}.wav"
        y = A.resample(clip, sr, 24000) if hasattr(A, "resample") else __import__("scipy.signal", fromlist=["x"]).resample_poly(clip, 24000 // 1000, sr // 1000)
        import soundfile as sf
        sf.write(path, np.asarray(y, dtype=np.float32), 24000, subtype="PCM_16")
        res.append({"wav": str(path), "seconds": round(len(clip) / sr, 3),
                    "words": [{"text": w["text"], "start": round(float(w["start"]), 3), "end": round(float(w["end"]), 3)} for w in words]})
    (out / "google.json").write_text(json.dumps({"model": gemini.model(), "raw_seconds": round(len(x) / sr, 2), "scenes": res}, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
