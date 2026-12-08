# CLAUDE.md

Guidance for agents working in this repo. This file stays lean and only covers repo-wide layout + conventions. Specifics live in the docs linked below — go read them before starting work that touches that area.

## Docs index — read this first

| When you're about to… | Read |
|---|---|
| Write or edit a Gita verse (authored.yaml, recipe.json) | **[`content/gita/AGENT.md`](content/gita/AGENT.md)** — short, hard rules for script fields, cues, respellings, teaser chain, re-render discipline. Read this before touching any verse. |
| Need channel-level context (assets, voices, pipeline flow, recitation shape) | [`docs/gita/README.md`](docs/gita/README.md) |
| Run or understand `./run.sh` and its subcommands | [`run.md`](run.md) — render, `--keep-voice`, `new`, `list`, `web`, `audition`, `tests`, + common flows |
| Set up the machine first time (venvs, voice reference, model downloads) | [`setup.md`](setup.md) |
| Write a new episode end-to-end (generic flow, not channel-specific) | [`development.md`](development.md) |
| Understand the pitch / high-level pipeline | [`README.md`](README.md) |
| Add a whole new channel (not gita) | [`README.md`](README.md) "Adding a new channel" + follow `docs/gita/` as the template |

Everything else (big picture, layout, scaffolding rules) is in this file.

## Where to write what

The top-level docs stay **generic** (cosmosStudio is channel-agnostic). Channel-specific knowledge (asset lists, voice descriptions, chant/recitation conventions, narration tone guides) goes under `docs/<channel>/`.

| File | What goes in it |
|---|---|
| `README.md` | Pitch, quick start, generic pipeline, scene type list, add-a-channel |
| `run.md` | `./run.sh` subcommand reference: what each command does, examples, outputs, common flows |
| `development.md` | Generic authoring flow, scene shape, troubleshooting |
| `setup.md` | One-time machine setup (Python/Node/TTS venvs/voice reference) |
| `CLAUDE.md` *(this file)* | Agent-facing: layout, conventions, composition-id rules, when to edit what |
| `docs/<channel>/README.md` | Everything channel-specific — e.g. `docs/gita/README.md` holds Sanskrit padas shape, 19 characters, Parler Raghav/Aman descriptions |

**Rule for future edits:** if a change describes something *only* the current channel does (Devanagari, a specific character name, a per-channel pronunciation), it goes in `docs/<channel>/`, not here or in the three top-level files. If you catch a Gita-specific example sneaking into README/development/setup, move it.

## Commands

All work goes through `./run.sh`. `new` and `render` are hardcoded to the `gita` channel (TODO: pass channel as an arg once a second channel ships); `list` works across every channel.

```
./run.sh <episode-id>        # full render pipeline (requires authored.yaml + recipe.json)
./run.sh new <episode-id>    # scaffold stub authored.yaml + recipe.json
./run.sh --keep-voice <id>   # re-mix + re-render without regenerating the voice
./run.sh list [--<channel>]  # list episodes
./run.sh web                 # FastAPI dashboard on :3000 (auto-installs .[web] extras)
./run.sh tests               # pytest + ruff + tsc + shellcheck (skips missing tools)
```

Preview scenes interactively (no TTS / ffmpeg):

```
cd remotion && npm start     # Remotion Studio — picks up existing voice.wav + timings.json
```

Render a single episode manually (bypasses TTS; assumes voice + timings already exist):

```
cd remotion && npx remotion render src/index.tsx <CompId> out/<episode>.mp4 --concurrency=4
```

## Testing and lint

```
./run.sh tests               # pytest + ruff + tsc + shellcheck
```

Requires `.venv` (see `setup.md`); errors out if missing. Auto-installs `[dev,web]` extras if the venv exists but pytest/ruff are missing. Skips tsc if `remotion/node_modules` is missing, and shellcheck if the binary isn't installed (`brew install shellcheck`).

Debug a single piece:

