# Gita channel

Channel-specific guide for the Bhagavad Gita verse-by-verse series. For the generic pipeline, see the top-level `README.md` / `development.md`. For CLI commands see `run.md`.

---

## Episode shape

Each episode = one verse (`bg-01-03`) or a tight cluster (`bg-01-04-06` covers 1.4–1.6).

Four things each `authored.yaml` ships:

1. **Chanted Sanskrit opener** (`recitation.padas`) — Devanagari padas chanted by Parler's "Aman" voice. Plays AFTER the English hook so the reel has a reason to stay in the first 2 seconds (see "Playback order" below).
2. **English script** (`script.*`) — hook → setup → beats → payoff → loop_line, narrated by Parler's "Raghav" voice.
3. **YT + IG metadata** (`metadata.*`) — titles and descriptions. The NEXT verse's `metadata.youtube.title` is what the teaser outro voice reads at the end of THIS verse (auto-chain, no manual wiring).

The render pipeline adds a voiced teaser outro automatically (two platform variants, `final-yt.mp4` + `final-ig.mp4`). No per-episode CTA wiring.

### Playback order

The final `voice.wav` layers in this order:

```
[hook + opener spoken]  →  [gap]  →  [Sanskrit recitation]  →  [gap]  →  [setup + beats + payoff + loop]
      ~3–5 s                              ~8–9 s                              rest of narration
```

`regen-voice.py` synthesizes everything in one Parler pass, then slices the English audio at the end of the `hook + opener` so the hook plays first. Scene plan in every recipe matches this order: scene index 0 is `hook`, index 1 is `title` (over recitation), index 2+ are cued to the main narration. `mix-audio.py` auto-pins `hook.to` and `title.from` to the `pre_hook` span from `voice_parts.json` — the author doesn't eyeball static times.

Thumbnail (`bin/render-verse [5b/7]`) is extracted at the midpoint of the hook span, so `thumb.jpg` shows the hook headline + character.

---

## Authoring rules

See **[`content/gita/AGENT.md`](../../content/gita/AGENT.md)** — short, actionable rules for writing `authored.yaml` + `recipe.json` (script fields, cues, respellings, teaser auto-chain, when to re-render). That file is the single source of truth for authoring; read it before touching any verse.

---

## Teaser auto-chain

The "In the next verse we will see how …" voice at the end of every episode is built automatically.

- The pipeline scans `content/gita/` for the next-numbered dir — handles both single verses (`bg-01-03 → bg-01-04`) and range verses (`bg-01-04-06 → bg-01-07`).
- Reads the next verse's `metadata.youtube.title`, strips the `Gita X.Y[-Z]:` prefix, and generates one Parler clip per platform (YT says "Subscribe for next verse", IG says "Follow for next verse"). Both clips are EQ + loudness-matched to the main narration so the cut sounds continuous.
- Your only job is keeping the next verse's YT title clean and short — one strong sentence. No colons (they'll be swapped to commas for TTS). No diacritics.
- If the next verse's `authored.yaml` doesn't exist yet (e.g. you're on the latest verse), the pipeline falls back to the static `_outro/subscribe_cta.mp4` and produces a single `final.mp4`.

---

## Recitation padas — the dict shape

The reciter needs to know how many words each pada has so word-level caption timings line up. Shape:

```yaml
recitation:
  padas:
    - deva: "दृष्ट्वा तु पाण्डवानीकं"
      words:
        - {iast: "dṛiṣhṭvā"}
        - {iast: "tu"}
        - {iast: "pāṇḍavānīkaṁ"}
    - deva: "व्यूढं दुर्योधनस्तदा"
      words:
        - {iast: "vyūḍhaṁ"}
        - {iast: "duryodhanastadā"}
    # 2 more padas …
```

- `deva` is the Devanagari string fed to Parler's reciter.
- `words[].iast` are the romanised words — used only to weight per-word duration inside each pada.
- Verse-end markers (`।`, `॥N॥`) are omitted; they're not spoken.

To skip the chant entirely, leave `recitation:` out.

### Pre-rendered recitation

If a clean recitation already exists (e.g. produced out-of-band and saved as a wav), drop it at `content/gita/_slokas/<episode>-sloka-f5_tts.wav`. `regen-voice.py` splices that file instead of re-generating. The `-f5_tts-` suffix is historical; the file can come from any TTS.

---

## Voices (Parler descriptions)

`config/channels/gita.yaml → voice.parler`:

- **Raghav** — narrator. *"Indian English, deep and warm, slightly expressive, slow and unhurried."*
- **Aman** — reciter. *"Slow and reverent, deep and steady with a low pitch, like a temple chant."*

Narration tones (`voice.parler.tones`): `calm` (default), `hushed`, `grave`, `warm`, `tense`, `anxious`. Prefix a sentence in the authored script with `{hushed}` or similar to switch tone mid-narration.

---

## Shipped assets

**Characters (19, all rigged):** `arjuna, bhima, bhishma, dhritarashtra, sanjaya, duryodhana, drona, draupadi, karna, yudhishthira, nakula_sahadeva, kunti, gandhari, shakuni, abhimanyu, dushasana, krishna, krishna_vishvarupa, vyasa`

**Backgrounds (7):** `bg_battlefield, bg_battlefield_dusk, bg_palace, bg_sabha_court, bg_celestial, bg_ashram, bg_chariot_interior`

**Props / overlays:** `army_kaurava, army_pandava, chariot, oil_lamp, gandiva_bow, panchajanya_conch, pandava_conches, sudarshana_chakra, gada_mace, lotus, inverted_tree, saree_cloth, fire_flames, fire_torch, lamp_flame_variants, god_rays, dust_haze, mist, celestial_halo, audience_silhouettes, horse_silhouettes, child_silhouettes, banners_flags, devanagari_plaque_frame, plaque_dharmakshetre, plaque_chapter, plaque_sloka_wide`

**Poses** (used in `dialogue` / `reflection` / `spotlight`): `idle, sanjaya_reporting, dhrit_grieving, dhrit_listening`. New poses go in `remotion/src/GitaShort.tsx` (channel-level code, not per-episode).

After drawing new SVGs in `style/gita/svg/`, mirror to Remotion's public dir:

```
cp style/gita/svg/*.svg remotion/public/svg/
```

Then they're usable as `svg/<name>.svg` in recipe props.

---

## Episode id convention

`bg-<chapter>-<verse>` — e.g. `bg-01-02`, `bg-02-47`. Multi-verse episodes name every verse in the range: `bg-01-04-06` covers 1.4–1.6, `bg-01-07-08` would cover 1.7–1.8.

`bin/render-verse` derives the Remotion composition id by stripping `bg-` and dropping dashes, then prepending `Bg`:
- `bg-01-02` → `Bg0102`
- `bg-01-04-06` → `Bg010406`

The next-verse scanner reads the LAST number in the id as "current end" and searches for a dir whose name starts with `bg-<chapter>-<end+1>`.

---

## Diversify the reel look

Three knobs available in each recipe to keep episodes from feeling repetitive:

- **Backgrounds** (`scene.props.background`) — 7 bg SVGs. Mix 2–3 different ones per episode and vary which combo across sibling episodes. The battlefield pair reads "two armies" scene; palace/sabha_court reads "indoor tension"; ashram reads "teacher setting"; celestial reads "elevated stakes".
- **Music beats** (`scene.music`): `drop` / `low` / `swell` — alter ducking of the tanpura bed per scene. Mix them up so the audio bed has a rhythm.
- **Character choice** — spotlight the character being named/discussed, not always the protagonist. `bhishma` / `karna` / `bhima` are all rigged — use them when the script references them.
