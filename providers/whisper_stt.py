"""Local Whisper (faster-whisper / CTranslate2) word timing, force-aligned to the known script.

Whisper's transcript is never used as caption text: the script is the source of truth.
We transcribe with word timestamps, align its tokens to the script tokens (difflib),
copy timings onto matched script words and interpolate the rest."""
from __future__ import annotations

import difflib
import logging
import re
import subprocess
from pathlib import Path

import numpy as np

from agent.models import Timings, WordTiming
from agent.util import media_duration

log = logging.getLogger("forge")


def norm(w: str) -> str:
    w = w.lower().replace("’", "'")
    return re.sub(r"[^a-z0-9']", "", w)


DIGITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]


def spell_digits(heard: list[WordTiming]) -> list[WordTiming]:
    """Whisper writes "verse one point three" as "1 .3" / "1.3": split such tokens into
    spoken words ("one", "point", "three"), sharing the token's time, so they align."""
    out = []
    for h in heard:
        core = h.word.strip(",;:!?\"'")
        if not re.fullmatch(r"\d*(\.\d+)?\.?", core) or not re.search(r"\d", core):
            out.append(h)
            continue
        whole, _, frac = core.rstrip(".").partition(".")
        toks = [DIGITS[int(d)] for d in whole] + (["point"] + [DIGITS[int(d)] for d in frac] if frac else [])
        d = (h.end - h.start) / len(toks)
        out += [WordTiming(word=t, start=round(h.start + k * d, 3), end=round(h.start + (k + 1) * d, 3))
                for k, t in enumerate(toks)]
    return out


def align(script_words: list[str], heard: list[WordTiming]) -> tuple[list[WordTiming], float]:
    """Map heard (whisper) word timings onto script words. Returns (timings, match_ratio)."""
    heard = spell_digits(heard)
    a = [norm(w) for w in script_words]
    b = [norm(h.word) for h in heard]
    out: list[WordTiming | None] = [None] * len(a)
    matched = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                h = heard[j1 + k]
                out[i1 + k] = WordTiming(word=script_words[i1 + k], start=h.start, end=h.end)
            matched += i2 - i1
        elif tag == "replace" and j2 > j1:
            # e.g. "1518" heard as "fifteen eighteen": spread the heard span over the script words
            s, e = heard[j1].start, heard[j2 - 1].end
            n = i2 - i1
            for k in range(n):
                out[i1 + k] = WordTiming(word=script_words[i1 + k], start=round(s + (e - s) * k / n, 3),
                                         end=round(s + (e - s) * (k + 1) / n, 3))
    # interpolate gaps (script words whisper didn't hear) between known neighbours
    i = 0
    while i < len(out):
        if out[i] is not None:
            i += 1
            continue
        j = i
        while j < len(out) and out[j] is None:
            j += 1
        s = out[i - 1].end if i > 0 else (out[j].start - 0.25 * (j - i) if j < len(out) else 0.0)
        e = out[j].start if j < len(out) else s + 0.3 * (j - i)
        s = max(s, 0.0)
        n = j - i
        for k in range(n):
            out[i + k] = WordTiming(word=script_words[i + k], start=round(s + (e - s) * k / n, 3),
                                    end=round(s + (e - s) * (k + 1) / n, 3))
        i = j
    res = [w for w in out if w is not None]
    # enforce monotonic starts (whisper occasionally overlaps adjacent words)
    for k in range(1, len(res)):
        if res[k].start < res[k - 1].start:
            res[k] = res[k].model_copy(update={"start": res[k - 1].start})
    return res, matched / max(len(a), 1)


