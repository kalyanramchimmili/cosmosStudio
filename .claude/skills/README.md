# cosmosStudio skills

Two Claude Code skills ship with this repo. Anyone who clones and opens the project in [Claude Code](https://claude.com/claude-code) picks them up automatically — no install needed.

## `/svg-character`

Generates a rigged character SVG for a channel. Produces a 600×1066 portrait with named joint groups (`head`, `torso`, `upper_arm_R/L`, `forearm_R/L`, `upper_leg_R/L`, `lower_leg_R/L`) and registers pivot points in `style/<channel>/svg/pivots.json` so the Remotion rigger can animate it.

```
/svg-character hanuman --channel cartoon_anime --style "young warrior monkey god, saffron dhoti, golden mace, muscular"
```

Output lands at `style/<channel>/svg/<name>.svg`. No external model needed — Claude writes the SVG markup directly.

## `/image-character`

Generates a canonical character reference PNG, used as the image-to-video seed so the character looks identical in every clip of every episode. Primary backend is [mflux](https://github.com/filipstrand/mflux) (MLX FLUX schnell on Apple Silicon); fallback is [fal.ai](https://fal.ai) FLUX schnell for non-Apple hardware or when mflux isn't installed.

```
/image-character hanuman --channel cartoon_anime --style "young warrior monkey god, saffron dhoti, golden mace, muscular, warm sunrise lighting"
```

Output lands at `style/<channel>/characters/<name>.png`. First invocation triggers either `pip install mflux` (~11 GB of FLUX weights on first run) or a `FAL_KEY` prompt, depending on the chosen backend.

## Why these exist

Both skills serve the same design goal: **identity-locked characters across every scene of an episode**. Text-to-video alone gives you a different-looking Hanuman every seed. The SVG skill handles deterministic Remotion-rendered characters (Gita-style), the image skill handles AI-video-rendered characters (image-to-video seeded with a canonical reference). Pick whichever tier your channel is on.
