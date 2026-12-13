# Mythology channel

AI-animated shorts of Hindu mythology stories. One story per episode, 5 vertical 9:16 keyframe images per episode, each animated by `ltx-2-mlx` image-to-video, stitched with narration + music.

## Pipeline (per episode)

```text
authored.yaml (narration)
  ↓                                        ← TTS narrator + Whisper timings
image-prompts.md / recipe.json
  ↓                                        ← mflux keyframes (FLUX.2 Klein)
style/mythology/images/<episode>/scene_0N.png
  ↓                                        ← ltx-2-mlx (type: ai_video)
remotion/public/<episode>/clips/scene_0N.mp4
  ↓                                        ← Remotion render + music + descriptions
content/mythology/<episode>/final-<episode>.mp4
```

Run end-to-end with:

```bash
./run.sh --channel mythology <episode-id>
```

## Character anchors

Every episode reuses consistent textual character descriptions (or canonical PNG references under `style/mythology/characters/`) so faces, clothing, and jewelry stay coherent across scenes.

## Video & memory defaults

- Scene keyframe PNG: `832×1216` (`9:16` portrait for I2V)
- Video clip render: `480×832`, `8k + 1` frames (`25..145`) @ `24 fps`
- Quantized default: `--distilled` + `dgrauet/ltx-2.3-mlx-q4` (~12 GB peak Metal memory)

## First episode

`hanuman-sindoor` — the story of why Lord Hanuman covered himself in sindoor for Lord Rama.
