"""Produce one daily short: script JSON -> voiceover + word timings -> Remotion props -> MP4 + SRT.

Usage:
    python ENGINE/produce.py 2026-11-25 closing
    python ENGINE/produce.py 2026-11-25 levels
    python ENGINE/produce.py 2026-11-26 morning

Reads   DAILY_PRODUCTION/<y>/<mm_Month>/<date>/02_FINAL_SCRIPTS/<slot>.json
Writes  04_VOICEOVER/<slot>/*.mp3, 07_SUBTITLES/<slot>.srt, 03_STORYBOARD/<slot>.props.json,
        08_RENDERED_VIDEOS/<slot>.mp4, 10_PUBLISHING/<slot>.md
"""
import asyncio
import json
import math
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from retention import cleanup
from calendar_in import wrong_weekdays

import edge_tts
from mutagen.mp3 import MP3

ROOT = Path(__file__).resolve().parents[1]
ENGINE_DIR = ROOT / "VIDEO_ENGINE"
FPS = 30
VOICE = "en-IN-PrabhatNeural"
RATE = "+12%"
TAIL_PAD = 0.35  # seconds of breathing room after each scene's narration

# Spoken-form fixes. Captions show the original word; only the audio changes.
PRONUNCIATION = {
    "Sensex": "Sensex",
    "FII": "F I I",
    "DII": "D I I",
    "USD/INR": "dollar rupee",
    "GIFT Nifty": "Gift Nifty",
    "P/E": "P E",
}

# Kokoro pronunciation dictionary (written form -> what the voice should say).
# Captions keep the written form. Extend this as new names come up.
KOKORO_PRONUNCIATION = {
    "HDFC": "H.D.F.C.",
    "ICICI": "I.C.I.C.I.",
    "TCS": "T.C.S.",
    "ITC": "I.T.C.",
    "SBI": "S.B.I.",
    "FII": "F.I.I.",
    "DII": "D.I.I.",
    "FIIs": "F.I.I.s",
    "KOSPI": "Kospi",
    "Sensex": "Sensecks",
    "Nasdaq": "Nazdack",
    "USD/INR": "dollar-rupee",
}

MAX_SECONDS = 45  # V2 hard gate: no video renders above this


def day_dir(date_str: str) -> Path:
    d = datetime.strptime(date_str, "%Y-%m-%d")
    return ROOT / "DAILY_PRODUCTION" / str(d.year) / f"{d.month:02d}_{d.strftime('%B')}" / date_str


_KOKORO = {}


