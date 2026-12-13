# `./run.sh` command reference

One entry point. Every command below is `./run.sh <something>`.

---

## Render an episode

```bash
./run.sh [--channel <ch>] <episode-id>
```

Full pipeline (channel auto-resolves from `recipe.json` or `content/*/<id>/` when `--channel` is omitted):

1. TTS (`parler` / `kokoro` / `f5_tts`) + Whisper word timings
2. Scene `"cue"` resolution + music bed + SFX + `-14 LUFS` loudnorm
3. Sequential `ai_video` keyframes (`mflux`) and clips (`ltx-2-mlx`), if present
4. Remotion `1080×1920` render + faststart remux + thumbnail capture
5. Optional `next_teaser` / `_outro/subscribe_cta.mp4` concat + YT/IG description generation

**Needs:** `content/<channel>/<id>/authored.yaml` + `remotion/public/recipes/<id>.json` (create both via `./run.sh new`).

**Produces** under `content/<channel>/<id>/`:
- `voice.wav`, `mix.wav`, `timings.json` — audio artefacts
- `remotion-<id>.mp4` — main video, no outro
- `final-<id>.mp4` (or `final-<id>-yt.mp4` + `final-<id>-ig.mp4` when `next_teaser` is set) — packaged final output
- `thumb-<id>.jpg` — `1080×1920` thumbnail frame
- `description-yt.txt` + `description-ig.txt` — ready-to-paste social descriptions + hashtags

---

## Re-render without re-doing the voice

```bash
./run.sh --keep-voice [--channel <ch>] <episode-id>
```

Reuses existing `voice.wav` + `timings.json`, re-runs the mix, clip cache check, Remotion render, packaging, and descriptions. Use after editing visuals, scene cues, or music; do not use after changing spoken words in `authored.yaml`.

---

## Scaffold a new episode

```bash
./run.sh new [--channel <ch>] <episode-id>
```

Writes starter `authored.yaml` + `recipe.json` tailored to the channel's `visual_mode` (`ai_video`, `puppetry`, or `stills`). Idempotent — refuses to overwrite existing files.

```bash
./run.sh new --channel <ch> <episode-id>
```

---

## Generate a keyframe image (`mflux`)

```bash
./run.sh image --prompt "..." --out style/<channel>/images/<episode-id>/scene_01.png [--model flux2-klein-4b]
```

Generates a vertical keyframe PNG via local `mflux` (cached by SHA-256 unless `--force` is passed).

---

## Pre-generate AI video clips (`ai_video`)

```bash
./run.sh clips [--channel <ch>] [--force] [--images-only] <episode-id>
```

Generates missing `mflux` keyframes and `ltx-2-mlx` `9:16` clips sequentially (`480×832`, `8k + 1` frames), cached by SHA-256.

---

## Generate upload descriptions

```bash
./run.sh describe [--channel <ch>] <episode-id> [--translation "<text>"]
```

Builds `content/<channel>/<id>/description-yt.txt` and `description-ig.txt` from `authored.yaml` and `config/channels/<channel>.yaml` (`publish:` handles and hashtags). Also runs automatically on every `./run.sh <episode-id>` render.

---

## Pre-generate preset voice samples

```bash
./run.sh voice-samples [--adapter all|parler|kokoro|f5_tts] [--all-kokoro] [--force]
```

Pre-renders standard sample WAVs under `content/tts_auditions/presets/<adapter>/` so the Studio UI plays every preset voice immediately.

---

## Check local toolchain (`doctor`)

```bash
./run.sh doctor
```

Verifies `ffmpeg`, `ffprobe`, `node`, `uv`, `.venv`, `remotion/node_modules`, Parler venv, `mflux`, `ltx-2-mlx`, and `shellcheck`.

---

## List episodes

```bash
./run.sh list [--<channel>]
```

Lists episodes under `content/` with status flags: `A` (`authored.yaml`), `R` (`recipe.json`), `voice`, `mp4`.

---

## Web dashboard

```bash
./run.sh web
```

Launches the FastAPI studio at `http://localhost:3000`: manage/create channels, generate keyframes, audition/configure voices, edit episodes, and track live GitLab-style render pipeline stages. First launch auto-installs `fastapi + uvicorn` via `uv`.

---

## Audition a Parler pronunciation respelling

```bash
./run.sh audition <respell> [more respells ...]
```

Renders one take per candidate spelling into `content/tts_auditions/names/` (concatenated as `all.wav`) so you can A/B pronunciation tweaks before adding them to `config/channels/<channel>.yaml` → `voice.parler.respell`.

---

## Tests + lint

```bash
./run.sh tests
```

Runs `pytest` + `ruff` (E, F, W, I, B, C4, PIE, PT, SIM) + `bash -n` + `node --check` (Web UI inline JS) + `tsc --noEmit` + `shellcheck` (skips missing optional tools).

---

## Help

```bash
./run.sh --help
```

---

## Common flows

**Shipping a new episode end-to-end:**
```bash
./run.sh new --channel <ch> <episode-id>
# edit content/<ch>/<episode-id>/authored.yaml + remotion/public/recipes/<episode-id>.json
./run.sh <episode-id>
# upload final-<episode-id>.mp4, thumb-<episode-id>.jpg, and description-{yt,ig}.txt
```

**Visuals-only fix** (recipe, clip, or Remotion edit):
```bash
./run.sh --keep-voice <episode-id>
```

**Force AI clip regeneration:**
```bash
./run.sh --force-clips <episode-id>
```
