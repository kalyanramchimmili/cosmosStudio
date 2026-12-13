# Development — author and render an episode

Pre-req: [setup.md](setup.md) done.

cosmosStudio is channel-agnostic. Everything below is generic across channels; channel-specific rules (voice casts, recitation schemas, visual style sheets, asset inventories) live under `docs/<channel>/README.md` and `style/<channel>/style-sheet.md`.

---

## TL;DR

**Authoring an episode = writing BOTH files.** The pipeline won't render until both exist:
- `content/<channel>/<episode-id>/authored.yaml` — spoken text, pacing, and upload metadata
- `remotion/public/recipes/<episode-id>.json` — scene sequence, cues, prompts, and props

```bash
# 1. Scaffold stubs (creates BOTH files matching the channel's visual_mode)
./run.sh new --channel <channel> <episode-id>

# 2. Edit the narration/script + scene plan
$EDITOR content/<channel>/<episode-id>/authored.yaml
$EDITOR remotion/public/recipes/<episode-id>.json

# 3. Render — TTS -> Whisper -> mix -> AI clips (if any) -> Remotion -> MP4 + descriptions
./run.sh <episode-id>
```

Outputs land in `content/<channel>/<episode-id>/`: `final-<episode-id>.mp4`, `remotion-<episode-id>.mp4`, `thumb-<episode-id>.jpg`, and `description-{yt,ig}.txt`.

**Prefer a browser UI?** Run `./run.sh web` (`http://localhost:3000`) to create channels, generate keyframes, audition voices, edit episodes, and track pipeline stages visually.

---

## 1. `authored.yaml` — the script

Two narration styles are supported (`narration:` or structured `script:`):

### Option A — Single-block `narration:` (ideal for stories & AI-video shorts)

```yaml
episode_id: <episode-id>
channel: <channel>
title: "<Episode title>"
narration_tempo: 1.0          # optional atempo speed multiplier (1.0 = natural pace)
max_gap: 0.65                 # optional silence cap in seconds between phrases

narration: |
  First sentence opening the hook. {pause 0.35}
  Second sentence moving the story forward. {pause 0.35}
  Closing sentence with the takeaway.

source: "<optional reference/citation>"
moral: "<optional quote/takeaway for generated descriptions>"
```

### Option B — Structured `script:` (ideal for beat-driven explainers)

```yaml
topic: "<episode title>"
opener: "<spoken over title card, ~2 sec>"
narration_tempo: 1.08
max_gap: 0.4

script:
  hook_variants:
    - { text: "<under 12 words, period at end>", score: 8.5 }
  setup: >-
    <2-3 sentences setting the scene>
  beats:
    - "<beat 1>"
    - "<beat 2>"
  payoff: "<conclusion>"
  loop_line: "<callback + CTA question?>"
  keywords: [kw1, kw2, kw3]

# Optional recited opener prepended before the main narration (channel-specific shape)
recitation: {}

metadata:
  tags: [tag1, tag2]
  youtube:
    title: "<YouTube title under 60 chars>"
    pinned_comment: "<CTA question>"
```

### Authoring tips

- **Inline pacing & speaker tags**: `{pause 0.4}` inserts silence cleanly; `{hushed}` / `{warm}` / `{grave}` switches Parler delivery tone; `[[speaker: line]]` switches cast voices (configured in `config/channels/<channel>.yaml`).
- **Keep `cue` text intact**: Scene `"cue"` strings in `recipe.json` match literal spoken words from `authored.yaml`.
- **Pronunciation fixes**: Add troublesome words to `config/channels/<channel>.yaml` (`voice.pronunciations`, `voice.ipa`, or `voice.parler.respell`). Captions always display the original spelling.

---

## 2. `recipe.json` — the scene plan

Every recipe sets top-level metadata and a `scenes[]` array (validated against [`agent/models.py`](agent/models.py) and typed in [`remotion/src/recipe.ts`](remotion/src/recipe.ts)).

### Example `ai_video` / `stills` recipe

```json
{
  "episode_id": "<episode-id>",
  "channel": "<channel>",
  "aspect_ratio": "9:16",
  "width": 1080,
  "height": 1920,
  "fps": 24,
  "scenes": [
    {
      "id": "scene_01_hook",
      "type": "ai_video",
      "cue": "First sentence opening",
      "chip": "SHORT BADGE",
      "duration_sec": 4.0,
      "image": "style/<channel>/images/<episode-id>/scene_01.png",
      "ltx_params": { "model": "dgrauet/ltx-2.3-mlx-q4", "width": 480, "height": 832, "frames": 97, "fps": 24, "seed": 101 },
      "motion_prompt": "Concrete physical motion prompt matching the keyframe image, slow smooth camera push-in."
    }
  ]
}
```

### Example rigged-SVG (`puppetry`) recipe

