# AGENTS.md

Repository guidance for coding agents working in **cosmosStudio**—a channel-agnostic pipeline for vertical animated short-form videos.

## Core Principles
- **No LLM in the render loop.** Episodes are data only: `content/<channel>/<id>/authored.yaml` + `remotion/public/recipes/<id>.json`.
- **Zero per-episode renderer code.** `remotion/src/Episode.tsx` dispatches scene types generically from recipe JSON.
- **Keep root docs generic.** Channel-specific conventions (character inventories, voice lexicons, recitation shapes, tone rules) belong under `docs/<channel>/`, `content/<channel>/AGENT.md`, and `style/<channel>/style-sheet.md`—never in root docs.

## Commands
All workflows go through `./run.sh` (channel auto-resolves from `recipe.json` or `content/*/<id>/`, or pass `--channel <ch>`):

```bash
./run.sh doctor                        # verify ffmpeg, node, python, TTS, and MLX tools
./run.sh tests                         # pytest + ruff + tsc + shellcheck
./run.sh list [--<channel>]            # list episodes and render status
./run.sh new [--channel <ch>] <id>     # scaffold authored.yaml + recipe.json
./run.sh clips [--channel <ch>] <id>   # generate/cache mflux keyframes + ltx-2-mlx clips
./run.sh [--channel <ch>] <id>         # full pipeline: voice -> mix -> clips -> Remotion -> MP4
./run.sh --keep-voice <id>             # re-mix + re-render without regenerating voice
./run.sh web                           # FastAPI dashboard at http://localhost:3000
```

## Pipeline Architecture
```text
authored.yaml + recipe.json
  -> bin/regen-voice.py   (Parler / Kokoro / F5-TTS + Whisper word timings -> voice.wav, timings.json)
  -> bin/mix-audio.py     (resolve "cue"s -> recipe times; music bed, SFX, -14 LUFS -> mix.wav)
  -> bin/gen-clips.py     (sequential mflux keyframes + ltx-2-mlx clips for ai_video scenes)
  -> npx remotion render  (Episode.tsx composition -> out/<id>.mp4)
  -> ffmpeg               (faststart remux -> remotion-<id>.mp4 + outro/teaser -> final-<id>.mp4)
```

## Hard Invariants
- **Do not add per-episode code to `remotion/src/Root.tsx`.** `Root.tsx` exposes generic `Episode`, `SubscribeCTA`, and `NextTeaser` compositions driven by `--props` from `bin/render-verse`.
- **Keep `ai_video` generation sequential.** Never run `ltx-2-mlx` or `mflux-generate` concurrently with TTS/Whisper or multi-worker Remotion on unified-memory laptops; enforce `480×832` (divisible by 32) and `8k + 1` frames (`25..145`).
- **Validate before finishing.** Run `./run.sh tests` after any edit to Python, TypeScript, recipes, or `authored.yaml`.

## Repository Map
- `run.sh`, `bin/` — CLI entry points (`render-verse`, `regen-voice.py`, `mix-audio.py`, `gen-clips.py`)
- `agent/` — shared Pydantic schemas (`models.py`), channel resolver (`channels.py`), media helpers (`util.py`)
- `providers/` — TTS (`indic_parler.py`, `kokoro_tts.py`, `f5_tts.py`), STT (`whisper_stt.py`), audio FX (`audio_fx.py`), image/video (`mflux_image.py`, `ltx_video.py`)
- `remotion/src/` — `Episode.tsx` (`GitaShort.tsx` re-exports for compatibility), `recipe.ts`, `RiggedSvg.tsx`, `Captions.tsx`, `SubscribeCTA.tsx`, `NextTeaser.tsx`, `Root.tsx`
- `config/` — `providers.yaml` and per-channel profiles (`config/channels/<channel>.yaml`)
- `style/<channel>/` — SVG rigs, `style-sheet.md`, brand logo (`images/` keyframes are gitignored)
- `content/<channel>/` — gitignored `authored.yaml` inputs and rendered outputs
- `remotion/public/recipes/` — gitignored per-episode scene plans (`./run.sh new` creates them)
- `web/` — optional FastAPI dashboard

## Extending the Studio
- **New scene type:** add props + union member in `remotion/src/recipe.ts` and `agent/models.py`, render component + `SceneDispatch` case in `remotion/src/Episode.tsx`, and document in `development.md`.
- **New channel:** add `config/channels/<ch>.yaml`, `style/<ch>/style-sheet.md` (+ `svg/` or `images/`), `docs/<ch>/README.md`, and scaffold episodes via `./run.sh new --channel <ch> <id>`.

## Further Reading
- [README.md](README.md) — overview and quick start
- [setup.md](setup.md) — machine setup and dependencies
- [development.md](development.md) — authoring episodes, scene types, and assets
- [run.md](run.md) — CLI subcommand reference
- Channel docs under `docs/<channel>/README.md` and `content/<channel>/AGENT.md`