def snap_onsets(words: list[WordTiming], pcm: np.ndarray, sr: int = 16000,
                rel_db: float = -32.0) -> list[WordTiming]:
    """Whisper is least precise on words after silence (incl. the first word). Move each word's
    start to the first 10 ms frame above `rel_db` (vs peak) between the previous word's end and
    this word's end. Within continuous speech the window is ~empty, so starts barely move."""
    hop = sr // 100
    env = np.abs(pcm[: len(pcm) // hop * hop]).reshape(-1, hop).max(axis=1)
    thr = env.max() * 10 ** (rel_db / 20)
    out, prev_end = [], 0.0
    for w in words:
        lo, hi = int(prev_end * 100), max(int(w.end * 100), int(prev_end * 100) + 1)
        loud = np.nonzero(env[lo:hi] >= thr)[0]
        start = w.start
        if len(loud):
            onset = (lo + loud[0]) / 100
            if abs(onset - w.start) > 0.03:
                start = round(min(max(onset, prev_end), w.end - 0.05), 3)
        out.append(w.model_copy(update={"start": start}))
        prev_end = max(prev_end, start, w.end)
    return out


class WhisperSTT:
    name = "whisper_local"

    def __init__(self, model: str = "small.en", compute_type: str = "int8", language: str = "en",
                 min_match: float = 0.85):
        self.model_name, self.compute_type, self.language = model, compute_type, language
        self.min_match = min_match
        self._model = None

    def _load(self):
        if self._model is None:
            from faster_whisper import WhisperModel  # heavy import; only when used
            log.info("loading whisper model %s (%s) — first run downloads it", self.model_name, self.compute_type)
            self._model = WhisperModel(self.model_name, device="cpu", compute_type=self.compute_type)
        return self._model

    @staticmethod
    def _pcm16k(audio: Path) -> np.ndarray:
        """Decode with our ffmpeg (avoids faster-whisper's PyAV decoder/version coupling)."""
        raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(audio), "-map", "0:a:0",
                              "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                             capture_output=True, check=True).stdout
        return np.frombuffer(raw, dtype=np.float32).copy()

    def _words(self, pcm: np.ndarray, offset: float, prompt: str | None) -> list[WordTiming]:
        segments, _ = self._load().transcribe(
            pcm, language=self.language, word_timestamps=True, initial_prompt=prompt,
            beam_size=5, vad_filter=False, condition_on_previous_text=False)
        return [WordTiming(word=w.word.strip(), start=round(offset + w.start, 3), end=round(offset + w.end, 3))
                for seg in segments for w in (seg.words or []) if w.word.strip()]

    def transcribe(self, audio: Path, prompt: str | None = None) -> list[WordTiming]:
        pcm = self._pcm16k(audio)
        total = len(pcm) / 16000
        words = self._words(pcm, 0.0, prompt)
        # Whisper sometimes stops early and drops the last segment(s) (seen after a repeated
        # phrase at the end). If the transcript ends > 1 s before the audio, transcribe the rest.
        for _ in range(3):
            last = words[-1].end if words else 0.0
            if total - last < 1.0:
                break
            more = self._words(pcm[int(last * 16000):], last, None)
            if not more:
                break
            log.info("whisper: transcript stopped at %.1fs of %.1fs; resumed, +%d words", last, total, len(more))
            words += more
        return words

    def word_timings(self, audio: Path, text: str) -> tuple[Timings, float]:
        # no initial_prompt: given the script as prompt, Whisper treats it as already spoken and
        # drops the opening sentence (the hook). Alignment to the script handles spelling instead.
        heard = self.transcribe(audio)
        words, ratio = align(text.split(), heard)
        words = snap_onsets(words, self._pcm16k(audio))
        log.info("whisper: %d heard words, %.0f%% of script matched", len(heard), ratio * 100)
        if ratio < self.min_match:
            raise ValueError(f"TTS audio does not match script: only {ratio:.0%} of words aligned "
                             f"(need {self.min_match:.0%}). Heard: {' '.join(h.word for h in heard)[:200]}")
        return Timings(source="whisper", duration=round(media_duration(audio), 3), words=words,
                       match_ratio=round(ratio, 3)), 0.0
