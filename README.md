<p align="center">
  <img src="style/gita/brand/logo.svg" width="200" alt="cosmosStudio logo" />
</p>

# cosmosStudio

A **channel-agnostic**, local-first pipeline for vertical animated short-form videos (`9:16`, `1080×1920`). Write a script, write a scene plan, render.

**Voice**: Indic Parler-TTS, Kokoro-82M, or F5-TTS voice cloning. **Timing**: Whisper word-level sync. **Visuals**: Remotion renders every scene from a recipe JSON using **rigged SVG puppetry**, **AI video (`mflux` + `ltx-2-mlx`)**, or **styled stills**. **No LLM in the render loop. No per-episode code edits.**

Shipped example channels live under `config/channels/` (`gita`, `mythology`), and the studio scales to any series (mythology, history, biography, explainers, kids, product stories) with isolated channel configs, style sheets, voice settings, and descriptions.

---

## Quick start

**CLI:**

```bash
./run.sh doctor                                  # verify ffmpeg, node, python, TTS, and MLX tools
./run.sh new --channel <ch> <episode-id>         # scaffold authored.yaml + recipe.json
./run.sh <episode-id>                            # full pipeline -> final-<episode-id>.mp4
./run.sh list                                    # list episodes across all channels
```

**Studio Web UI** — create channels, generate `9:16` keyframes via `mflux`, audition preset voices across Parler/Kokoro/F5-TTS, edit scripts/recipes, and track GitLab-style pipeline stages:

```bash
./run.sh web                                     # http://localhost:3000
```

The dashboard wraps the exact same `./run.sh` pipeline and streams logs back. First launch auto-installs `fastapi + uvicorn` via `uv`.

Produces `content/<channel>/<episode-id>/remotion-<episode-id>.mp4`, `final-<episode-id>.mp4`, `thumb-<episode-id>.jpg`, and `description-{yt,ig}.txt`. See [setup.md](setup.md) first to install dependencies.

---

## What it does

One episode = one file pair:

- `content/<channel>/<episode-id>/authored.yaml` — narration or structured script, metadata (you write this)
- `remotion/public/recipes/<episode-id>.json` — scene plan, cues, prompts, and props (you write this)

Then `bin/render-verse [--channel <ch>] <episode-id>` orchestrates:

1. **TTS + Whisper** (`bin/regen-voice.py`) synthesizes `voice.wav` via Parler, Kokoro, or F5-TTS and extracts word-level timings into `timings.json`
2. **Audio Mix** (`bin/mix-audio.py`) snaps scene `"cue"` timestamps to `timings.json`, mixes music + SFX, and loudnorms (`-14 LUFS`) → `mix.wav`
3. **Keyframes & Clips** (`bin/gen-clips.py`, if `ai_video` scenes are present) runs `mflux` and `ltx-2-mlx` sequentially with SHA-256 caching
4. **Remotion** (`Episode.tsx`) renders `1080×1920` scenes + synced word captions → `remotion-<episode-id>.mp4`
5. **Package & Descriptions** (`ffmpeg` + `bin/make-description.py`) faststart-remuxes, captures `thumb-<episode-id>.jpg`, concats optional `next_teaser` / `_outro/subscribe_cta.mp4` → `final-<episode-id>.mp4`, and generates `description-{yt,ig}.txt`

```mermaid
flowchart LR
    A[authored.yaml] --> B[TTS: Parler / Kokoro / F5]
    A --> C[recipe.json]
    B --> D[voice.wav]
    D --> E[Whisper timings.json]
    E --> F[mix-audio + cue sync]
    C --> F
    F --> G[gen-clips: mflux + ltx-2-mlx]
    G --> H[Remotion 1080x1920]
    H --> I[ffmpeg remux + outro]
    I --> J[final.mp4 + descriptions]
```

---

## Episode files

Each episode ships two files: `authored.yaml` (spoken words + metadata) and `recipe.json` (scenes, cues, visuals). The pipeline validates both before rendering.

For the full schema with every field explained, see [development.md](development.md). For channel-specific conventions, see `docs/<channel>/README.md`.

---

## Scene types

Eleven scene types ship. Each is a React component in [`remotion/src/Episode.tsx`](remotion/src/Episode.tsx); props are typed in [`remotion/src/recipe.ts`](remotion/src/recipe.ts).

| Type | What it renders |
|---|---|
| `title` | Scroll plaque with multi-line opener text + chip + orbiting lamp |
| `hook` | Dark spotlit backdrop + eyebrow + big pulsing headline + chip |
| `two_armies` | Silhouettes split by a dashed divider + keyword chip |
| `dialogue` | Two rigged characters + tag chips + background |
| `verse_plaque` | Card with primary + secondary text, counter chips, caption |
| `emphasis` | One big pulse, other greys out |
| `reflection` | Glyph + two characters + optional dividing line |
| `spotlight` | One character large and centred under a soft light, slow push-in |
| `quiz` | Interactive multi-choice / A-B quiz with countdown + reveal |
| `outro` | Two characters rise + halo + headline + chip stack |
| `ai_video` | Full-bleed AI video clip (`ltx-2-mlx`) or Ken-Burns keyframe (`mflux`) + chip |

