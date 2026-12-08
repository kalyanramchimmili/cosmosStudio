"""TTS + Whisper for any verse. Called by bin/render-verse.

Usage:  python bin/regen-voice.py <VERSE_ID>
Expects content/gita/<VERSE_ID>/authored.yaml; writes voice.wav, timings.json,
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


if len(sys.argv) != 2:
    sys.exit("usage: python bin/regen-voice.py <VERSE_ID>")
verse_id = sys.argv[1]
JOB = REPO / "content/gita" / verse_id
if not (JOB / "authored.yaml").exists():
    sys.exit(f"missing: {JOB}/authored.yaml")

ch = yaml.safe_load((REPO / "config/channels/gita.yaml").read_text())
voice_cfg = ch["voice"]
ipa = voice_cfg.get("ipa") or {}
speed = float(voice_cfg.get("speed", 1.0))

prov = yaml.safe_load((REPO / "config/providers.yaml").read_text())
tts_free = prov["tts"]["free"]
adapter = tts_free.get("adapter", "kokoro")

authored = yaml.safe_load((JOB / "authored.yaml").read_text())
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
            sys.exit(f"    unknown tone {{{tone}}}: add it to voice.parler.tones in gita.yaml")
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
    from providers.whisper_stt import align

    judge = WhisperSTT(model="small.en", compute_type="int8")
    lexr = {v.lower(): k for k, v in lex.items()}  # respelled token -> real name

    def scorer(text: str, clip) -> float:
        tmp = JOB / "take.tmp.wav"
        write_wav(clip, tmp)
        heard = judge.transcribe(tmp)
        tmp.unlink()
        words = [lexr.get(re.sub(r"\W", "", w).lower(), w) for w in text.split()]
        timed, ratio = align(words, heard)
        score = (
            2 * ratio * len(words) / (len(words) + len(heard))
        )  # penalises skipped AND extra words
        return score, [(w.start, w.end) for w in timed] if len(timed) == len(words) else None

    write_wav(tts.narrate([(v, t) for v, _, t in segs], describe, scorer=scorer), english)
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

print("    [stt] Whisper small.en int8")
stt = WhisperSTT(model="small.en", compute_type="int8", min_match=0.70)
timings, _ = stt.word_timings(english, spoken)
print(f"    [stt] {len(timings.words)} word timings, {timings.duration:.3f}s")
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
pre_sloka = REPO / "content" / "gita" / "_slokas" / f"{verse_id}-sloka-f5_tts.wav"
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
        split_t = timings.words[K - 1].end
        split_i = int(split_t * SR)
        pre_audio = en[:split_i]
        main_audio = en[split_i:]
        main_old_start = timings.words[K].start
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
        WordTiming(**{
            **w,
            "start": round(w["start"] + rec_offset, 3),
            "end": round(w["end"] + rec_offset, 3),
        })
        for w in rwords
    ]
    main_words = [
        w.model_copy(update={
            "start": round(w.start + shift_main, 3),
            "end": round(w.end + shift_main, 3),
        })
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
    m = re.match(r"^(bg-\d+)-(\d+)(?:-(\d+))?$", verse_id)
    if m:
        prefix = m.group(1)
        last = int(m.group(3)) if m.group(3) else int(m.group(2))
        content_dir = REPO / "content/gita"
        next_vid = next((d.name for d in sorted(content_dir.iterdir())
                         if d.is_dir() and d.name.startswith(f"{prefix}-{last + 1:02d}")
                         and (d / "authored.yaml").exists()), None)
        nyaml = (content_dir / next_vid / "authored.yaml") if next_vid else None
        if nyaml and nyaml.exists():
            na = yaml.safe_load(nyaml.read_text())
            title = (((na.get("metadata") or {}).get("youtube") or {}).get("title") or "")
            if not title:
                hooks = (na.get("script") or {}).get("hook_variants") or []
                title = hooks[0]["text"] if hooks else ""
            if title:
                # Strip "Gita X.Y[-Z]:" prefix — teaser already implies "next verse"
                tts_title = re.sub(
                    r"^Gita\s+\d+\.\d+(?:[–\-]\d+)?\s*[:,]?\s*",
                    "", title, flags=re.IGNORECASE,
                )
                # Parler reads ":" as "colon" and stumbles on em-dashes — normalise both
                tts_title = tts_title.replace(":", ",").replace("—", ",").replace("–", ",")
                tts_title = tts_title.rstrip(".") + "."
                lines_raw = {
                    "yt": f"In the next verse we will see how {tts_title} "
                          "Subscribe for next verse.",
                    "ig": f"In the next verse we will see how {tts_title} "
                          "Follow for next verse.",
                }
                # Apply the same Parler respell lexicon the main narration uses so hard
                # names (Duryodhana, Dronacharya, …) sound identical in the teaser.
                lines = {k: respell(v, lex) for k, v in lines_raw.items()}
                tdesc = describe(narrator[0])
                tclips = tts.render(
                    [(lines["yt"], tdesc), (lines["ig"], tdesc)], [0, 1],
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
                print(
                    f"    [teaser] 2 voices generated from {next_vid}, "
                    "EQ+loudness matched to main"
                )

write_json(JOB / "timings.json", timings)
write_json(JOB / "voice_parts.json", voice_parts)
print(f"    [done] {JOB}")
