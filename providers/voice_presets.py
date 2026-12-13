"""Shared voice catalog and preset sample generator ("This is a sample voice speaking").

Used by both `bin/gen-voice-samples.py` and `web/app.py` so CLI and UI share
the exact same speaker list, placeholder line, and preset WAV cache paths.
"""
from __future__ import annotations

import shutil
import wave
from pathlib import Path
from typing import Any

import yaml

SAMPLE_TEXT = "Hello! This is a sample voice speaking, ready to narrate your next short video."

DEFAULT_PARLER_BASE = (
    "The recording is of very high quality, with very clear audio and the voice sounding close up."
)

PARLER_SPEAKERS: list[dict[str, str]] = [
    {
        "id": "Divya",
        "gender": "female",
        "note": "Expressive Indian English / Hindi storyteller",
        "tone": "warm",
    },
    {
        "id": "Raghav",
        "gender": "male",
        "note": "Deep calm Indian English narrator (Gita default)",
        "tone": "calm",
    },
    {
        "id": "Kabir",
        "gender": "male",
        "note": "Energetic animated Indian English storyteller",
        "tone": "joyful",
    },
    {
        "id": "Mary",
        "gender": "female",
        "note": "Bright enthusiastic English storyteller",
        "tone": "joyful",
    },
    {
        "id": "Thoma",
        "gender": "male",
        "note": "Crisp cheerful English narrator",
        "tone": "joyful",
    },
    {
        "id": "Aryan",
        "gender": "male",
        "note": "Warm joyful Indian English narrator",
        "tone": "warm",
    },
    {
        "id": "Rohit",
        "gender": "male",
        "note": "Warm expressive Indian English / Hindi",
        "tone": "warm",
    },
    {
        "id": "Aman",
        "gender": "male",
        "note": "Steady reverent chanter",
        "tone": "grave",
    },
]

PARLER_TONES: dict[str, str] = {
    "warm": "expressively with gentle wonder and warmth, animated and clear",
    "calm": "calmly, like a storyteller, slightly expressive, at a moderate pace",
    "hushed": "in a soft, hushed, intimate voice, as if sharing a secret",
    "joyful": "enthusiastically and cheerfully, smiling with lively pitch variation",
    "grave": "slowly and gravely, in a heavy, reverent voice",
    "tense": "with tension and urgency, expressive, at a moderate pace",
}

CURATED_KOKORO_VOICES: list[dict[str, str]] = [
    {"id": "hf_alpha", "gender": "female", "note": "Hindi-English warm female"},
    {"id": "hf_beta", "gender": "female", "note": "Hindi-English clear female"},
    {"id": "hm_omega", "gender": "male", "note": "Hindi-English warm male"},
    {"id": "hm_psi", "gender": "male", "note": "Hindi-English deep male"},
    {"id": "af_heart", "gender": "female", "note": "Warm expressive US female"},
    {"id": "af_bella", "gender": "female", "note": "Bright energetic US female"},
    {"id": "af_nova", "gender": "female", "note": "Clear modern US female"},
    {"id": "af_sky", "gender": "female", "note": "Youthful light US female"},
    {"id": "am_adam", "gender": "male", "note": "Deep confident US male"},
    {"id": "am_puck", "gender": "male", "note": "Lively youthful US male"},
    {"id": "bf_emma", "gender": "female", "note": "Warm British female"},
    {"id": "bm_fable", "gender": "male", "note": "Storybook British male"},
]


def presets_dir(repo: Path) -> Path:
    return repo / "content" / "tts_auditions" / "presets"


def preset_path(repo: Path, adapter: str, voice_id: str) -> Path:
    return presets_dir(repo) / adapter / f"{voice_id}.wav"


