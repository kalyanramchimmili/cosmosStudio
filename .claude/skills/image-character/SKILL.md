---
name: image-character
description: "generate one canonical character reference PNG for a cosmosStudio channel — fed to LTX I2V so the character is identical in every clip"
trigger: /image-character
---

# /image-character

Generate the single canonical reference image for a character on a cosmosStudio channel. Saved to `style/<channel>/characters/<character>.png` inside the repository root. Every LTX-2.3 scene that features this character passes this PNG as `--image <path> 0 1.0 guide` so the face / build / costume stays identical across every clip in every episode.

## Usage

```
/image-character <character-name> --channel <channel> --style "<description>"
/image-character <character-name> --channel <channel> --style "..." --seed 42
/image-character <character-name> --channel <channel> --style "..." --backend fal
```

Example:
```
/image-character hanuman --channel cartoon_anime --style "young warrior monkey god, saffron dhoti, golden mace, muscular, warm sunrise lighting"
```

## Backends

Pick one. Primary is **mflux** (local, free, no network). Fallback is **fal.ai FLUX.1 schnell** ($0.003/image, 1 s latency). Both produce 832×1216 or 768×1344 portrait, which is what LTX-2.3 wants.

### Primary — mflux (local, MLX, M4 Pro 24 GB)

```bash
pip install -U mflux
# or: uv tool install --upgrade mflux --with hf_transfer
```

First run downloads ~11 GB of FLUX.1 schnell weights to `~/.cache/huggingface/`. Subsequent runs are offline.

Generate:
```bash
mflux-generate \
  --model schnell \
  --quantize 8 \
  --steps 4 \
  --seed "$SEED" \
  --height 1216 --width 832 \
  --prompt "$PROMPT" \
  --output "$OUT_PATH"
```

Flags: `--quantize 8` keeps peak memory ~11 GB on 24 GB machines; drop to `--quantize 4` if the machine is under pressure. `--steps 4` is plenty for schnell. Pass `--low-ram` if other apps are open.

### Fallback — fal.ai FLUX.1 schnell

Use when mflux is not installed, weights aren't cached and the user wants an image right now, or local run gets OOM-killed.

```bash
export FAL_KEY=...   # user must have this in env; if not, ask
pip install fal-client
```

```python
import fal_client, pathlib
r = fal_client.subscribe(
    "fal-ai/flux/schnell",
    arguments={
        "prompt": PROMPT,
        "image_size": "portrait_16_9",   # 768x1344
        "num_inference_steps": 4,
        "seed": SEED,
    },
)
url = r["images"][0]["url"]
pathlib.Path(OUT_PATH).write_bytes(__import__("urllib.request", fromlist=["urlopen"]).urlopen(url).read())
```

Cost: ~$0.003 per image. If behind a corporate TLS-inspection proxy, set `SSL_CERT_FILE` / `REQUESTS_CA_BUNDLE` to your trusted CA bundle before running.

Why these two: mflux is the only MLX-native FLUX runner that works out-of-the-box on an M4 Pro 24 GB and matches the user's bias toward local open-source models; fal.ai FLUX schnell is the cheapest hosted FLUX and has a trivial Python client, so the fallback is three lines of code and $0.003.

## What You Must Do When Invoked

### Step 1 — Parse args

Required: `<character-name>`, `--channel <ch>`, `--style "<description>"`.
Optional: `--seed <int>` (default 42), `--backend mflux|fal` (default: mflux if `which mflux-generate` succeeds, else fal).

If any required arg is missing, print usage and stop.

### Step 2 — Resolve paths

```bash
REPO="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
CHANNEL_YAML="$REPO/config/channels/$CHANNEL.yaml"
OUT_DIR="$REPO/style/$CHANNEL/characters"
OUT_PATH="$OUT_DIR/$CHARACTER.png"
mkdir -p "$OUT_DIR"
```

If `$CHANNEL_YAML` does not exist, this is a new channel — create a minimal stub:
```yaml
# config/channels/<channel>.yaml
voice: {}
palette:
  primary: "#"
  accent: "#"
  background: "#"
pronunciations: {}
```
Then tell the user "scaffolded empty channel config at <path> — fill palette/voice before shipping" and continue.

If `$OUT_PATH` already exists: show the user the existing file path and ask whether to overwrite. Wait for a yes before continuing.

### Step 3 — Compose the prompt

Read palette hex values from `$CHANNEL_YAML` (safe-get — treat empty hex as "neutral"). Build the final prompt by concatenating:

```
<style description from --style arg>,
full body portrait, head to knees visible, facing camera, neutral expression, feet planted,
soft studio lighting from upper left, warm key light,
plain soft gradient background in <palette.background> tones, no scene, no props on floor,
consistent art style across the channel,
sharp focus, high detail, 9:16 vertical portrait,
rendered illustration, clean linework
```

Keep it one paragraph — FLUX prefers prose over keyword soup. Do not add negative prompts; schnell ignores them.

### Step 4 — Run the chosen backend

Print a one-liner: `Backend: <mflux|fal> | seed=<N> | out=<path>`.

**mflux path:**
```bash
mflux-generate \
  --model schnell \
  --quantize 8 \
  --steps 4 \
  --seed "$SEED" \
  --height 1216 --width 832 \
  --prompt "$PROMPT" \
  --output "$OUT_PATH"
```
First run will download weights — tell the user "first-time mflux run, downloading ~11 GB of FLUX schnell weights to ~/.cache/huggingface, takes 5–10 min on a decent connection."

**fal path:** run the Python snippet from the Backends section above with `PROMPT`, `SEED`, `OUT_PATH` substituted. If `FAL_KEY` is unset, tell the user `export FAL_KEY=...` and stop.

### Step 5 — Show it + offer to iterate

```bash
open "$OUT_PATH"   # macOS — opens in Preview
```

Then ask: "Happy with it, or regenerate with a new seed?" If they want a new seed, go back to Step 4 with `SEED+1` (or whatever they pass). Keep the same prompt unless they explicitly change `--style`.

If accepted, tell them the path and remind: this file is now the canonical reference for `<character>` on `<channel>` — don't delete or overwrite it without re-rendering any episode that used it.

## Guardrails

- Never overwrite an existing character PNG silently — always ask.
- Never generate without a `--style` arg — the prompt is the whole point.
- Never download weights in the background without telling the user — the first mflux run is a 10-minute operation, the user needs to know.
- Do not commit the generated PNG; let the user review and commit manually. `style/<channel>/characters/` should be tracked in git but the skill does not run `git add`.

## Why this exists (one line)

LTX-2.3 text-to-video renders a different face every seed. One canonical reference PNG per character + `--image path 0 1.0 guide` on every scene is the cheapest fix before training LoRAs.