```
.venv/bin/python -m pytest tests/test_schemas.py::test_recipe_valid -v
.venv/bin/ruff check agent/
cd remotion && npx tsc --noEmit
```

Tests cover: recipe JSON schema, authored.yaml schema, web API shapes, and `run.sh new` idempotency. They do **not** cover the render pipeline (Parler/Kokoro/F5/Whisper/Remotion/ffmpeg) — those require the model stack.

## Big picture

cosmosStudio renders one episode at a time as a vertical animated short. The pipeline is tiny and channel-agnostic:

```
authored.yaml + recipe.json
  → bin/regen-voice.py    (Parler narrator + optional recited opener; Whisper timings)
  → bin/mix-audio.py      (scene "cue"s → recipe times; music bed, SFX, reverb, -14 LUFS → mix.wav)
  → npx remotion render   (React scenes, recipe-driven)
  → ffmpeg faststart remux → content/<channel>/<episode>/remotion.mp4
  → ffmpeg concat          (appends content/<channel>/_outro/subscribe_cta.mp4 → final.mp4)
```

No LLM in the hot loop. No `.tsx` edits per episode.

## Layout

```
run.sh              single CLI entry point
bin/                render-verse (bash) + regen-voice.py + mix-audio.py + audition-parler.py
remotion/           React renderer (Remotion 4)
  src/              GitaShort.tsx (generic composition; name is historical)
                    SubscribeCTA.tsx (recurring end-card; standalone composition)
                    recipe.ts (TypeScript types for every scene's props)
                    RiggedSvg.tsx (strips intrinsic SVG size, applies joint rotations)
                    Captions.tsx (word-pop captions from timings.json)
                    Root.tsx (one <Composition/> per episode + SubscribeCTA; patched by render-verse)
  public/
    svg/            character + background + prop library (mirrored from style/<channel>/svg/)
    sfx/            shared SFX (bell.wav etc.)
    recipes/        per-episode scene plan — INPUT, checked in
    <episode>/      per-episode voice.wav + timings.json — OUTPUT cache, gitignored
    brand_logo.svg  channel bug (rendered by the ChannelBug component top-right)
web/                FastAPI dashboard (optional ".[web]" extra)
config/
  channels/<ch>.yaml  voice ref + pronunciations lexicon + palette per channel
  providers.yaml      Parler/Kokoro/F5 + Whisper adapter selection
agent/, providers/    minimal Python used by bin/*.py
content/<channel>/
  _outro/             shared subscribe CTA: subscribe_cta.mp4 (concat'd after every render)
  _slokas/            optional pre-rendered recitation audio: <episode>-sloka-*.wav
  <episode>/          authored.yaml (INPUT) + generated voice.wav, mix.wav, timings.json, remotion.mp4, final.mp4
style/<channel>/
  svg/              master Figma asset library
  reference.md      art direction per channel
  brand/logo.svg
docs/<channel>/     channel-specific docs (see "Where to write what" above)
```

## What's generic vs per-episode

Generic (channel-level, written once):
- Every `.tsx` and `.ts` under `remotion/src/`
- `providers/*.py`, `agent/*.py`, `bin/*.py`
- `config/channels/<ch>.yaml` (per channel, but same shape)
- `style/<channel>/svg/*`