def kokoro_voice_list(repo: Path) -> list[dict[str, str]]:
    """Return curated Kokoro voices plus any extra voices found in voices-v1.0.bin."""
    by_id = {v["id"]: dict(v) for v in CURATED_KOKORO_VOICES}
    voices_bin = repo / "data/models/voices-v1.0.bin"
    model_onnx = repo / "data/models/kokoro-v1.0.onnx"
    if voices_bin.is_file() and model_onnx.is_file():
        try:
            from kokoro_onnx import Kokoro

            for vid in sorted(Kokoro(str(model_onnx), str(voices_bin)).get_voices()):
                if vid not in by_id:
                    lang_tag = vid[:2]
                    gender = "female" if len(vid) > 1 and vid[1] == "f" else "male"
                    by_id[vid] = {
                        "id": vid,
                        "gender": gender,
                        "note": f"Kokoro voice ({lang_tag})",
                    }
        except Exception:
            pass
    ordered = list(CURATED_KOKORO_VOICES) + [
        v for k, v in by_id.items() if k not in {c["id"] for c in CURATED_KOKORO_VOICES}
    ]
    return ordered


def f5_voice_list(repo: Path) -> list[dict[str, str]]:
    prov = yaml.safe_load((repo / "config/providers.yaml").read_text()) or {}
    sample = (prov.get("tts") or {}).get("free", {}).get("sample", "")
    label = Path(sample).name if sample else "ref_sample.wav"
    return [
        {
            "id": "default",
            "gender": "custom",
            "note": f"Zero-shot clone from {label}",
        }
    ]


def wav_duration(path: Path) -> float:
    with wave.open(str(path)) as w:
        return round(w.getnframes() / w.getframerate(), 2)


def generate_preset_sample(
    repo: Path,
    adapter: str,
    voice_id: str,
    *,
    force: bool = False,
) -> Path:
    """Generate and cache one standard preset WAV under `content/tts_auditions/presets/`."""
    out = preset_path(repo, adapter, voice_id)
    if out.is_file() and not force:
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    prov = yaml.safe_load((repo / "config/providers.yaml").read_text()) or {}
    tts_free = (prov.get("tts") or {}).get("free", {})

    if adapter == "kokoro":
        model_onnx = repo / tts_free.get("model", "data/models/kokoro-v1.0.onnx")
        voices_bin = repo / tts_free.get("voices", "data/models/voices-v1.0.bin")
        if not (model_onnx.is_file() and voices_bin.is_file()):
            raise FileNotFoundError("Kokoro model files missing under data/models/")
        import soundfile as sf
        from kokoro_onnx import Kokoro

        k = Kokoro(str(model_onnx), str(voices_bin))
        audio, sr = k.create(SAMPLE_TEXT, voice=voice_id, speed=1.05, lang="en-gb")
        sf.write(out, audio, sr)
        return out

    if adapter == "parler":
        parler_py = Path(tts_free.get("python", "")).expanduser()
        if not parler_py.is_file():
            raise FileNotFoundError(f"Parler venv python not found: {parler_py}")
        from providers.audio_fx import write_wav
        from providers.indic_parler import ParlerTTS

        meta = next((s for s in PARLER_SPEAKERS if s["id"] == voice_id), None)
        tone_key = meta["tone"] if meta else "warm"
        tone_desc = PARLER_TONES.get(tone_key, PARLER_TONES["warm"])
        desc = f"{voice_id} speaks {tone_desc}. {DEFAULT_PARLER_BASE}"
        tts = ParlerTTS(parler_py, cache=presets_dir(repo) / "parler_cache")
        clips = tts.render([(SAMPLE_TEXT, desc)], [0])
        write_wav(clips[0], out)
        return out

    if adapter == "f5_tts":
        sample = repo / tts_free.get("sample", "")
        if not sample.is_file():
            raise FileNotFoundError(f"F5 reference sample missing: {sample}")
        try:
            from providers.f5_tts import F5TTS

            F5TTS(
                sample=sample,
                ref_text="",
                device=tts_free.get("device", "mps"),
                speed=1.05,
            ).synthesize(SAMPLE_TEXT, out)
        except Exception:
            # Fallback to the clean reference recording if optional .[f5] isn't installed
            shutil.copy2(sample, out)
        return out

    raise ValueError(f"Unsupported TTS adapter: {adapter!r}")


def attach_sample_urls(
    repo: Path, adapter: str, items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Attach `sample_url` to each voice entry when its preset WAV exists on disk."""
    out: list[dict[str, Any]] = []
    for item in items:
        vid = item["id"]
        p = preset_path(repo, adapter, vid)
        out.append(
            {
                **item,
                "sample_url": f"/preset-samples/{adapter}/{vid}.wav" if p.is_file() else None,
            }
        )
    return out
