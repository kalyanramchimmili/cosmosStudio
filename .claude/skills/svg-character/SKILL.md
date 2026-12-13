---
name: svg-character
description: "Generate a rigged character SVG for a cosmosStudio channel — 600×1066, named joint groups, pivots registered, channel palette honored"
trigger: /svg-character
---

# /svg-character

Produce one rigged character SVG for the cosmosStudio project. Output goes to `style/<channel>/svg/<character>.svg` with a matching entry in `style/<channel>/svg/pivots.json`. The Remotion rigger (`remotion/src/RiggedSvg.tsx`, `RiggedChar.tsx`) consumes both — if either is wrong, animation silently breaks for that joint.

Context: cosmosStudio renders vertical shorts where rigged SVGs give deterministic character identity across scenes.

## Usage

```
/svg-character <name> --channel <channel> [--style "<description>"]
```

Examples:
```
/svg-character hanuman --channel cartoon_anime --style "young warrior monkey god, saffron dhoti, golden mace, muscular"
/svg-character rama --channel cartoon_anime --style "royal blue silk dhoti, bow and quiver, calm regal expression"
/svg-character karna --channel gita --style "golden armor, kundala earrings, bow in left hand, solemn"
```

`<name>` is kebab-case (`nakula-sahadeva`). It becomes the SVG filename and a TitleCase key in `pivots.json` (`Nakula_Sahadeva`).

## Hard rules (do not violate)

1. **Canvas:** `viewBox="0 0 600 1066"`, `width="600"`, `height="1066"`. Portrait. No exceptions — the rigger assumes this.
2. **Path art only.** No `<image>`, no raster embeds, no external fonts. Fills/strokes only.
3. **Named joint groups.** The rigger looks up each `<g id="…" data-pivot="x y">` and rotates it about the pivot. Standard skeleton:
   ```
   torso
     upper_arm_R > forearm_R > hand_R
     upper_arm_L > forearm_L > hand_L
     head        (face children: brows, eyes, mouth)
   upper_leg_R > lower_leg_R
   upper_leg_L > lower_leg_L
   ```
   `R` = viewer's left, `L` = viewer's right (character's own perspective). Missing joint = silently no animation for that joint — include all ten plus `head`, `torso`, `brows`, `eyes`, `mouth`.
4. **Do not use `thigh` / `shin`.** The repo uses `upper_leg_*` / `lower_leg_*` everywhere. Follow the repo.
5. **Every rotating group needs `data-pivot="x y"` in SVG user units** AND the same pivot in `pivots.json`. Both.
6. **Props go inside the holding hand group** (e.g. `bow` nested in `hand_L`). Register the prop's pivot too.
7. **Honor the channel palette.** Read `config/channels/<channel>.yaml` → `art_style.palette` and use those hex values as the dominant colors.
8. **Keep bends clean.** Joints are clipped — avoid overhangs at seams; existing rigs assume bends under ~100°.

## Skeleton template (fill in the paths)

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="600" height="1066" viewBox="0 0 600 1066" fill="none">
  <g id="character">
    <g id="upper_leg_R" data-pivot="265 545">
      <g id="lower_leg_R" data-pivot="264 745"><!-- right-leg paths --></g>
    </g>
    <g id="upper_leg_L" data-pivot="335 545">
      <g id="lower_leg_L" data-pivot="336 745"><!-- left-leg paths --></g>
    </g>
    <g id="torso" data-pivot="300 520">
      <!-- torso paths -->
      <g id="upper_arm_R" data-pivot="238 352">
        <g id="forearm_R" data-pivot="212 462">
          <g id="hand_R" data-pivot="198 566"><!-- right-arm paths + optional prop --></g>
        </g>
      </g>
      <g id="upper_arm_L" data-pivot="362 352">
        <g id="forearm_L" data-pivot="388 462">
          <g id="hand_L" data-pivot="402 566"><!-- left-arm paths + optional prop --></g>
        </g>
      </g>
      <g id="head" data-pivot="300 298">
        <!-- head/hair paths -->
        <g id="brows" data-pivot="300 226"><!-- brows --></g>
        <g id="eyes"  data-pivot="300 237"><!-- eyes  --></g>
        <g id="mouth" data-pivot="300 283"><!-- mouth --></g>
      </g>
    </g>
  </g>
</svg>
```

The default pivots above match the repo's standing-pose majority (Duryodhana, Bhima, Karna, …). Shift them if the character stands differently, but keep the same joint names.

## Workflow when invoked

1. **Parse args.** Require `<name>` and `--channel`. If missing, ask once and stop.
2. **Resolve repo root** (`git rev-parse --show-toplevel`, or current working directory).
3. **Check the channel.**
   - If `style/<channel>/svg/` exists: read 1–2 existing SVGs to match proportions/line weights, and read `config/channels/<channel>.yaml` → `art_style.palette` for colors.
   - If it does not exist: scaffold `style/<channel>/svg/`, confirm with the user what art direction to follow (reference a known channel, e.g. "like `gita` but anime-bolder") before producing the first character. Do not invent a style silently.
4. **Write the SVG** at `style/<channel>/svg/<name>.svg`. Author paths directly as XML — SVG needs no model. Match the skeleton above; apply the `--style` hint to clothing, hair, props, skin tone.
5. **Update `pivots.json`.** Read `style/<channel>/svg/pivots.json` (create if missing with `{}`), add a TitleCase key for the character containing `pivots`, `rest` (usually `{}`), and `canvas: [600, 1066]`. Every `data-pivot` in the SVG must appear here, including props.
6. **Verify well-formedness:**
   ```bash
   xmllint --noout "style/<channel>/svg/<name>.svg"
   ```
   If `xmllint` is missing, fall back to `python3 -c "import xml.etree.ElementTree as E; E.parse('…')"`.
7. **Preview (optional but recommended).** Tell the user:
   ```bash
   open -a "Google Chrome" style/<channel>/svg/<name>.svg
   ```
   And for a thumbnail: use the headless Chrome snippet from `style/gita/svg/README.md`.
8. **Report** the two paths written, the joint list, and any pivots that diverge from the standing-pose defaults. Do not commit — the user reviews first.

## Pitfalls

- Omitting `data-pivot` on a group = that joint sits in world coords; the rigger still rotates it, but about `(0, 0)` → the limb flies offscreen.
- Pivot in the SVG but missing from `pivots.json` = rigger has no angle target for that joint; it never animates.
- Using `<image href="…">` for art = fails the "path-based only" rule and breaks Remotion's SSR of the asset.
- Numeric-only ids (`<g id="1">`) are invalid across tooling. Use the standard joint names.
- A character with `_back` layers (e.g. a quiver drawn behind the torso like Arjuna's `torso_back`) needs that extra group registered too; it's rotated in lockstep with its front partner — document it in your report so the rigger wiring is updated.

## Guardrails

- One character per invocation. Do not batch-generate a roster.
- Do not modify `remotion/src/*.tsx`. The rigger is channel-agnostic; it already handles any pivots you register.
- Do not touch `config/channels/<channel>.yaml` unless the user asks — palette is input, not output.
