"""Pre-generate standard voice preset samples ("This is a sample voice speaking").

Usage:
    python bin/gen-voice-samples.py [--adapter all|parler|kokoro|f5_tts] [--all-kokoro] [--force]

Writes WAV files under `content/tts_auditions/presets/<adapter>/<voice>.wav`
so the Voice Studio UI (`./run.sh web`) plays every voice instantaneously.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from providers.voice_presets import (  # noqa: E402
    CURATED_KOKORO_VOICES,
    DEFAULT_PARLER_BASE,
    PARLER_SPEAKERS,
    PARLER_TONES,
    SAMPLE_TEXT,
    f5_voice_list,
    generate_preset_sample,
    kokoro_voice_list,
    preset_path,
    presets_dir,
)


def _batch_parler(force: bool) -> None:
    import yaml

    prov = yaml.safe_load((REPO / "config/providers.yaml").read_text()) or {}
    parler_py = Path((prov.get("tts") or {}).get("free", {}).get("python", "")).expanduser()
    if not parler_py.is_file():
        print(f"  [parler] skipped (venv missing: {parler_py})")
        return

    from providers.audio_fx import write_wav
    from providers.indic_parler import ParlerTTS

    todo = [
        sp
        for sp in PARLER_SPEAKERS
        if force or not preset_path(REPO, "parler", sp["id"]).is_file()
    ]
    if not todo:
        print("  [parler] all preset samples already cached")
        return

    print(f"  [parler] generating {len(todo)} speaker sample(s) in one model load...")
    items = []
    for sp in todo:
        tone_desc = PARLER_TONES.get(sp["tone"], PARLER_TONES["warm"])
        desc = f"{sp['id']} speaks {tone_desc}. {DEFAULT_PARLER_BASE}"
        items.append((SAMPLE_TEXT, desc))

    tts = ParlerTTS(parler_py, cache=presets_dir(REPO) / "parler_cache")
    clips = tts.render(items, [0] * len(items))
    for sp, clip in zip(todo, clips, strict=True):
        out = preset_path(REPO, "parler", sp["id"])
        out.parent.mkdir(parents=True, exist_ok=True)
        write_wav(clip, out)
        print(f"    -> {out.relative_to(REPO)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", default="all", choices=["all", "parler", "kokoro", "f5_tts"])
    ap.add_argument("--all-kokoro", action="store_true", help="include all 50+ Kokoro voices")
    ap.add_argument("--force", action="store_true", help="overwrite existing preset WAVs")
    args = ap.parse_args()

    if args.adapter in ("all", "kokoro"):
        voices = kokoro_voice_list(REPO) if args.all_kokoro else CURATED_KOKORO_VOICES
        for v in voices:
            try:
                p = generate_preset_sample(REPO, "kokoro", v["id"], force=args.force)
                print(f"  [kokoro] {v['id']} -> {p.relative_to(REPO)}")
            except Exception as exc:
                print(f"  [kokoro] {v['id']} skipped: {exc}")

    if args.adapter in ("all", "parler"):
        try:
            _batch_parler(args.force)
        except Exception as exc:
            print(f"  [parler] skipped: {exc}")

    if args.adapter in ("all", "f5_tts"):
        for v in f5_voice_list(REPO):
            try:
                p = generate_preset_sample(REPO, "f5_tts", v["id"], force=args.force)
                print(f"  [f5_tts] {v['id']} -> {p.relative_to(REPO)}")
            except Exception as exc:
                print(f"  [f5_tts] {v['id']} skipped: {exc}")


if __name__ == "__main__":
    main()
