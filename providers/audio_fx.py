"""Original, procedurally synthesised audio: music bed + sound effects + the final mix.

Everything here is generated from maths (no samples), so there is no licence to clear.
A track you own dropped into assets/music/<mood>/ replaces the generated bed.

SFX kinds (all 48 kHz mono float32):
  bell       temple ghanta: inharmonic partials, long decay      (title / outro)
  bell_soft  smaller, lower bell                                  (verse plaque)
  conch      shankh: breathy brass-like tone with a rising bend   (armies)
  whoosh     swept noise                                          (scene changes)
  boom       deep drum hit with a pitch drop                      (emphasis)
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import wave
from pathlib import Path

import numpy as np

from agent.util import ffmpeg

SR = 48000
_rng = np.random.default_rng(7)


def _t(sec: float) -> np.ndarray:
    return np.arange(int(sec * SR), dtype=np.float32) / SR


def _norm(x: np.ndarray, peak: float = 0.9) -> np.ndarray:
    return (x * (peak / max(float(np.abs(x).max()), 1e-9))).astype(np.float32)


def _lowpass(x: np.ndarray, cutoff: np.ndarray | float) -> np.ndarray:
    """One-pole low-pass; cutoff may vary per sample (Hz)."""
    a = np.exp(-2 * np.pi * np.broadcast_to(np.asarray(cutoff, np.float32), x.shape) / SR)
    y, prev = np.empty_like(x), 0.0
    for i in range(len(x)):
        prev = (1 - a[i]) * x[i] + a[i] * prev
        y[i] = prev
    return y


def bell(f0: float = 520.0, sec: float = 3.2) -> np.ndarray:
    t = _t(sec)
    partials = [(1.0, 1.0, 1.6), (2.0, 0.55, 1.1), (2.76, 0.4, 0.8), (5.4, 0.22, 0.45), (8.93, 0.1, 0.25)]
    x = sum(a * np.sin(2 * np.pi * f0 * r * t + r) * np.exp(-t / d) for r, a, d in partials)
    x = x * (1 + 0.04 * np.sin(2 * np.pi * 4.2 * t))                     # slow beating
    strike = _rng.standard_normal(len(t)).astype(np.float32) * np.exp(-t / 0.006) * 0.3
    return _norm(x + strike)


def conch(f0: float = 233.0, sec: float = 2.4) -> np.ndarray:
    t = _t(sec)
    bend = f0 * (2 ** ((-1.2 * np.exp(-t / 0.18)) / 12))                 # rises into pitch
    vib = 1 + 0.006 * np.sin(2 * np.pi * 5.2 * t) * np.clip(t / 0.5, 0, 1)
    phase = 2 * np.pi * np.cumsum(bend * vib) / SR
    x = sum((1 / k) * (1.6 if k in (3, 4) else 1) * np.sin(k * phase) for k in range(1, 9))
    breath = _lowpass(_rng.standard_normal(len(t)).astype(np.float32), 2500) * 0.25
    env = np.clip(t / 0.25, 0, 1) * np.clip((sec - t) / 0.6, 0, 1)
    return _norm(_lowpass((x + breath).astype(np.float32), 3200) * env)


def whoosh(sec: float = 0.7) -> np.ndarray:
    t = _t(sec)
    p = t / sec
    noise = _rng.standard_normal(len(t)).astype(np.float32)
    x = _lowpass(noise, 300 + 4200 * np.sin(np.pi * p) ** 2)
    return _norm(x * np.sin(np.pi * p) ** 1.5)


def boom(sec: float = 1.4) -> np.ndarray:
    t = _t(sec)
    f = 45 + 50 * np.exp(-t / 0.08)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.45)
    click = _lowpass(_rng.standard_normal(len(t)).astype(np.float32), 1800) * np.exp(-t / 0.01) * 0.4
    return _norm(x + click)


def heartbeat(beats: int = 6, bpm: float = 62.0) -> np.ndarray:
    """Slow lub-dub pulse for tension."""
    period = 60 / bpm
    t = _t(beats * period + 0.6)
    x = np.zeros_like(t)
    for b in range(beats):
        for off, amp in ((0.0, 1.0), (0.22, 0.7)):
            tt = t - (b * period + off)
            m = tt >= 0
            x[m] += amp * np.sin(2 * np.pi * (52 + 30 * np.exp(-tt[m] / 0.03)) * tt[m]) * np.exp(-tt[m] / 0.09)
    return _norm(x * np.clip(t / 1.5, 0.3, 1))                                # fades in


def wind(sec: float = 5.5) -> np.ndarray:
    t = _t(sec)
    gust = 0.6 + 0.4 * np.sin(2 * np.pi * 0.23 * t) * np.sin(2 * np.pi * 0.11 * t + 1)
    x = _lowpass(_rng.standard_normal(len(t)).astype(np.float32), 350 + 500 * gust)
    return _norm(x * gust * np.clip(t / 1.2, 0, 1) * np.clip((sec - t) / 1.5, 0, 1))


def tick(sec: float = 0.12) -> np.ndarray:
    """Woody clock tick for quiz countdowns: a 1.6 kHz knock plus a short noise click."""
    t = _t(sec)
    env = np.exp(-t * 60)
    knock = np.sin(2 * np.pi * 1600 * t) * env + 0.5 * np.sin(2 * np.pi * 2400 * t) * env
    rng = np.random.default_rng(7)
    click = rng.standard_normal(len(t)) * np.exp(-t * 300) * 0.6
    return _norm((knock + click).astype(np.float32), 0.8)


SFX = {"tick": tick, "bell": bell, "heartbeat": heartbeat, "wind": wind, "bell_soft": lambda: bell(392.0, 2.6), "conch": conch, "whoosh": whoosh, "boom": boom}


# ---------------- music bed ----------------

def tanpura_bed(sec: float, out: Path) -> Path:
    """Tanpura-style drone: Pa, Sa, Sa, low Sa plucked in a 4 s cycle, with a slow swell."""
    strings = [(98.0, 0.0), (130.81, 1.0), (130.81, 2.0), (65.41, 3.0)]
    terms = []
    for f, off in strings:
        env = f"exp(-1.1*mod(t+{4 - off},4))"
        tone = "+".join(f"{1 / k:.2f}*sin(2*PI*{f * k:.2f}*t)" for k in range(1, 6))
        terms.append(f"0.12*{env}*({tone})")
    ffmpeg("-f", "lavfi", "-i", f"aevalsrc='{'+'.join(terms)}':s={SR}:d={sec:.3f}",
           "-af", "tremolo=f=0.25:d=0.3,aecho=0.8:0.7:400|700:0.3|0.2,"
                  f"afade=t=in:d=1.5,afade=t=out:st={max(sec - 1.5, 0):.3f}:d=1.5,aformat=channel_layouts=stereo",
           "-ar", str(SR), str(out))
    return out


def music_bed(root: Path, mood: str, sec: float, out: Path) -> Path:
    d = root / mood
    tracks = sorted(p for p in d.glob("*") if p.suffix in (".wav", ".mp3", ".flac")) if d.is_dir() else []
    if not tracks:
        return tanpura_bed(sec, out)
    src = tracks[int(hashlib.md5(out.parent.name.encode()).hexdigest(), 16) % len(tracks)]
    ffmpeg("-stream_loop", "-1", "-i", str(src), "-t", f"{sec:.3f}",
           "-af", f"afade=t=in:d=1,afade=t=out:st={max(sec - 1.5, 0):.3f}:d=1.5", "-ar", str(SR), "-ac", "2", str(out))
    return out


def music_envelope(bed: Path, spans: list[tuple[float, float, float]], ramp: float = 0.8) -> None:
    """Scale the bed in place: spans of (start, end, gain dB), smoothed with `ramp`-second fades,
    so the music can drop out before a reveal or swell under a big moment."""
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(bed), "-f", "f32le", "-ac", "2",
                          "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).reshape(-1, 2).copy()
    db = np.zeros(len(x), np.float32)
    for a, b, g in spans:
        db[int(a * SR):int(b * SR)] = g
    k = max(1, int(ramp * SR))
    db = np.convolve(np.pad(db, (k // 2, k - k // 2 - 1), mode="edge"), np.ones(k, np.float32) / k, mode="valid")
    x *= (10 ** (db / 20))[:, None]
    tmp = bed.with_suffix(".env.wav")
    with wave.open(str(tmp), "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    tmp.replace(bed)


# ---------------- mixing ----------------

def write_wav(x: np.ndarray, out: Path) -> Path:
    with wave.open(str(out), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return out


def sfx_track(cues: list[tuple[float, str, float]], sec: float, out: Path) -> Path:
    """cues: (time s, kind, gain dB). Returns a mono wav of all effects on one timeline."""
    track = np.zeros(int(sec * SR) + SR, np.float32)
    cache: dict[str, np.ndarray] = {}
    for at, kind, db in cues:
        s = cache.setdefault(kind, SFX[kind]())
        i = max(0, int(at * SR))
        n = min(len(s), len(track) - i)
        if n > 0:
            track[i:i + n] += s[:n] * (10 ** (db / 20))
    return write_wav(track[: int(sec * SR)], out)


def _ff_stderr(*args: str) -> str:
    """Run an ffmpeg analysis pass and return its stderr (where ebur128/loudnorm report)."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-y", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {r.stderr.strip()[-500:]}")
    return r.stderr


