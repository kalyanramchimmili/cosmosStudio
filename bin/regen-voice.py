"""TTS + Whisper for any episode. Called by bin/render-verse.

Usage:  python bin/regen-voice.py <EPISODE_ID> [--channel <ch>]
Expects content/<channel>/<EPISODE_ID>/authored.yaml; writes voice.wav, timings.json,
tts_input.txt and voice_parts.json (recitation span, for the mixer) into the same dir.

TTS adapter comes from config/providers.yaml `tts.free.adapter`:
  kokoro  (default) Kokoro-82M, Apache-2.0 weights -> publishable on a monetised channel.
          Supports a voice cast ([[speaker: text]] in the script), the channel IPA lexicon
          for names, and a Sanskrit recitation of the verse (authored.yaml `recitation:`).
  parler  Indic Parler-TTS (ai4bharat), Apache-2.0 weights -> publishable. Voices are text
          descriptions naming a speaker (gita.yaml voice.parler); reads the verse from Devanagari.
          Runs in its own torch venv (tts.free.python) via providers/parler_worker.py.
  f5_tts  zero-shot clone of a reference clip. CC-BY-NC weights -> non-commercial only."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
os.environ.setdefault("PYTHONHASHSEED", "0")

from agent.channels import channel_config, resolve_channel  # noqa: E402
from agent.models import WordTiming  # noqa: E402
from providers.audio_fx import write_wav  # noqa: E402
from providers.whisper_stt import WhisperSTT  # noqa: E402


def ensure_tls() -> None:
    """Route Python's ssl through the macOS keychain via truststore, so
    HuggingFace downloads work behind corporate TLS-inspection proxies."""
    try:
        import truststore

        truststore.inject_into_ssl()
    except ImportError:
        pass


def write_json(path: Path, obj) -> Path:
    data = obj.model_dump(mode="json") if hasattr(obj, "model_dump") else obj
    path.write_text(json.dumps(data, indent=2))
    return path


def respell(text: str, lexicon: dict) -> str:
    """TTS-only respellings, one token per word so timings map back 1:1."""
    if not lexicon:
        return text
    low = {k.lower(): v for k, v in lexicon.items()}
    out = []
    for w in text.split():
        m = re.match(r"^(\W*)([\w'’-]+?)('s|’s)?(\W*)$", w)
        if m and m.group(2).lower() in low:
            rep = low[m.group(2).lower()]
            if len(rep.split()) != 1:
                raise ValueError(
                    f"pronunciation for {m.group(2)!r} must be one token (use hyphens): {rep!r}"
                )
            w = f"{m.group(1)}{rep}{m.group(3) or ''}{m.group(4)}"
        out.append(w)
    return " ".join(out)


ensure_tls()

SPEAKER_TAG = re.compile(r"\[\[(\w+):\s*(.*?)\]\]", re.S)
SR = 48000


def segments(text: str, narrator: tuple[str, float], cast: dict) -> list[tuple[str, float, str]]:
    """Split `[[speaker: line]]` markup into (kokoro_voice, speed, text) runs."""
    out, pos = [], 0
    for m in SPEAKER_TAG.finditer(text):
        if text[pos : m.start()].strip():
            out.append((*narrator, text[pos : m.start()].strip()))
        if m.group(1) not in cast:
            sys.exit(f"    speaker {m.group(1)!r} is not in voice.cast of gita.yaml")
        c = cast[m.group(1)]
        out.append((c["kokoro_voice"], float(c.get("speed", narrator[1])), m.group(2).strip()))
        pos = m.end()
    if text[pos:].strip():
        out.append((*narrator, text[pos:].strip()))
    return out


def read_pcm(path: Path) -> np.ndarray:
    raw = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(path),
            "-f",
            "f32le",
            "-ac",
            "1",
            "-ar",
            str(SR),
            "-",
        ],
        capture_output=True,
        check=True,
    ).stdout
    return np.frombuffer(raw, np.float32).copy()


def snap_to_voice(words: list, x: np.ndarray, min_gap: float = 0.3) -> int:
    """Whisper stretches a word over a long silence next to it (a {pause 3} countdown made "It"
    last 4 s, so the reveal scene cued 3.5 s early). If a word's span holds a silence of
    min_gap s or more, keep the side the word is on: after the silence when the previous word
    ends a phrase (the pause sits before this word), before it when this word ends one, else
    the side with more voice. Returns words fixed."""
    hop = int(0.02 * SR)
    n = len(x) // hop
    rms = np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
    voiced = 20 * np.log10(rms / (rms.max() + 1e-12)) > -40
    fixed = 0
    for i, w in enumerate(words):
        a, b = int(w.start / 0.02), min(int(w.end / 0.02), n)
        if b - a < min_gap / 0.02:
            continue
        v = voiced[a:b]
        best, run, k0 = (0, 0), 0, 0  # longest silent run (start, length) in frames
        for k, on in enumerate(v):
            run = 0 if on else run + 1
            if run == 1:
                k0 = k
            if run > best[1]:
                best = (k0, run)
        if best[1] * 0.02 < min_gap:
            continue
        s0, s1 = a + best[0], a + best[0] + best[1]
        prev_ends = i > 0 and words[i - 1].word.rstrip("\"')")[-1:] in ".?!,;:"
        this_ends = w.word.rstrip("\"')")[-1:] in ".?!,;:"
        after = prev_ends or (not this_ends and voiced[s1:b].sum() >= voiced[a:s0].sum())
        if after:
            w.start = round(s1 * 0.02 - 0.03, 3)
        else:
            w.end = round(s0 * 0.02 + 0.05, 3)
        fixed += 1
    return fixed


def cut_unscripted(words: list, x: np.ndarray, min_len: float = 0.8) -> tuple[np.ndarray, list]:
    """Parler sometimes says a line twice or babbles at a passage's end ("Here, the king goes
    to them." came out twice). Whisper's alignment leaves that speech with no script word, so
    it plays uncaptioned. Cut any voiced stretch of min_len s or more that lies wholly in a
    gap between two script words (or after the last), and shift the later words back.
    Returns the new audio and the cuts [(start, end), ...]."""
    hop = int(0.02 * SR)
    n = len(x) // hop
    rms = np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
    voiced = 20 * np.log10(rms / (rms.max() + 1e-12)) > -40
    cuts = []
    ends = [w.end for w in words]
    starts = [w.start for w in words[1:]] + [n * 0.02]
    for k, (gap_a, gap_b) in enumerate(zip(ends, starts)):
        a, b = int((gap_a + 0.1) / 0.02), int((gap_b - 0.1) / 0.02)
        on = np.nonzero(voiced[a:b])[0]
        tail = (
            k == len(ends) - 1
        )  # after the last script word nothing is wanted: cut short bits too
        if b - a <= 0 or len(on) * 0.02 < (0.3 if tail else min_len):
            continue
        r0, r1 = (a + on[0]) * 0.02 - 0.02, (a + on[-1] + 1) * 0.02 + 0.05
        cuts.append((round(r0, 3), round(r1, 3)))
    for r0, r1 in reversed(cuts):
        x = np.concatenate([x[: int(r0 * SR)], x[int(r1 * SR) :]])
        d = r1 - r0
        for w in words:
            if w.start >= r1:
                w.start, w.end = round(w.start - d, 3), round(w.end - d, 3)
    return x, cuts


def tighten_gaps(
    words: list, x: np.ndarray, max_gap: float, keep: list[float] | None = None
) -> tuple[np.ndarray, float]:
    """Parler sometimes stretches the silence between sentences past a second, which drags the
    story and pushes a Short over 60 s. Shorten any silent gap between two script words to
    max_gap s, plus keep[i] s before word i (the authored {pause}, so beats still breathe).
    Cuts come from the gap's middle and are skipped if they would touch voice at either end.
    Returns the new audio and the seconds removed."""
    hop = int(0.02 * SR)
    n = len(x) // hop
    rms = np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
    voiced = 20 * np.log10(rms / (rms.max() + 1e-12)) > -40
    cuts = []
    for i, (a, b) in enumerate(zip(words, words[1:]), 1):
        cap = max_gap + (keep[i] if keep and i < len(keep) else 0.0)
        excess = b.start - a.end - cap
        if excess < 0.04:
            continue
        r0 = a.end + cap / 2
        r1 = r0 + excess
        # never cut at a word's edge; a short blip mid-gap (a breath or a half-said syllable
        # too short for cut_unscripted) goes with the silence around it
        i0, i1 = int(r0 / 0.02), int(r1 / 0.02)
        if voiced[i0 : i0 + 5].any() or voiced[max(i1 - 4, i0) : i1 + 1].any():
            continue
        cuts.append((r0, r1))
    for r0, r1 in reversed(cuts):
        x = np.concatenate([x[: int(r0 * SR)], x[int(r1 * SR) :]])
        d = r1 - r0
        for w in words:
            if w.start >= r1:
                w.start, w.end = round(w.start - d, 3), round(w.end - d, 3)
    return x, sum(r1 - r0 for r0, r1 in cuts)


def trim(x: np.ndarray, rel_db: float = -40.0) -> np.ndarray:
    thr = np.abs(x).max() * 10 ** (rel_db / 20)
    idx = np.nonzero(np.abs(x) > thr)[0]
    return x[max(idx[0] - 480, 0) : idx[-1] + 2400] if len(idx) else x


def recite(tts, rec: dict, voice: str, tmp: Path) -> tuple[np.ndarray, list[dict]]:
    """The shloka pada by pada from hand-written IPA (the phonemizer mangles Sanskrit).
    Word timings inside a pada are proportional to phoneme length."""
    speed, lang = float(rec.get("speed", 0.85)), rec.get("lang", "hi")
    lead, pada_gap, half_gap, tail = 0.3, 0.25, 0.5, 0.6
    parts, words, t = [np.zeros(int(lead * SR), np.float32)], [], lead
    for i, p in enumerate(rec["padas"]):
        audio, sr = tts.phonemes(" ".join(w["ph"] for w in p["words"]) + ".", speed, lang, voice)
        tts._write(audio, sr, tmp)
        clip = trim(read_pcm(tmp))
        d = len(clip) / SR
        weights = [len(re.sub(r"[ˈˌ ]", "", w["ph"])) for w in p["words"]]
        acc = t
        for w, wt in zip(p["words"], weights):
            span = d * wt / sum(weights)
            words.append({"word": w["iast"], "start": round(acc, 3), "end": round(acc + span, 3)})
            acc += span
        gap = pada_gap if i % 2 == 0 else (half_gap if i < len(rec["padas"]) - 1 else tail)
        parts += [clip, np.zeros(int(gap * SR), np.float32)]
        t += d + gap
    tmp.unlink(missing_ok=True)
    return np.concatenate(parts), words


ap = argparse.ArgumentParser()
ap.add_argument("verse_id")
ap.add_argument("--channel", default=None)
_args = ap.parse_args()

verse_id = _args.verse_id
channel = resolve_channel(REPO, verse_id, _args.channel)
JOB = REPO / "content" / channel / verse_id
if not (JOB / "authored.yaml").exists():
    sys.exit(f"missing: {JOB}/authored.yaml")

ch = channel_config(REPO, channel)
voice_cfg = ch["voice"]
ipa = voice_cfg.get("ipa") or {}
speed = float(voice_cfg.get("speed", 1.0))

prov = yaml.safe_load((REPO / "config/providers.yaml").read_text())
tts_free = prov["tts"]["free"]
adapter = voice_cfg.get("adapter") or tts_free.get("adapter", "kokoro")

authored = yaml.safe_load((JOB / "authored.yaml").read_text())
if authored.get("script"):
    s = authored["script"]
    # Hook plays FIRST (before the Sanskrit recitation) so the reel has a reason to stay
    # in the first 2 seconds. See the recitation-handling block below for the splice.
    _hook = s["hook_variants"][0]["text"]
    _opener = authored.get("opener", "")
    parts = [
        _hook,
        _opener,
        s["setup"],
        *s["beats"],
        s["payoff"],
        s["loop_line"],
    ]
elif authored.get("narration"):
    _hook = ""
    _opener = ""
    parts = [authored["narration"]]
else:
    sys.exit(f"authored.yaml must define either `script:` or `narration:`: {JOB}/authored.yaml")
marked = re.sub(r"\s+", " ", " ".join(p.strip().replace("\n", " ") for p in parts if p)).strip()
TONE_TAG = re.compile(
    r"\{\w+(?:\s+[\d.]+)?\}"
)  # {hushed} {pause 0.6}: Parler delivery; stripped elsewhere


def untag(t: str) -> str:
    return re.sub(r"\s+", " ", TONE_TAG.sub(" ", t)).strip()


original = untag(SPEAKER_TAG.sub(lambda m: m.group(2), marked))

pcfg = voice_cfg.get("parler") or {}
if adapter == "parler":
    # voice = a text description; [[speaker:]] lines use parler.cast[speaker] or the narrator
    # voice = a tone name; describe(tone) builds the Parler description for the named speaker
    # Parler-only respell: the shared voice.pronunciations is Kokoro-shaped and hurts Parler
    lex = pcfg.get("respell") or {}
    narrator = (pcfg.get("default_tone", "calm"), speed)
    cast = {
        k: {"kokoro_voice": (pcfg.get("cast") or {}).get(k, narrator[0])}
        for k in {m.group(1) for m in SPEAKER_TAG.finditer(marked)}
    }

    def describe(tone: str) -> str:
        if tone not in pcfg["tones"]:
            sys.exit(f"    unknown tone {{{tone}}}: add it to voice.parler.tones in {channel}.yaml")
        return f"{pcfg['speaker']} speaks {pcfg['tones'][tone]}. {pcfg['base']}"
else:
    # respellings only for words the IPA lexicon doesn't already cover (Kokoro); all of them for F5
    lex = {
        k: v
        for k, v in (voice_cfg.get("pronunciations") or {}).items()
        if adapter != "kokoro" or k.lower() not in {w.lower() for w in ipa}
    }
    narrator = (voice_cfg.get("kokoro_voice", "hm_omega"), speed)
    cast = voice_cfg.get("cast") or {}
segs = [(v, sp, respell(t, lex)) for v, sp, t in segments(marked, narrator, cast)]
if adapter != "parler":
    segs = [(v, sp, untag(t)) for v, sp, t in segs]
spoken = untag(" ".join(t for _, _, t in segs))
(JOB / "tts_input.txt").write_text(spoken + "\n")
print(f"    [respell] {len(spoken.split())} tokens; preview: {spoken[:200]}...")
if len(original.split()) != len(spoken.split()):
    sys.exit(f"    token drift: original={len(original.split())} spoken={len(spoken.split())}")

english = JOB / "voice_en.wav"
rec = authored.get("recitation")
if adapter == "kokoro":
    from providers.kokoro_tts import KokoroTTS

    tts = KokoroTTS(
        REPO / tts_free["model"],
        REPO / tts_free["voices"],
        narrator[0],
        tts_free.get("lang", "en-gb"),
        speed,
        ipa=ipa,
    )
    print(f"    [tts] Kokoro: {len(segs)} segments, voices {sorted({v for v, _, _ in segs})}")
    tts.synthesize_cast(segs, english)
    (JOB / "tts_phonemes.txt").write_text((tts.last_phonemes or "") + "\n")
elif adapter == "parler":
    from providers.indic_parler import ParlerTTS

    tts = ParlerTTS(
        Path(tts_free["python"]).expanduser(),
        tts_free.get("parler_model", "ai4bharat/indic-parler-tts"),
        seed=int(tts_free.get("seed", 0)),
        cache=JOB / "parler_cache",
    )
    print(f"    [tts] Indic Parler-TTS: {len(segs)} segments")
    from providers.whisper_stt import align, spell_digits

    judge = WhisperSTT(model="small.en", compute_type="int8")
    lexr = {v.lower(): k for k, v in lex.items()}  # respelled token -> real name

    def scorer(text: str, clip) -> float:
        tmp = JOB / "take.tmp.wav"
        write_wav(clip, tmp)
        heard = spell_digits(judge.transcribe(tmp))  # count words as spoken, for the penalty
        tmp.unlink()
        words = [lexr.get(re.sub(r"\W", "", w).lower(), w) for w in text.split()]
        timed, ratio = align(words, heard)
        # matched / the longer of script and heard: a skipped word costs as much as an extra
        # one (the old 2n/(n+h) form went easy on skips: 2 dropped words of 43 still scored 98%)
        score = ratio * len(words) / max(len(words), len(heard))
        # questions: Whisper writes "?" only when the pitch rises, so prefer takes heard that way
        asks = [i for i, w in enumerate(words) if w.endswith("?")]
        if asks and len(timed) == len(words):
            ends = {round(h.end, 2) for h in heard if h.word.endswith("?")}
            rising = sum(round(timed[i].end, 2) in ends for i in asks)
            score += 0.03 * rising / len(asks)
        return score, [(w.start, w.end) for w in timed] if len(timed) == len(words) else None

    passage_words = int(pcfg.get("max_words", 65))
    write_wav(
        tts.narrate([(v, t) for v, _, t in segs], describe, scorer=scorer, max_words=passage_words),
        english,
    )
else:
    from providers.f5_tts import F5TTS

    if rec:
        print("    [tts] WARN: recitation needs Kokoro (phonemes); skipped with F5-TTS")
        rec = None
    print(
        f"    [tts] F5-TTS device={tts_free.get('device', 'mps')} speed={speed} "
        "(non-commercial weights)"
    )
    F5TTS(
        sample=REPO / tts_free["sample"],
        ref_text=voice_cfg["sample_text"],
        device=tts_free.get("device", "mps"),
        speed=speed,
    ).synthesize(spoken, english)

# authored.yaml `narration_tempo: 1.06`: speed the narration up (pitch kept) to fit a length
tempo = float(authored.get("narration_tempo") or 1.0)
if tempo != 1.0:
    sped = english.with_suffix(".tempo.wav")
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(english),
            "-filter:a",
            f"atempo={tempo}",
            str(sped),
        ],
        check=True,
    )
    sped.replace(english)
    print(f"    [tempo] narration x{tempo} (pitch kept)")

print("    [stt] Whisper small.en int8")
stt = WhisperSTT(model="small.en", compute_type="int8", min_match=0.70)
timings, _ = stt.word_timings(english, spoken)
print(f"    [stt] {len(timings.words)} word timings, {timings.duration:.3f}s")
if n_snap := snap_to_voice(timings.words, read_pcm(english)):
    print(f"    [stt] {n_snap} word edge(s) moved off a silence onto the voice")
en_x, cuts = cut_unscripted(timings.words, read_pcm(english))
if cuts:
    write_wav(en_x, english)
    timings.duration = round(len(en_x) / SR, 3)
    spans = ", ".join(f"{a:.1f}-{b:.1f}s" for a, b in cuts)
    print(f"    [stt] cut {len(cuts)} unscripted stretch(es) (repeat/babble): {spans}")
if max_gap := authored.get("max_gap"):  # opt-in per verse: cap silences between words
    # authored {pause N} before each word, so a beat break keeps max_gap + N
    keep, acc = [], 0.0
    for tok in re.findall(
        r"\{\w+(?:\s+[\d.]+)?\}|\S+", SPEAKER_TAG.sub(lambda m: m.group(2), marked)
    ):
        if tok.startswith("{"):
            acc += float(m[1]) if (m := re.match(r"\{pause\s+([\d.]+)\}", tok)) else 0.0
        else:
            keep.append(acc)
            acc = 0.0
    if len(keep) != len(timings.words):
        keep = None  # word counts differ (Whisper merged/split a word): no beat-aware caps
    en_x, saved = tighten_gaps(timings.words, read_pcm(english), float(max_gap), keep)
    if saved:
        write_wav(en_x, english)
        timings.duration = round(len(en_x) / SR, 3)
        print(f"    [stt] gaps capped at {max_gap}s: {saved:.2f}s of silence removed")
original_words = original.split()
if len(timings.words) == len(original_words):
    timings.words = [
        w.model_copy(update={"word": sw})
        for w, sw in zip(timings.words, original_words, strict=True)
    ]
else:
    print(
        f"    [captions] WARN: {len(timings.words)} vs {len(original_words)} words "
        "— captions keep respellings"
    )

voice_parts = {"recitation": None, "english_offset": 0.0}
pre_sloka = REPO / "content" / channel / "_slokas" / f"{verse_id}-sloka-f5_tts.wav"
if rec:  # recited verse first, over the title card that shows it in Devanagari
    if pre_sloka.exists():
        ra, rwords, rvoice = read_pcm(pre_sloka), [], f"pre-rendered: {pre_sloka.name}"
    elif adapter == "parler":
        # "narrator" = the narrator's own description, so the chant is the same voice
        rdesc = describe(narrator[0]) if pcfg["recitation"] == "narrator" else pcfg["recitation"]
        rvoice = "parler: " + rdesc[:40] + "..."
        ra, rwords = tts.recite(rec["padas"], rdesc, pcfg.get("recitation_text", "deva"))
    else:
        who = rec.get("speaker")
        rvoice = (voice_cfg.get("cast") or {}).get(who, {}).get("kokoro_voice") if who else None
        ra, rwords = recite(tts, rec, rvoice or narrator[0], JOB / "rec.tmp.wav")
    gap = np.zeros(int(0.45 * SR), np.float32)
    gap_dur = 0.45
    en = read_pcm(english)
    # Hook plays BEFORE the recitation. Split the Parler-generated English at the
    # end of the hook+opener (first K words) and splice:
    #   pre (hook + opener) + gap + recitation + gap + main (setup + beats + ...)
    K = len(untag(_hook).split()) + len(untag(_opener).split())
    if 0 < K < len(timings.words):
        # Extend pre_audio past Whisper's word.end by ~0.15 s to catch trailing
        # consonants (e.g. the "n" tail on "confession") that release after the
        # recognised word boundary. Bound by the first main word's onset so we
        # don't bleed the main's opening phoneme into the pre-chant segment.
        pre_cut = min(timings.words[K - 1].end + 0.15, timings.words[K].start - 0.02)
        pre_audio = en[: int(pre_cut * SR)]
        # Start the main part just before its first word, and shift timings from that same
        # point: splitting at the hook's end left the silence before the first word in the
        # audio but not in the timings, so captions and cuts ran ~0.6 s ahead of the voice.
        main_old_start = max(pre_cut, timings.words[K].start - 0.05)
        main_audio = en[int(main_old_start * SR) :]
    else:
        pre_audio = np.zeros(0, np.float32)
        main_audio = en
        main_old_start = 0.0
    pre_dur = len(pre_audio) / SR
    rec_dur = len(ra) / SR
    rec_offset = pre_dur + gap_dur
    main_new_start = rec_offset + rec_dur + gap_dur
    shift_main = main_new_start - main_old_start
    final_audio = np.concatenate([pre_audio, gap, ra, gap, main_audio])
    write_wav(final_audio, JOB / "voice.wav")
    pre_words = list(timings.words[:K])
    rec_words = [
        WordTiming(
            **{
                **w,
                "start": round(w["start"] + rec_offset, 3),
                "end": round(w["end"] + rec_offset, 3),
            }
        )
        for w in rwords
    ]
    main_words = [
        w.model_copy(
            update={
                "start": round(w.start + shift_main, 3),
                "end": round(w.end + shift_main, 3),
            }
        )
        for w in timings.words[K:]
    ]
    timings.words = pre_words + rec_words + main_words
    timings.duration = round(len(final_audio) / SR, 3)
    voice_parts = {
        "pre_hook": [0.0, round(pre_dur, 3)],
        "recitation": [round(rec_offset, 3), round(rec_offset + rec_dur, 3)],
        "english_offset": round(main_new_start, 3),
        "recitation_words": len(rwords),
    }
    print(
        f"    [recite] {len(rwords)} Sanskrit words, {len(ra) / SR:.1f}s, "
        f"voice {rvoice or narrator[0]}"
    )
else:
    shutil.copy(english, JOB / "voice.wav")

# Teaser outro: one-shot Parler clip per platform (YT / IG) that speaks the next
# verse's title and the platform-specific CTA. render-verse plays this under
# NextTeaser instead of a bell SFX.
if adapter == "parler":
    # Handle both single-verse ids (bg-01-03) and range-verse ids (bg-01-04-06).
    # a variant suffix (bg-01-03-story) is allowed; authored.yaml `next_teaser: {title: ...}`
    # names the next verse when its folder is not on this machine
    m = re.match(r"^(bg-\d+)-(\d+)(?:-(\d+))?(?:-[a-z]\w*)?$", verse_id)
    own_title = (authored.get("next_teaser") or {}).get("title") or ""
    if m:
        prefix = m.group(1)
        last = int(m.group(3)) if m.group(3) else int(m.group(2))
        content_dir = REPO / "content" / channel
        next_vid = next(
            (
                d.name
                for d in sorted(content_dir.iterdir())
                if d.is_dir()
                and d.name.startswith(f"{prefix}-{last + 1:02d}")
                and (d / "authored.yaml").exists()
            ),
            None,
        )
        nyaml = (content_dir / next_vid / "authored.yaml") if next_vid else None
        title, next_vid = own_title, (next_vid if not own_title else "next_teaser")
        if not title and nyaml and nyaml.exists():
            na = yaml.safe_load(nyaml.read_text())
            title = ((na.get("metadata") or {}).get("youtube") or {}).get("title") or ""
            if not title:
                hooks = (na.get("script") or {}).get("hook_variants") or []
                title = hooks[0]["text"] if hooks else ""
        if title:
            # Strip "Gita X.Y[-Z]:" prefix — teaser already implies "next verse"
            tts_title = re.sub(
                r"^Gita\s+\d+\.\d+(?:[–\-]\d+)?\s*[:,]?\s*",
                "",
                title,
                flags=re.IGNORECASE,
            )
            # Parler reads ":" as "colon" and stumbles on em-dashes — normalise both
            tts_title = tts_title.replace(":", ",").replace("—", ",").replace("–", ",")
            tts_title = tts_title.rstrip(".") + "."
            own_say = ((authored.get("next_teaser") or {}).get("say") or "").strip()
            if own_say:  # the script's own end line, then the platform's call to action
                lines_raw = {
                    "yt": f"{own_say} Subscribe so you don't miss it.",
                    "ig": f"{own_say} Follow so you don't miss it.",
                }
            else:
                lead_in = f"In the next verse we will see how {tts_title}"
                lines_raw = {
                    "yt": f"{lead_in} Subscribe for next verse.",
                    "ig": f"{lead_in} Follow for next verse.",
                }
            # Apply the same Parler respell lexicon the main narration uses so hard
            # names (Duryodhana, Dronacharya, …) sound identical in the teaser.
            lines = {k: respell(v, lex) for k, v in lines_raw.items()}
            tdesc = describe(narrator[0])
            tclips = tts.render(
                [(lines["yt"], tdesc), (lines["ig"], tdesc)],
                [0, 1],
            )
            # Match teaser spectrum + loudness to the main narration so the
            # concat sounds continuous.
            from providers.indic_parler import (
                match_eq,
                rms_voiced,
                trim,
                voice_print,
            )

            en_main = read_pcm(english)
            _, ref_lt = voice_print(en_main)
            target_rms = rms_voiced(en_main)
            for (plat, _line), clip in zip(lines.items(), tclips):
                c = trim(clip)
                c = match_eq(c, ref_lt)
                c = c * (target_rms / max(rms_voiced(c), 1e-6))
                write_wav(c, JOB / f"teaser_voice_{plat}.wav")
            print(f"    [teaser] 2 voices generated from {next_vid}, EQ+loudness matched to main")

write_json(JOB / "timings.json", timings)
write_json(JOB / "voice_parts.json", voice_parts)
print(f"    [done] {JOB}")