```json
{
  "episode_id": "<episode-id>",
  "channel": "<channel>",
  "audio": "<episode-id>/voice.wav",
  "timings": "<episode-id>/timings.json",
  "scenes": [
    { "type": "title", "from": 0.0, "to": 4.0, "props": { /* per-type */ } },
    { "type": "hook",  "cue": "<first words spoken>", "from": 4.0, "to": 8.0, "props": { /* ... */ } }
  ],
  "sfx_cues": [],
  "caption_keywords": { "hot": [], "cool": [] }
}
```

### Scene types (11 built-in)

| Type | Key fields / props |
|---|---|
| `title` | `book_chip`, `deva[]`, `latin` → scroll plaque with verse/opener text |
| `hook` | `eyebrow`, `headline`, `chip` → giant pulsing headline over spotlit backdrop |
| `two_armies` | `left_army`, `right_army`, `keyword`, `background` → split silhouettes + chip |
| `dialogue` | `left`, `right`, `background` → two rigged characters with tag chips |
| `verse_plaque` | `deva[]`, `latin`, `highlighted_words`, `caption` → card + counter chips |
| `emphasis` | `big_text`, `sub_text`, `halo_color` → headline pulse card |
| `reflection` | `glyph_svg`, `left`, `right`, `dividing_line` → glyph + two characters |
| `spotlight` | `char`, `pose`, `background?`, `eyebrow?`, `headline`, `glow?` → centred character |
| `quiz` | `eyebrow?`, `char?` / `word?`, `question`, `options[]`, `answer?`, `reveal?`, `countdown?` → interactive quiz |
| `outro` | `left_char`, `right_char`, `halo_svg`, `headline`, `chips[]` → finale card |
| `ai_video` | `image` / `image_prompt`, `motion_prompt`, `clip_src`, `chip?`, `ambient_volume?`, `ken_burns?` → `mflux` still or `ltx-2-mlx` clip |

- **`"cue"` auto-sync**: Set `"cue": "<first few words of the scene>"` and `bin/mix-audio.py` snaps `from`/`to` to `timings.json` automatically.
- **Audio cues**: Per-scene `"music": "drop" | "low" | "swell"` and `"sfx": "<kind>" | null`, plus top-level `"sfx_cues": [{"cue", "kind", "db"}]`.
- **`ai_video` smooth stretch**: When an LTX clip is shorter than its Whisper-snapped scene span (LTX caps clips at `145` frames / `6.04s`), `bin/gen-clips.py` writes `clip_duration_sec` and `Episode.tsx` smoothly adjusts `playbackRate` (clamped at `>= 0.5`) to avoid end-of-scene freeze frames.
- **Keep-voice iteration**: Run `./run.sh --keep-voice <episode-id>` after visual-only recipe edits to skip TTS synthesis.

---

## 3. Render pipeline (`./run.sh <episode-id>`)

1. **Voice & Whisper** (`bin/regen-voice.py`) → `voice.wav`, `timings.json`
2. **Mix & cues** (`bin/mix-audio.py`) → resolves `"cue"` timestamps in `recipe.json`, mixes music + SFX + `-14 LUFS` loudnorm → `mix.wav`
3. **AI keyframes & clips** (`bin/gen-clips.py`) → runs `mflux` + `ltx-2-mlx` sequentially (cached by SHA-256; falls back to Ken-Burns stills if `ltx-2-mlx` isn't installed or `visual_mode: stills`)
4. **Remotion render** (`Episode.tsx`, `1080×1920 @ 30 fps`) → `remotion-<episode-id>.mp4`
5. **Thumbnail + outro** → `thumb-<episode-id>.jpg`, optional `NextTeaser` / `_outro/subscribe_cta.mp4` concat → `final-<episode-id>.mp4`
6. **Descriptions** (`bin/make-description.py`) → `description-yt.txt` + `description-ig.txt`

---

## Channel visual assets

- **Rigged SVG (`puppetry`)**: Figma SVGs (`600×1066` characters with joint groups + `pivots.json`, `1080×1920` backgrounds) live in `style/<channel>/svg/` and mirror into `remotion/public/svg/`.
- **AI keyframes (`ai_video` / `stills`)**: `832×1216` / `9:16` PNGs live under `style/<channel>/images/<episode-id>/` and are staged into `remotion/public/<episode-id>/images/` automatically by `bin/gen-clips.py`.

---

## Troubleshooting

- **`"token drift"` from `regen-voice.py`**: A lexicon entry maps one word to multiple space-separated tokens. Use hyphens (`"Yoh-sem-it-ee"`).
- **`"cue not found"` from `mix-audio.py`**: The `"cue"` phrase didn't match consecutive Whisper words in `timings.json`. Shorten the cue to 2–4 clean words present in `authored.yaml`.
- **MP4 playback stutter in QuickTime**: The `+faststart` remux in `bin/render-verse` handles moov-atom placement; re-run `./run.sh --keep-voice <id>` if needed.

---

**Back**: [setup.md](setup.md) · [run.md](run.md) · [README.md](README.md)