def kokoro_tts(text: str, voice: str, speed: float):
    """Local Kokoro-82M (Apache-2.0). Returns (float32 audio @24 kHz, word timings)."""
    import numpy as np
    from kokoro import KPipeline
    lang = voice[0]  # 'a' = American, 'b' = British voices
    pipe = _KOKORO.get(lang) or _KOKORO.setdefault(lang, KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M"))
    spoken = text
    for k, v in KOKORO_PRONUNCIATION.items():
        spoken = re.sub(rf"\b{re.escape(k)}\b", v, spoken)
    audio, words, offset = [], [], 0.0
    for r in pipe(spoken, voice=voice, speed=speed):
        a = r.audio.numpy()
        cur = None
        for t in r.tokens or []:
            if t.start_ts is None or not re.search(r"\w", t.text):
                if cur is not None and t.text.strip():  # punctuation sticks to the previous word
                    cur["text"] += t.text
                    cur["_join"] = not t.whitespace  # "crash," then a space: next word starts fresh
                continue
            if cur is not None and cur.get("_join"):
                cur["text"] += t.text
                cur["end"] = round(offset + t.end_ts, 3)
            else:
                cur = {"text": t.text, "start": round(offset + t.start_ts, 3), "end": round(offset + t.end_ts, 3)}
                words.append(cur)
            cur["_join"] = not t.whitespace
        audio.append(a)
        offset += len(a) / 24000
    for w in words:
        w.pop("_join", None)
        for k, v in KOKORO_PRONUNCIATION.items():  # captions show the written form
            w["text"] = w["text"].replace(v, k)
    return np.concatenate(audio), words


def loudness_normalize(arrays, target_lufs=-14.0, peak_db=-1.0):
    """One gain for the whole video so scenes match; capped so the sample peak stays under -1 dBFS."""
    import numpy as np
    allx = np.concatenate(arrays)
    try:
        import pyloudnorm as pyln
        lufs = pyln.Meter(24000).integrated_loudness(allx)
    except Exception:
        lufs = 20 * np.log10(np.sqrt(np.mean(allx ** 2)) + 1e-9) - 0.7  # rough fallback
    gain = 10 ** ((target_lufs - lufs) / 20)
    peak = np.max(np.abs(allx)) * gain
    limit = 10 ** (peak_db / 20)
    if peak > limit:
        gain *= limit / peak
    out = [np.clip(a * gain, -limit, limit) for a in arrays]
    final = 20 * np.log10(np.max(np.abs(np.concatenate(out))) + 1e-9)
    return out, lufs, gain, final


async def tts(text: str, out: Path, voice: str = VOICE, rate: str = RATE):
    spoken = text
    for k, v in PRONUNCIATION.items():
        spoken = spoken.replace(k, v)
    comm = edge_tts.Communicate(spoken, voice, rate=rate, boundary="WordBoundary")
    words = []
    with open(out, "wb") as fh:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                fh.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7
                words.append({"text": chunk["text"], "start": round(start, 3), "end": round(start + chunk["duration"] / 1e7, 3)})
    return words


# If the script's Edge voice gives no audio (Prabhat failed on and off on 21 Dec 2026), the whole video moves to the next one
EDGE_BACKUPS = [("en-IN-PrabhatNeural", "+14%"), ("en-IN-NeerjaExpressiveNeural", "+10%"), ("en-US-BrianMultilingualNeural", "+12%")]


def edge_takes(scenes, vo_dir: Path, voice: str, rate: str):
    """All scenes in one Edge voice, 3 tries per clip, else the next voice. -> (word lists, voice, rate)"""
    options = [(voice, rate)] + [o for o in EDGE_BACKUPS if o[0] != voice]
    err = None
    for v, r in options:
        sets = []
        for i, sc in enumerate(scenes, 1):
            for attempt in range(3):
                try:
                    sets.append(asyncio.run(asyncio.wait_for(tts(sc["narration"], vo_dir / f"scene{i:02d}.mp3", v, r), 60)))
                    break
                except Exception as e:  # NoAudioReceived, network, timeout
                    err = e
                    time.sleep(3 * (attempt + 1))
            else:
                break
        if len(sets) == len(scenes):
            return sets, v, r
        print(f"Edge voice {v} is not working ({type(err).__name__}): trying the next voice")
    raise RuntimeError(f"no Edge voice works: {err}")


def google_voice(scenes, vo_dir: Path, cfg: dict):
    """The whole video in one Google (Gemini) take -> (arrays @24 kHz, word timings, info). Raises if unavailable."""
    import soundfile as sf
    shared = ROOT.parent / "_SHARED"
    py = next((p for p in (shared / ".venv/bin/python", shared / ".venv/Scripts/python.exe") if p.exists()), None)
    if py is None:
        raise RuntimeError("_SHARED toolkit not installed")
    job = vo_dir / "google_job.json"
    job.write_text(json.dumps({"scenes": [s["narration"] for s in scenes], "voice": cfg.get("voice", "Charon"),
                               "style": cfg["style"], "max_pause": cfg.get("max_pause", 0.22), "out": str(vo_dir)},
                              ensure_ascii=False), encoding="utf-8")
    (vo_dir / "google.json").unlink(missing_ok=True)
    r = subprocess.run([str(py), str(ROOT / "ENGINE" / "google_voice.py"), str(job)], capture_output=True, text=True, timeout=600)
    if r.returncode or not (vo_dir / "google.json").exists():
        raise RuntimeError((r.stderr or r.stdout or "no output").strip().splitlines()[-1][:300])
    res = json.loads((vo_dir / "google.json").read_text(encoding="utf-8"))
    arrays = [sf.read(x["wav"], dtype="float32")[0] for x in res["scenes"]]
    return arrays, [x["words"] for x in res["scenes"]], res


def attach_punctuation(words, text):
    """Edge returns bare words; re-attach trailing punctuation from the source text so captions chunk on sentences."""
    tokens = re.findall(r"\S+", text)
    ti = 0
    for w in words:
        bare = re.sub(r"\W", "", w["text"]).lower()
        while ti < len(tokens):
            tok = tokens[ti]
            ti += 1
            if bare and bare in re.sub(r"\W", "", tok).lower():
                m = re.search(r"[.,!?;:]+$", tok)
                if m and not w["text"].endswith(m.group(0)):
                    w["text"] += m.group(0)[-1]
                break
    return words


def resolve_cues(obj, words, state):
    """Any dict with "cue": "word" gets "at": seconds when that word is first spoken (each word used once)."""
    if isinstance(obj, dict):
        if "cue" in obj:
            cue = re.sub(r"\W", "", obj["cue"].lower())
            for i in range(len(words)):
                if i not in state["used"] and re.sub(r"\W", "", words[i]["text"].lower()).startswith(cue):
                    obj["at"] = words[i]["start"]
                    state["used"].add(i)
                    break
            else:
                print(f"    WARN cue '{obj['cue']}' not found in narration")
        for v in obj.values():
            resolve_cues(v, words, state)
    elif isinstance(obj, list):
        for v in obj:
            resolve_cues(v, words, state)


REF_RE = re.compile(r"^@(.+?)\.(\w+)(?:\[(-?\d*)(:?)(-?\d*)\])?$")


def resolve_refs(obj, snap):
    """Replace "@nifty.close" / "@nifty.bars[-12:]" / "@HDFC Bank.change_pct" with snapshot values."""
    if isinstance(obj, dict):
        return {k: resolve_refs(v, snap) for k, v in obj.items()}
    if isinstance(obj, list):
        return [resolve_refs(v, snap) for v in obj]
    if isinstance(obj, str) and obj.startswith("@"):
        m = REF_RE.match(obj)
        if not m:
            raise ValueError(f"Bad data reference {obj}")
        key, field, a, colon, b = m.groups()
        src = snap["markets"].get(key) or snap["stocks"].get(key)
        if src is None:
            raise KeyError(f"{obj}: '{key}' not in snapshot")
        series = {"closes": "close", "highs": "high", "lows": "low"}
        val = [x[series[field]] for x in src["bars"]] if field in series else src[field]
        if colon:
            val = val[int(a) if a else None: int(b) if b else None]
        elif a:
            val = val[int(a)]
        return val
    return obj


def flatten_numbers(obj, out):
    if isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out.append(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            flatten_numbers(v, out)
    elif isinstance(obj, list):
        for v in obj:
            flatten_numbers(v, out)
    return out


def verify_numbers(script, snap):
    """Every number spoken must match the snapshot (to its stated precision) or be explicitly allowed."""
    known = flatten_numbers(snap, [])
    # day-on-day changes for every bar (e.g. Monday's -450.95), not just the latest session
    for m in list(snap["markets"].values()):
        bars = m.get("bars", [])
        for prev, cur in zip(bars, bars[1:]):
            d = cur["close"] - prev["close"]
            known += [d, round(d / prev["close"] * 100, 2)]
    known += [abs(x) for x in known]
    allowed = [float(x) for x in script.get("allowed_numbers", [])]
    rows = []
    for i, sc in enumerate(script["scenes"], 1):
        for tok in re.findall(r"\d[\d,]*(?:\.\d+)?", sc["narration"]):
            v = float(tok.replace(",", ""))
            dec = len(tok.split(".")[1]) if "." in tok else 0
            if dec == 0 and v < 10:
                continue  # counts like "two", "8 PM"
            tol = 1.0 if dec == 0 else 0.5 * 10 ** (-dec) + 1e-9
            if any(abs(v - a) < 1e-9 for a in allowed):
                rows.append((i, tok, "ALLOWED (context number)"))
            elif any(abs(v - k) <= tol for k in known):
                rows.append((i, tok, "OK (matches market data)"))
            else:
                rows.append((i, tok, "UNVERIFIED"))
    return rows


def srt_time(t):
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s % 1) * 1000)):03d}"