Per-episode (data, no code):
- `content/<channel>/<episode>/authored.yaml` — words. May include `recitation:` for a chanted opener (shape documented in each channel's doc).
- `remotion/public/recipes/<episode>.json` — visuals. Scene plan with `from`/`to` or `cue` per scene.
- `content/<channel>/<episode>/voice.wav` + `timings.json` + `mix.wav` + `remotion.mp4` + `final.mp4` — generated.

Shared per channel (generated once, reused):
- `content/<channel>/_outro/subscribe_cta.mp4` — recurring end-card from the `SubscribeCTA` composition.
- `content/<channel>/_slokas/<episode>-sloka-*.wav` — optional pre-rendered recitation clips; drop one here and `regen-voice.py` splices it instead of regenerating.

## Python surface

Thin. `bin/regen-voice.py` and `bin/mix-audio.py` do the work. They import:
- `providers.indic_parler.ParlerTTS` (default narrator + reciter; Apache-2.0, publishable, runs in `~/.venvs/parler`)
- `providers.kokoro_tts.KokoroTTS` (alternative narrator, Apache-2.0)
- `providers.f5_tts.F5TTS` (optional CC-BY-NC zero-shot clone, behind the `.[f5]` extra)
- `providers.audio_fx` (procedural bell/conch/whoosh/boom, tanpura bed, ducking + loudnorm mix)
- `providers.whisper_stt.WhisperSTT`
- `agent.models.Timings, WordTiming` (Pydantic)
- `agent.util.ffmpeg, ffprobe, media_duration`

Everything else (`respell`, `ensure_tls`, `write_json`) is inlined in `bin/regen-voice.py`.

### Recitation opener

When `authored.yaml` has a `recitation:` block, `regen-voice.py` prepends a chanted opener with a 0.45 s gap:
1. If `content/<channel>/_slokas/<episode>-sloka-*.wav` exists, splice that pre-rendered clip.
2. Else call `ParlerTTS.recite(padas, …)` with the authored padas. Pada shape is channel-specific — see the channel's doc.

Word timings for the narration are offset by the recitation duration so captions still land on the right word.

## Conventions

- Characters (`.svg`): 600×1066, named joint groups (`head`, `torso`, `upper_arm_R`, etc.), pivots in `style/<channel>/svg/pivots.json`.
- Backgrounds: 1080×1920.
- Pronunciations lexicon shape (one token per entry, hyphens for syllables) and per-channel authoring rules live in `docs/<channel>/README.md`. For Gita that includes: Parler respell policy, cue pitfalls (apostrophes / em-dashes / duplicate cues), `{pause N}` for dense lists, plain-ASCII rule for spoken Sanskrit. Read that doc before touching any `authored.yaml` or `recipe.json`.
- `content/`, `remotion/public/<episode>/`, `remotion/out/`, `remotion/node_modules/`, `.venv/` — all gitignored.

## Composition id convention

`bin/render-verse` derives the Remotion composition id from the episode id: `bg-01-03` → `Bg0103` (strip the leading identifier, drop dashes, prepend `Bg`). It idempotently patches `remotion/src/Root.tsx` to add the import + `verses[]` entry on first render. **Do not hand-edit `Root.tsx` for new episodes** — let the pipeline patch it.

## When adding a new scene type

1. Add the props type in `remotion/src/recipe.ts` (`XProps` + the `Scene` union).
2. Add the component in `remotion/src/GitaShort.tsx`.
3. Add the dispatch case in `SceneDispatch`.
4. Document it in `development.md` under the scene type table.

## When adding a new channel

Everything channel-specific goes under four paths:
- `config/channels/<channel>.yaml` (voice, pronunciations, palette)
- `style/<channel>/` (SVGs + art direction)
- `content/<channel>/` (authored episodes)
- `docs/<channel>/` (human-readable channel doc — character inventory, voice names, recitation shape, anything else only this channel does)

No renderer code changes. Rename `GitaShort.tsx` → `Episode.tsx` on the day a second channel ships.

## Web dashboard (`./run.sh web`)

Optional FastAPI UI under `web/`. `./run.sh web` boots it on `http://localhost:3000` (auto-installs `fastapi + uvicorn` via `uv` on first launch).

- `web/app.py` — routes read channel/episode state from disk and spawn `./run.sh <id>` as a subprocess, writing logs to `data/runs/<id>.log`. `/api/runs` polls `kill -0 pid` to flip status running→done.
- `web/static/index.html` — single-file vanilla HTML/CSS/JS. Status flags per card: `A` authored.yaml, `R` recipe.json, `voice`, `mp4`. **New episode** opens a styled `<dialog>` that posts to `/api/new`.

The dashboard is a thin UX wrapper — all real work is the same `./run.sh` path.
