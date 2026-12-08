# `./run.sh` command reference

One entry point. Every command below is `./run.sh <something>`.

---

## Render an episode

```
./run.sh <episode-id>
```

Full pipeline: Parler narration → Whisper timings → tanpura + SFX mix → Remotion render → faststart remux → auto thumbnail → concat per-platform teaser outro.

```
./run.sh bg-01-02
```

**Needs:** `content/gita/<id>/authored.yaml` + `remotion/public/recipes/<id>.json` (write these first — see `./run.sh new`).

**Produces** under `content/gita/<id>/`:
- `voice.wav`, `mix.wav`, `timings.json` — audio artefacts
- `remotion.mp4` — main video, no outro
- `final-yt.mp4` + `final-ig.mp4` — with the voiced next-verse teaser
- `final.mp4` — fallback (only if the next verse's `authored.yaml` doesn't exist yet)
- `thumb.jpg` — 1080×1920 frame from inside the hook scene, ready for YT upload

Runtime: 5–8 min (depends on script length + first-run Parler model load).

---

## Re-render without re-doing the voice

```
./run.sh --keep-voice <episode-id>
```

Reuses existing `voice.wav` + `timings.json`, re-runs the mix and Remotion steps. Use after changing the recipe, scene code, or captions — never after editing `authored.yaml`'s script (the words), because the audio won't match.

```
./run.sh --keep-voice bg-01-02
```

---

## Scaffold a new episode

```
./run.sh new <episode-id>
```

Writes empty-but-valid `authored.yaml` + `recipe.json` so you can edit without starting from scratch. Idempotent — safe to run twice.

```
./run.sh new bg-01-05
# edit content/gita/bg-01-05/authored.yaml
# edit remotion/public/recipes/bg-01-05.json
./run.sh bg-01-05
```

Currently hardcoded to the `gita` channel (TODO: becomes a flag once a second channel ships).

---

## List episodes

```
./run.sh list [--<channel>]
```

Shows every authored episode with status flags: `A` authored.yaml, `R` recipe.json, `voice` wav present, `mp4` rendered.

```
./run.sh list              # all channels
./run.sh list --gita       # just gita
```

---

## Web dashboard

```
./run.sh web
```

FastAPI dashboard on `http://localhost:3000`. Browse episodes, scaffold new ones, click Render, tail the live log, play the finished MP4 inline. Spawns `./run.sh <id>` under the hood — same pipeline, just a UI.

First launch auto-installs `fastapi + uvicorn` via `uv`.

---

## Audition a Parler respelling

```
./run.sh audition <respell> [more respells ...]
```

Fastest feedback loop for tuning `voice.parler.respell` in `config/channels/gita.yaml`. Renders each argument as one take of the same sample sentence so you can A/B them without burning a full 5–8 min episode render.

```
./run.sh audition Dhuryodhanaa Duryodhan Dhur-yoh-dhan
```

Writes:
- `content/tts_auditions/names/<spelling>.wav` — one per spelling
- `content/tts_auditions/names/all.wav` — concatenated reel

Play with `afplay content/tts_auditions/names/all.wav`. Pick the winner → paste into `voice.parler.respell` → re-render the verse.

Runtime: ~30 s model load (first call), ~5 s per spelling after.

---

## Tests + lint

```
./run.sh tests
```

Runs pytest (schemas, web shapes, `new` idempotency) + ruff + tsc + shellcheck. Skips tsc if `remotion/node_modules` is missing, skips shellcheck if the binary isn't installed (`brew install shellcheck`).

Requires `.venv` (one-time: `uv venv && uv pip install -e ".[dev,web]"`). Auto-installs missing `[dev,web]` extras if the venv exists but pytest/ruff aren't there.

---

## Help

```
./run.sh --help
```

Prints the same short usage block that sits at the top of `run.sh`.

---

## Common flows

**First-time setup** — see `setup.md`.

**Shipping a new verse end-to-end**:
```
./run.sh new bg-01-05            # scaffold
# — edit authored.yaml + recipe.json —
./run.sh audition <respell>      # tune any names Parler flakes on
./run.sh bg-01-05                # render
# upload content/gita/bg-01-05/final-yt.mp4 to YouTube + thumb.jpg
# upload content/gita/bg-01-05/final-ig.mp4 to Instagram
```

**Visuals-only fix** (recipe tweak, scene code edit):
```
./run.sh --keep-voice bg-01-05
```

**Caption says the wrong thing** (Whisper misheard a name):
```
./run.sh audition <better-respell>     # find a spelling Parler says cleanly
# paste winner into config/channels/gita.yaml → voice.parler.respell
./run.sh bg-01-05                      # full re-run (NOT --keep-voice)
```