def build_srt(scenes):
    lines, n, offset = [], 1, 0.0
    for s in scenes:
        chunk = []
        for w in s["words"]:
            chunk.append(w)
            if len(chunk) >= 6 or re.search(r"[.!?]$", w["text"]):
                lines.append(f"{n}\n{srt_time(offset + chunk[0]['start'])} --> {srt_time(offset + chunk[-1]['end'])}\n{' '.join(x['text'] for x in chunk)}\n")
                n += 1
                chunk = []
        if chunk:
            lines.append(f"{n}\n{srt_time(offset + chunk[0]['start'])} --> {srt_time(offset + chunk[-1]['end'])}\n{' '.join(x['text'] for x in chunk)}\n")
            n += 1
        offset += s["durationInFrames"] / FPS
    return "\n".join(lines)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    date_str, slot = args[0], args[1]
    if "--keep-all" not in sys.argv:
        cleanup(date_str)  # keep only this day + the previous production day (ENGINE/retention.py)
    skip_render = "--no-render" in sys.argv
    version = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--version=")), "")
    dd = day_dir(date_str)
    base = dd / version.upper() if version else dd          # V2 outputs live in <date>/V2/
    suffix = f"_{version.lower()}" if version else ""
    script = json.loads((base / "02_FINAL_SCRIPTS" / f"{slot}.json").read_text(encoding="utf-8-sig"))
    snap = json.loads((dd / "01_RESEARCH_VALIDATION" / script.get("snapshot", "market_snapshot.json")).read_text(encoding="utf-8-sig"))
    for sc in script["scenes"]:
        sc["data"] = resolve_refs(sc.get("data", {}), snap)
    voice_cfg = script.get("voice", {"engine": "edge", "voice": VOICE, "rate": RATE})
    max_s = script.get("max_seconds", MAX_SECONDS if version else 999)
    tail = script.get("scene_gap", 0.2 if version else TAIL_PAD)

    # One voice setting for every V2 video (ENGINE/voice.json); the script's own voice is the fallback
    vfile = ROOT / "ENGINE" / "voice.json"
    house = json.loads(vfile.read_text(encoding="utf-8")) if version and vfile.exists() else {}
    google = None
    if house.get("engine") == "gemini":
        gdir = base / "04_VOICEOVER" / slot
        gdir.mkdir(parents=True, exist_ok=True)
        try:
            google = google_voice(script["scenes"], gdir, house)
            gtotal = sum(math.ceil((len(a) / 24000 + tail + sc.get("hold", 0)) * FPS) for a, sc in zip(google[0], script["scenes"])) / FPS
            print(f"Google voice: {google[2]['model']} {house.get('voice')}, {gtotal:.1f}s")
            if gtotal > max_s:
                print(f"Google voice runs {gtotal:.1f}s (limit {max_s}s): using the {voice_cfg.get('engine')} voice instead")
                google = None
        except Exception as e:  # quota, network, key: the video must still be made
            print(f"Google voice unavailable ({str(e)[:200]}): using the {voice_cfg.get('engine')} voice")
        if google:
            voice_cfg = {"engine": "gemini", "voice": house.get("voice")}

    # Number verification gate
    qa = base / "09_QUALITY_REPORT"
    qa.mkdir(parents=True, exist_ok=True)
    rows = verify_numbers(script, snap)
    bad = [r for r in rows if r[2] == "UNVERIFIED"]
    words_total = sum(len(re.findall(r"\S+", s["narration"])) for s in script["scenes"])
    report = [f"# Quality report: {slot}{suffix} ({date_str})", f"Snapshot fetched: {snap['fetched_at_ist']}",
              f"Voice: {voice_cfg}", f"Narration words: {words_total}", "",
              "## Number check", "| Scene | Number | Result |", "|---|---|---|"] + [f"| {a} | {b} | {c} |" for a, b, c in rows]
    report += ["", f"**{'FAIL: ' + str(len(bad)) + ' unverified number(s)' if bad else 'PASS: every spoken number traced to market data'}**"]
    # Date check (21 Dec 2026: a posted video called Friday 25 Dec a Thursday): "Thu 25 Dec" must be a real Thursday
    bad_dates = sorted(set(wrong_weekdays(json.dumps(script, ensure_ascii=False), date_str)))
    report += ["", "## Date check", *(f"- {b}" for b in bad_dates), "FAIL: wrong weekday" if bad_dates else "PASS: every weekday matches its date"]
    for b in bad_dates:
        print("WRONG DATE:", b)
    if snap.get("warnings"):
        report += ["", "## Data warnings"] + [f"- {w}" for w in snap["warnings"]]
    print(f"Number check: {len(rows) - len(bad)}/{len(rows)} verified" + (f"  UNVERIFIED: {[b[1] for b in bad]}" if bad else ""))
    print(f"Narration: {words_total} words, voice {voice_cfg.get('engine')}:{voice_cfg.get('voice')}")

    vo_dir = base / "04_VOICEOVER" / slot
    vo_dir.mkdir(parents=True, exist_ok=True)
    pub_rel = f"runs/{date_str}/{slot}{suffix}"
    pub_dir = ENGINE_DIR / "public" / pub_rel
    if pub_dir.exists():
        shutil.rmtree(pub_dir)
    pub_dir.mkdir(parents=True)

    scenes, timings = [], []
    if google:
        import soundfile as sf
        arrays, lufs, gain, peak = loudness_normalize(google[0])
        report += ["", "## Audio", f"Google {google[2]['model']} {voice_cfg['voice']}, pauses tightened; {lufs:.1f} LUFS → -14 LUFS, peak {peak:.1f} dBFS"]
        print(f"Audio: {lufs:.1f} LUFS -> -14 LUFS target, peak {peak:.1f} dBFS")
        for i, (sc, a, words) in enumerate(zip(script["scenes"], arrays, google[1]), 1):
            wav = vo_dir / f"scene{i:02d}.wav"
            sf.write(wav, a, 24000, subtype="PCM_16")
            timings.append((sc, wav, len(a) / 24000, words))
    elif voice_cfg["engine"] == "kokoro":
        import soundfile as sf
        arrays, wordsets = [], []
        for sc in script["scenes"]:
            a, w = kokoro_tts(sc["narration"], voice_cfg["voice"], voice_cfg.get("speed", 1.0))
            arrays.append(a)
            wordsets.append(w)
        arrays, lufs, gain, peak = loudness_normalize(arrays)
        report += ["", "## Audio", f"Measured {lufs:.1f} LUFS → normalised to -14 LUFS (gain x{gain:.2f}), sample peak {peak:.1f} dBFS"]
        print(f"Audio: {lufs:.1f} LUFS -> -14 LUFS target, peak {peak:.1f} dBFS")
        for i, (sc, a, words) in enumerate(zip(script["scenes"], arrays, wordsets), 1):
            wav = vo_dir / f"scene{i:02d}.wav"
            sf.write(wav, a, 24000, subtype="PCM_16")
            timings.append((sc, wav, len(a) / 24000, words))
    elif version:
        # V2 Edge path (e.g. Prabhat): Edge pads every clip with silence, which made V1 feel slow and gappy.
        # Trim each clip just after its last spoken word, then normalise loudness across the video.
        import soundfile as sf
        arrays, wordsets = [], []
        takes, v, r = edge_takes(script["scenes"], vo_dir, voice_cfg.get("voice", VOICE), voice_cfg.get("rate", RATE))
        voice_cfg = {**voice_cfg, "voice": v, "rate": r}
        for i, (sc, words) in enumerate(zip(script["scenes"], takes), 1):
            mp3 = vo_dir / f"scene{i:02d}.mp3"
            words = attach_punctuation(words, sc["narration"])
            a, sr = sf.read(mp3, dtype="float32")
            if a.ndim > 1:
                a = a.mean(axis=1)
            if sr != 24000:
                raise RuntimeError(f"unexpected Edge sample rate {sr}")
            raw = len(a) / sr
            end = min(raw, (words[-1]["end"] if words else raw) + voice_cfg.get("trail", 0.12))
            arrays.append(a[: int(end * sr)])
            wordsets.append(words)
            print(f"    trimmed scene {i:02d}: {raw:.2f}s -> {end:.2f}s")
        arrays, lufs, gain, peak = loudness_normalize(arrays)
        report += ["", "## Audio", f"Edge {voice_cfg.get('voice')} {voice_cfg.get('rate')}, trailing silence trimmed; {lufs:.1f} LUFS → -14 LUFS, peak {peak:.1f} dBFS"]
        print(f"Audio: {lufs:.1f} LUFS -> -14 LUFS target, peak {peak:.1f} dBFS")
        for i, (sc, a, words) in enumerate(zip(script["scenes"], arrays, wordsets), 1):
            wav = vo_dir / f"scene{i:02d}.wav"
            sf.write(wav, a, 24000, subtype="PCM_16")
            timings.append((sc, wav, len(a) / 24000, words))
    else:
        for i, sc in enumerate(script["scenes"], 1):
            mp3 = vo_dir / f"scene{i:02d}.mp3"
            words = asyncio.run(tts(sc["narration"], mp3, voice_cfg.get("voice", VOICE), voice_cfg.get("rate", RATE)))
            words = attach_punctuation(words, sc["narration"])
            timings.append((sc, mp3, MP3(mp3).info.length, words))

    for i, (sc, path, dur, words) in enumerate(timings, 1):
        data = sc.get("data", {})
        resolve_cues(data, words, {"used": set()})
        shutil.copy(path, pub_dir / path.name)
        frames = math.ceil((dur + tail + sc.get("hold", 0)) * FPS)  # "hold": extra reading time after the voice
        scenes.append({"type": sc["type"], "durationInFrames": frames, "audio": f"{pub_rel}/{path.name}", "words": words, "data": data})
        print(f"  scene {i:02d} {sc['type']:<11} {dur:5.1f}s  {len(words)} words")

    total = sum(s["durationInFrames"] for s in scenes) / FPS
    gate_ok = total <= max_s and not bad and not bad_dates
    report += ["", "## Duration", f"{total:.1f}s (limit {max_s}s): {'PASS' if total <= max_s else 'FAIL'}"]
    (qa / f"{slot}{suffix}_quality.md").write_text("\n".join(report), encoding="utf-8")

    # V2: one brand file drives every video (rename the channel in ENGINE/brand.json only)
    brand = script.get("brand", {})
    if version:
        b = json.loads((ROOT / "ENGINE" / "brand.json").read_text(encoding="utf-8-sig"))
        brand = {"name": b["name"], "handle": b["handle"], "logo": b.get("logo")}
    props = {"brand": brand, "video": script["video"], "fps": FPS, "scenes": scenes}
    sb = base / "03_STORYBOARD"
    sb.mkdir(exist_ok=True)
    props_path = sb / f"{slot}{suffix}.props.json"
    props_path.write_text(json.dumps(props, indent=2), encoding="utf-8")
    subs = base / "07_SUBTITLES"
    subs.mkdir(exist_ok=True)
    (subs / f"{slot}{suffix}.srt").write_text(build_srt(scenes), encoding="utf-8")
    print(f"Total duration {total:.1f}s (limit {max_s}s)")

    pubd = base / "10_PUBLISHING"
    pubd.mkdir(exist_ok=True)
    meta = script.get("publishing", {})
    (pubd / f"{slot}{suffix}.md").write_text(
        f"# {meta.get('title', '')}\n\n## YouTube description\n{meta.get('description', '')}\n\n"
        f"## Instagram caption\n{meta.get('instagram', '')}\n\n## Hashtags\n{' '.join(meta.get('hashtags', []))}\n\n"
        f"## Status\n{meta.get('status', 'NEEDS HUMAN APPROVAL')}\n"
        + (f"\n## Pinned comment (YouTube + Instagram)\n{meta['pinned_comment']}\n" if meta.get("pinned_comment") else ""),
        encoding="utf-8",
    )

    if not gate_ok:
        print("QUALITY GATE FAILED: " + ("too long; cut the script, do not speed up the voice" if total > max_s else "wrong weekday for a date" if bad_dates else "unverified numbers"))
        sys.exit(3)
    if skip_render:
        return
    out_dir = base / "08_RENDERED_VIDEOS"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"{slot}{suffix}.mp4"
    cmd = ["npx", "remotion", "render", "src/index.ts", "Short", str(out), f"--props={props_path}", "--codec=h264", "--crf=18", "--concurrency=2"]
    print("Rendering", out)
    subprocess.run(cmd, cwd=ENGINE_DIR, check=True, shell=(sys.platform == "win32"))  # npx is npx.cmd on Windows
    print("Done:", out)


if __name__ == "__main__":
    main()