Every scene may also carry `"cue": "<first words spoken in it>"` — `bin/mix-audio.py` snaps `from`/`to` to voice timings automatically so scenes stay in sync regardless of narration duration. If `content/<channel>/_outro/subscribe_cta.mp4` exists (or `next_teaser` is configured), it is stitched onto the end automatically.

---

## Project structure

```text
run.sh                      Single CLI entry point (render, new, clips, image, web, tests, describe)
bin/                        Pipeline workers (render-verse, regen-voice.py, mix-audio.py, gen-clips.py,
                            gen-voice-samples.py, make-description.py)
remotion/
  src/                      Generic renderer (Episode.tsx, recipe.ts, RiggedSvg.tsx, Captions.tsx, Root.tsx)
  public/recipes/           Per-episode scene plans (gitignored; scaffolded via ./run.sh new)
  public/<episode>/         Generated mix/timings/clips staged at render time (gitignored)
config/
  channels/<channel>.yaml   Channel voice settings, palette, lexicon, LTX defaults, publish hashtags
  providers.yaml            TTS / Whisper / audio adapter config
style/<channel>/
  style-sheet.md            Art direction for the channel
  svg/                      Rigged SVG characters, backgrounds, props (puppetry mode)
  images/                   AI keyframes per episode (ai_video / stills mode, gitignored)
  brand/logo.svg            Channel watermark
content/<channel>/<ep>/     authored.yaml + rendered outputs (gitignored)
agent/, providers/          Pydantic schemas, channel resolver, TTS/STT/mflux/LTX adapters
web/                        FastAPI Studio UI (`./run.sh web`)
docs/<channel>/             Channel-specific authoring conventions
```

---

## Adding a new channel

Create a channel from the **Studio UI** (`./run.sh web` → **+ New Channel**) or manually:

1. **Channel config**: `config/channels/<channel>.yaml` — set `visual_mode` (`ai_video`, `puppetry`, or `stills`), `voice`, `audio`, `ltx` (if using `ai_video`), and `publish` (social handles + hashtags).
2. **Art assets**:
   - **AI video / stills**: generate or save `9:16` keyframes under `style/<channel>/images/<episode>/` (via `./run.sh image` or the Studio UI) and document the look in `style/<channel>/style-sheet.md`.
   - **SVG puppetry**: place Figma SVGs + `pivots.json` under `style/<channel>/svg/` and mirror to `remotion/public/svg/`.
3. **Episodes**: scaffold via `./run.sh new --channel <channel> <ep-id>` and write `authored.yaml` + `recipe.json`.
4. **Render**: `./run.sh --channel <channel> <ep-id>`.

---

## Documentation

- **[setup.md](setup.md)** — one-time machine setup (Python, Node, ffmpeg, TTS, optional `mflux` + `ltx-2-mlx`)
- **[development.md](development.md)** — authoring episodes (`authored.yaml`, `recipe.json`, scene types, assets)
- **[run.md](run.md)** — CLI subcommand reference (`./run.sh ...`)
- **[AGENTS.md](AGENTS.md)** (and [CLAUDE.md](CLAUDE.md)) — repository architecture and invariants for coding agents
- **`docs/<channel>/README.md`** — channel-specific guides (e.g., [docs/gita/](docs/gita/README.md), [docs/mythology/](docs/mythology/README.md))

---

## Tech stack

- [**Indic Parler-TTS**](https://huggingface.co/ai4bharat/indic-parler-tts) — expressive description-driven narration (Apache-2.0, publishable)
- [**Kokoro-82M**](https://github.com/thewh1teagle/kokoro-onnx) — fast local multi-voice synthesis with IPA lexicon support (Apache-2.0, publishable)
- [**F5-TTS**](https://github.com/SWivid/F5-TTS) — optional zero-shot voice cloning (CC-BY-NC, non-commercial; `.[f5]` extra)
- [**faster-whisper**](https://github.com/SYSTRAN/faster-whisper) — word-level alignment for animated captions and scene cue syncing
- [**mflux**](https://github.com/filipstrand/mflux) + [**ltx-2-mlx**](https://github.com/dgrauet/ltx-2-mlx) — local Apple Silicon `9:16` image keyframes (`FLUX.2 Klein`) and image-to-video generation (`LTX-2.3`)
- [**Remotion 4**](https://www.remotion.dev) — generic React video composition engine
- [**FastAPI**](https://fastapi.tiangolo.com) — optional local studio dashboard (`./run.sh web`)
- **ffmpeg** — audio mixing, `-14 LUFS` loudnorm, faststart remux, thumbnail capture, and outro concat

---

## Principles

- **No LLM in the render loop.** Every episode is data only — script + scene plan + voice timings. Zero per-episode code changes.
- **Data-driven scenes.** One generic React component (`Episode.tsx`) dispatches all scene types from recipe JSON.
- **Reusable assets.** Channel art lives in `style/<channel>/`; configs live in `config/channels/<channel>.yaml`.
- **Privacy by design.** Episode scripts (`content/`), recipes (`remotion/public/recipes/`), keyframes (`style/*/images/`), voice references, and rendered MP4s stay local and gitignored.

---

**License**: [MIT](LICENSE) — anyone can use, modify, and ship. · **Built with**: Parler-TTS, Kokoro, F5-TTS, Whisper, mflux, LTX-2 MLX, Remotion, FastAPI, Python
