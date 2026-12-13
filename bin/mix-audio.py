"""Scene timing + sound design for one episode. Called by bin/render-verse after regen-voice.

Usage:  python bin/mix-audio.py <EPISODE_ID> [--channel <ch>]

1. Cues: a recipe scene may carry `"cue": "<first words spoken in it>"`. Its `from` is then
   set from timings.json (and the previous scene's `to` follows), so scenes stay in sync
   whatever voice or speed produced the audio. Cues are searched in order, so a phrase that
   repeats later ("my sons") resolves to the occurrence after the previous cue. Scenes without
   a cue keep their hand-set times. The recipe is rewritten only if a time changed.
2. Sound: music bed (assets/music/<mood>/ or a generated tanpura drone) ducked under the voice,
   scene SFX (gita.yaml `sfx:` per scene type; a scene's `"sfx"` overrides, `null` = none),
   a soft whoosh on each scene change, temple reverb on the Sanskrit recitation, then
   two-pass loudnorm to gita.yaml `audio.target_lufs` / `true_peak_db`.
3. Story dynamics: a scene's `"music": "drop" | "low" | "swell"` shapes the bed under it
   (gita.yaml `audio.music_moves` dB), and top-level `"sfx_cues": [{"cue": "<words>",
   "kind": "heartbeat", "db": -10}]` places an effect on a spoken phrase.

Writes content/gita/<VERSE_ID>/mix.wav (+ mix.json report)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from agent.channels import channel_config, resolve_channel  # noqa: E402
from providers import audio_fx  # noqa: E402

TAIL = 0.5  # Root.tsx renders timings.duration + 15 frames


def norm(w: str) -> str:
    return re.sub(r"[^\w]", "", w.lower())


def find(words: list[dict], cue: str, pos: int = 0) -> int | None:
    toks = [norm(w["word"]) for w in words]
    want = [norm(w) for w in cue.split()]
    return next(
        (i for i in range(pos, len(toks) - len(want) + 1) if toks[i : i + len(want)] == want), None
    )


def resolve_cues(recipe: dict, words: list[dict], duration: float) -> bool:
    toks = [norm(w["word"]) for w in words]
    pos, changed = 0, False
    scenes = recipe["scenes"]
    for k, sc in enumerate(scenes):
        cue = sc.get("cue")
        if not cue:
            continue
        want = [norm(w) for w in cue.split()]
        hit = next(
            (i for i in range(pos, len(toks) - len(want) + 1) if toks[i : i + len(want)] == want),
            None,
        )
        if hit is None:
            sys.exit(f"    cue not found after word {pos}: scene {k} ({sc['type']}) {cue!r}")
        pos = hit + len(want)
        start = 0.0 if k == 0 else round(max(words[hit]["start"] - 0.15, 0), 2)
        if sc.get("from") != start:
            sc["from"], changed = start, True
        if k and scenes[k - 1].get("to") != start:
            scenes[k - 1]["to"], changed = start, True
    end = round(duration + TAIL, 2)
    if any(sc.get("cue") for sc in scenes) and scenes[-1].get("to") != end:
        scenes[-1]["to"], changed = end, True
    return changed


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("episode_id")
    ap.add_argument("--channel", default=None)
    args = ap.parse_args()

    vid = args.episode_id
    recipe_path = REPO / "remotion/public/recipes" / f"{vid}.json"
    recipe = json.loads(recipe_path.read_text())
    channel = resolve_channel(REPO, vid, args.channel or recipe.get("channel"))
    job = REPO / "content" / channel / vid
    timings = json.loads((job / "timings.json").read_text())
    parts_path = job / "voice_parts.json"
    parts = json.loads(parts_path.read_text()) if parts_path.exists() else {}
    ch = channel_config(REPO, channel)
    a = ch["audio"]

    changed = resolve_cues(recipe, timings["words"], timings["duration"])
    # Hook-first flow (voice.wav starts with the hook, then recitation, then rest).
    # If the recipe has hook at idx 0 and title at idx 1, pin them to the actual
    # pre_hook + recitation spans so the author doesn't eyeball static times.
    pre = parts.get("pre_hook")
    rec = parts.get("recitation")
    scenes = recipe.get("scenes", [])
    if pre and rec and len(scenes) >= 2 and scenes[0].get("type") == "hook" \
            and scenes[1].get("type") == "title":
        hook_end = round(pre[1], 2)
        rec_end = round(rec[1], 2)
        if scenes[0]["to"] != hook_end:
            scenes[0]["to"], changed = hook_end, True
        if scenes[1]["from"] != hook_end:
            scenes[1]["from"], changed = hook_end, True
        if scenes[1]["to"] != rec_end:
            scenes[1]["to"], changed = rec_end, True
    # chanted verse: its end and each pada's span, for the title plaque + Sanskrit captions
    auth = yaml.safe_load((job / "authored.yaml").read_text()) or {}
    padas = (auth.get("recitation") or {}).get("padas") or []
    if parts.get("recitation"):
        if padas and isinstance(padas[0], dict):
            # the chant may follow a spoken hook: start at its first word, not at word 0
            w, r0 = timings["words"], parts["recitation"][0]
            lines, k = [], next((i for i, x in enumerate(w) if x["start"] >= r0 - 0.01), 0)
            for pd in padas:
                n = len(pd["words"])
                lines.append([round(w[k]["start"], 2), round(w[k + n - 1]["end"], 2)])
                k += n
        else:
            lines = []  # pre-rendered sloka: no per-pada word splits
        rec_info = {"end": round(parts["recitation"][1], 2), "lines": lines}
        if parts["recitation"][0] > 0:  # chant after a spoken hook (recitation.after_hook)
            rec_info = {"start": round(parts["recitation"][0], 2), **rec_info}
        if recipe.get("recitation") != rec_info:
            recipe["recitation"], changed = rec_info, True
    if changed:
        recipe_path.write_text(json.dumps(recipe, indent=2, ensure_ascii=False) + "\n")
        print(
            "    [cues] scene times updated: "
            + ", ".join(f"{s['type']} {s['from']:.1f}" for s in recipe["scenes"])
        )
    last = float(recipe["scenes"][-1].get("to") or timings["duration"])
    if last < timings["duration"]:
        print(
            f"    [cues] WARN: scenes end at {last:.1f}s "
            f"but the voice runs {timings['duration']:.1f}s"
        )

    sec = round(timings["duration"] + TAIL, 3)
    sfx_map = ch.get("sfx") or {}
    cues = []
    for k, sc in enumerate(recipe["scenes"]):
        if "from" not in sc:
            continue
        kind = sc["sfx"] if "sfx" in sc else sfx_map.get(sc["type"])
        if kind:
            cues.append(
                (
                    sc["from"] + (0.05 if k == 0 else 0.0),
                    kind,
                    float(a.get("sfx_db", {}).get(kind, -6)),
                )
            )
        if k and a.get("whoosh_on_cut", True):
            cues.append(
                (sc["from"] - 0.35, "whoosh", float(a.get("sfx_db", {}).get("whoosh", -16)))
            )

        # Quiz countdown: one tick per second over the scene's last `countdown` seconds.
        n = int((sc.get("props") or {}).get("countdown") or 0) if sc["type"] == "quiz" else 0
        for j in range(n):
            cues.append((sc["to"] - n + j, "tick", float(a.get("sfx_db", {}).get("tick", -10))))

    for c in recipe.get("sfx_cues", []):
        i = find(timings["words"], c["cue"])
        if i is None:
            sys.exit(f"    sfx cue not found: {c['cue']!r}")
        cues.append(
            (
                timings["words"][i]["start"] + float(c.get("offset", -0.2)),
                c["kind"],
                float(c.get("db", -10)),
            )
        )

    bed = audio_fx.music_bed(
        REPO / "assets/music", ch.get("music_mood", "devotional"), sec, job / "music.wav"
    )
    moves = a.get("music_moves") or {"drop": -18, "low": -6, "swell": 4}
    spans = [
        (sc["from"], sc["to"], float(moves[sc["music"]]))
        for sc in recipe["scenes"]
        if sc.get("music") and "from" in sc and "to" in sc
    ]
    if spans:
        audio_fx.music_envelope(bed, spans)
    fx = audio_fx.sfx_track(cues, sec, job / "sfx.wav")
    rec = parts.get("recitation")
    voice_lufs = audio_fx.loudness(job / "voice.wav")["integrated"]
    music_db = round(
        voice_lufs + float(a["music_under_voice_db"]) - audio_fx.loudness(bed)["integrated"], 2
    )
    got = audio_fx.mix(
        job / "voice.wav",
        bed,
        fx,
        job / "mix.wav",
        sec=sec,
        music_db=music_db,
        sfx_db=float(a.get("sfx_master_db", -8)),
        reverb_spans=[tuple(rec)] if rec else [],
        lufs=float(a["target_lufs"]),
        tp=float(a["true_peak_db"]),
    )
    report = {
        "seconds": sec,
        "sfx": [{"t": round(t, 2), "kind": k, "db": d} for t, k, d in cues],
        "music": bed.name,
        "music_moves": spans,
        "music_gain_db": music_db,
        "recitation_reverb": rec,
        "measured": got,
    }
    (job / "mix.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        f"    [mix] {len(cues)} sfx, {got['integrated']:.1f} LUFS, "
        f"TP {got['true_peak']:.1f} dBFS → {job / 'mix.wav'}"
    )


if __name__ == "__main__":
    main()