def loudness(path: Path) -> dict:
    err = _ff_stderr("-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-")
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", err)
    return {"integrated": float(i[-1]) if i else -70.0, "true_peak": float(tp[-1]) if tp else -70.0}


def loudnorm_two_pass(src: Path, dst: Path, i: float, tp: float, lra: float = 11.0) -> None:
    err = _ff_stderr("-i", str(src), "-af", f"loudnorm=I={i}:TP={tp}:LRA={lra}:print_format=json",
                     "-f", "null", "-")
    m = json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", err, re.S).group(0))
    ffmpeg("-i", str(src), "-af",
           f"loudnorm=I={i}:TP={tp}:LRA={lra}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
           f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:"
           "linear=true", "-ar", str(SR), "-ac", "2", str(dst))


def mix(voice: Path, bed: Path, sfx: Path, out: Path, *, sec: float, music_db: float, sfx_db: float,
        reverb_spans: list[tuple[float, float]], lufs: float, tp: float) -> dict:
    """Voice chain (high-pass, de-ess, gentle compression, temple reverb on the recitation),
    music ducked under the voice, effects on top, then two-pass loudnorm."""
    wet = "+".join(f"between(t,{a:.3f},{b + 0.8:.3f})" for a, b in reverb_spans) or "0"
    graph = (
        f"[0:a]aformat=sample_rates={SR}:channel_layouts=mono,highpass=f=80,deesser=i=0.4,"
        "acompressor=threshold=0.12:ratio=3:attack=8:release=120:makeup=1.6,"
        f"apad,atrim=0:{sec:.3f},asplit=3[dry][rv][key0];"
        f"[rv]aecho=0.8:0.55:70|140|260:0.30|0.20|0.12,volume='if({wet},0.9,0)':eval=frame[wet];"
        "[dry][wet]amix=inputs=2:normalize=0,aformat=channel_layouts=stereo[v];"
        "[key0]aformat=channel_layouts=stereo[key];"
        f"[1:a]aformat=sample_rates={SR}:channel_layouts=stereo,volume={music_db}dB,atrim=0:{sec:.3f}[m];"
        "[m][key]sidechaincompress=threshold=0.02:ratio=6:attack=20:release=400:makeup=1[md];"
        f"[2:a]aformat=sample_rates={SR}:channel_layouts=stereo,volume={sfx_db}dB[fx];"
        "[v][md][fx]amix=inputs=3:duration=first:normalize=0[out]"
    )
    pre = out.with_suffix(".pre.wav")
    ffmpeg("-i", str(voice), "-i", str(bed), "-i", str(sfx), "-filter_complex", graph,
           "-map", "[out]", "-ar", str(SR), str(pre))
    loudnorm_two_pass(pre, out, lufs, tp)
    pre.unlink()
    return loudness(out)
