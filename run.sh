#!/usr/bin/env bash
# run.sh — single entry point for cosmosStudio.
#
#   ./run.sh <episode-id> [--channel <ch>]     render an episode (auto-detects channel)
#   ./run.sh --keep-voice <id>                 re-render with existing voice-over (visuals/mix only)
#   ./run.sh new [--channel <ch>] <id>         scaffold stub authored.yaml + recipe.json
#   ./run.sh clips [--channel <ch>] <id>       generate/cache ai_video keyframes + LTX clips only
#   ./run.sh image --prompt "..." --out ...    generate a 9:16 keyframe image via mflux
#   ./run.sh voice-samples [--adapter ...]     pre-generate preset voice audition WAVs
#   ./run.sh list [--channel]                  list episodes under content/ (all channels, or --gita)
#   ./run.sh doctor                            verify local toolchain (ffmpeg, node, python, TTS, MLX)
#   ./run.sh web                               launch the web dashboard at http://localhost:3000
#   ./run.sh tests                             run pytest + ruff + tsc + shellcheck (skips missing tools)
#   ./run.sh audition <respell>...             audition one or more Parler respelling
#   ./run.sh describe [--channel <ch>] <id> [--translation "..."]  generate YT + IG descriptions
#   ./run.sh --help                            this message
#
# Examples:
#   ./run.sh new bg-01-04                      # scaffold Gita episode
#   ./run.sh new --channel mythology ram-setu  # scaffold AI-video channel episode
#   ./run.sh bg-01-04                          # render it
#   ./run.sh web                               # browse channels + render from the browser
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd)"
DEFAULT_CHANNEL="gita"

usage() {
  sed -n '2,/^set -euo pipefail/p' "$0" | sed 's/^# \?//; /set -euo/d'
  exit 0
}

cmd="${1:-}"
case "$cmd" in
  ""|--help|-h|help) usage ;;

  web)
    if [ ! -x "$REPO/.venv/bin/python" ]; then
      echo "no .venv found — run: uv pip install -e \".[web]\"" >&2
      exit 1
    fi
    if ! "$REPO/.venv/bin/python" -c "import fastapi, uvicorn" 2>/dev/null; then
      echo "web deps missing — installing fastapi + uvicorn..."
      uv pip install -e ".[web]"
    fi
    PORT="${PORT:-3000}" exec "$REPO/.venv/bin/python" -m web.app
    ;;

  doctor)
    echo "── cosmosStudio doctor ──"
    ok()   { printf "  ✅ %-18s %s\n" "$1" "$2"; }
    warn() { printf "  ⚠️  %-18s %s\n" "$1" "$2"; }
    miss() { printf "  ❌ %-18s %s\n" "$1" "$2"; }

    for bin in ffmpeg ffprobe node npx uv; do
      if p=$(command -v "$bin" 2>/dev/null); then ok "$bin" "$p"; else miss "$bin" "install via brew"; fi
    done

    if [ -x "$REPO/.venv/bin/python" ]; then
      ok "python .venv" "$("$REPO/.venv/bin/python" --version 2>&1)"
    else
      miss "python .venv" "run: uv venv .venv && uv pip install -e '.[dev,web]'"
    fi

    if [ -d "$REPO/remotion/node_modules" ]; then
      ok "remotion deps" "remotion/node_modules present"
    else
      miss "remotion deps" "run: cd remotion && npm install"
    fi

    if [ -x "$REPO/.venv/bin/python" ]; then
      PARLER_PY="$("$REPO/.venv/bin/python" -c "import yaml; print(yaml.safe_load(open('$REPO/config/providers.yaml'))['tts']['free']['python'])" 2>/dev/null || true)"
      PARLER_PY="${PARLER_PY/#\~/$HOME}"
      if [ -n "$PARLER_PY" ] && [ -x "$PARLER_PY" ]; then
        ok "parler venv" "$PARLER_PY"
      else
        warn "parler venv" "not found at ${PARLER_PY:-~/.venvs/parler/bin/python} (optional if using kokoro)"
      fi
    fi

    for mbin in mflux-generate mflux-generate-flux2; do
      if mflux_p=$(command -v "$mbin" 2>/dev/null || ([ -x "$HOME/.local/bin/$mbin" ] && echo "$HOME/.local/bin/$mbin")); then
        ok "$mbin" "$mflux_p"
      else
        warn "$mbin" "optional for local 9:16 keyframes (uv tool install mflux)"
      fi
    done

    LTX_LOC="${LTX_DIR:-}"
    for cand in "$REPO/../ltx-2-mlx" "$HOME/ltx-2-mlx" "$HOME/Desktop/Projects/Personal/ltx-2-mlx"; do
      if [ -z "$LTX_LOC" ] && [ -d "$cand" ]; then LTX_LOC="$cand"; fi
    done
    if [ -n "$LTX_LOC" ] && [ -d "$LTX_LOC" ]; then
      ok "ltx-2-mlx" "$LTX_LOC"
    elif ltx_p=$(command -v ltx-2-mlx 2>/dev/null); then
      ok "ltx-2-mlx" "$ltx_p"
    else
      warn "ltx-2-mlx" "optional for AI video clips (git clone https://github.com/dgrauet/ltx-2-mlx)"
    fi

    if command -v shellcheck >/dev/null 2>&1; then
      ok "shellcheck" "$(command -v shellcheck)"
    else
      warn "shellcheck" "optional lint (brew install shellcheck)"
    fi

    if [ -n "${SSL_CERT_FILE:-}" ] && [ -f "$SSL_CERT_FILE" ]; then
      ok "custom CA bundle" "$SSL_CERT_FILE"
    fi
    exit 0
    ;;

  clips)
    shift
    if [ $# -eq 0 ]; then
      echo "usage: ./run.sh clips [--channel <ch>] [--force] [--images-only] <episode-id>" >&2
      exit 2
    fi
    exec "$REPO/.venv/bin/python" "$REPO/bin/gen-clips.py" "$@"
    ;;

  image)
    shift
    if [ $# -eq 0 ]; then
      echo "usage: ./run.sh image --prompt \"...\" --out style/<ch>/images/<ep>/scene_01.png [--model flux2-klein-4b]" >&2
      exit 2
    fi
    exec "$REPO/.venv/bin/python" -m providers.mflux_image "$@"
    ;;

  voice-samples)
    shift
    exec "$REPO/.venv/bin/python" "$REPO/bin/gen-voice-samples.py" "$@"
    ;;

  describe)
    shift
    if [ $# -eq 0 ]; then
      echo "usage: ./run.sh describe [--channel <ch>] <episode-id> [--translation \"<text>\"]" >&2
      echo "  e.g.  ./run.sh describe hanuman-sindoor" >&2
      echo "        ./run.sh describe bg-01-04-06 --translation \"Behold the mighty army...\"" >&2
      exit 2
    fi
    exec "$REPO/.venv/bin/python" "$REPO/bin/make-description.py" "$@"
    ;;

  audition)
    shift
    if [ $# -eq 0 ]; then
      echo "usage: ./run.sh audition <respell> [more respells ...]" >&2
      echo "  e.g.  ./run.sh audition Dhuryodhanaa Duryodhan Dhur-yoh-dhan" >&2
      exit 2
    fi
    PY="$("$REPO/.venv/bin/python" -c "import yaml; print(yaml.safe_load(open('$REPO/config/providers.yaml'))['tts']['free']['python'])")"
    PY="${PY/#\~/$HOME}"
    if [ ! -x "$PY" ]; then
      echo "Parler venv python not found at: $PY" >&2
      echo "  (configured in config/providers.yaml → tts.free.python)" >&2
      exit 1
    fi
    exec "$PY" "$REPO/bin/audition-name.py" "$@"
    ;;

  tests|test)
    if [ ! -x "$REPO/.venv/bin/python" ]; then
      echo "no .venv found — run: uv pip install -e \".[dev,web]\"" >&2
      exit 1
    fi
    if ! "$REPO/.venv/bin/python" -c "import pytest" 2>/dev/null || [ ! -x "$REPO/.venv/bin/ruff" ]; then
      echo "dev deps missing — installing..."
      uv pip install -e ".[dev,web]"
    fi
    echo "── pytest ──"
    "$REPO/.venv/bin/python" -m pytest "$REPO/tests/" -v
    echo "── ruff ──"
    "$REPO/.venv/bin/ruff" check "$REPO/agent/" "$REPO/providers/" "$REPO/bin/" "$REPO/web/" "$REPO/tests/"
    echo "── bash -n ──"
    bash -n "$REPO/run.sh" "$REPO/bin/render-verse" "$REPO/bin/render-hanuman-scenes.sh" && echo "All bash scripts valid!"
    if command -v node >/dev/null 2>&1 && [ -f "$REPO/web/static/index.html" ]; then
      echo "── web js syntax ──"
      "$REPO/.venv/bin/python" -c "
import re, subprocess, tempfile
html = open('$REPO/web/static/index.html', encoding='utf-8').read()
scripts = re.findall(r'<script>(.*?)</script>', html, re.S)
assert scripts, 'no script block found in web/static/index.html'
with tempfile.NamedTemporaryFile(suffix='.js', mode='w', encoding='utf-8') as f:
    f.write('\n'.join(scripts))
    f.flush()
    subprocess.run(['node', '--check', f.name], check=True)
" && echo "Web UI script syntax OK!"
    fi
    if [ -d "$REPO/remotion/node_modules" ]; then
      echo "── tsc ──"
      ( cd "$REPO/remotion" && npx tsc --noEmit ) && echo "All checks passed!"
    else
      echo "── tsc skipped (remotion/node_modules missing: cd remotion && npm install) ──"
    fi
    if command -v shellcheck >/dev/null 2>&1; then
      echo "── shellcheck ──"
      shellcheck "$REPO/run.sh" "$REPO/bin/render-verse"
    else
      echo "── shellcheck skipped (brew install shellcheck) ──"
    fi
    echo ""
    echo "✅ all checks passed"
    exit 0
    ;;

  list)
    arg="${2:-}"
    arg="${arg#--}"          # strip optional "--" prefix: --gita → gita
    if [ -n "$arg" ]; then
      channels=("$arg")
    else
      channels=()
      for c in "$REPO/content"/*/; do
        [ -d "$c" ] || continue
        channels+=("$(basename "$c")")
      done
    fi
    for ch in "${channels[@]}"; do
      dir="$REPO/content/$ch"
      if [ ! -d "$dir" ]; then
        echo "no channel dir: content/$ch/" >&2
        exit 1
      fi
      echo "Episodes in content/$ch/:"
      for d in "$dir"/*/; do
        [ -d "$d" ] || continue
        id=$(basename "$d")
        [[ "$id" == _* ]] && continue
        has_mp4="  "
        if [ -f "$d/remotion-$id.mp4" ] || [ -f "$d/remotion.mp4" ] || [ -f "$d/final-$id.mp4" ] || [ -f "$d/final-$id-yt.mp4" ]; then
          has_mp4="✓ "
        fi
        has_auth="  "
        [ -f "$d/authored.yaml" ] && has_auth="A"
        has_recipe="  "
        [ -f "$REPO/remotion/public/recipes/$id.json" ] && has_recipe="R"
        printf "  %s %s%s  %s\n" "$has_mp4" "$has_auth" "$has_recipe" "$id"
      done
      echo ""
    done
    echo "  Legend: ✓ rendered mp4 · A authored.yaml · R recipe.json"
    exit 0
    ;;

  new)
    shift
    CHANNEL="$DEFAULT_CHANNEL"
    id=""
    while [ $# -gt 0 ]; do
      case "$1" in
        --channel|-c) CHANNEL="${2:-}"; shift 2 ;;
        --channel=*)  CHANNEL="${1#*=}"; shift ;;
        -*)           echo "unknown option: $1" >&2; exit 2 ;;
        *)            id="$1"; shift ;;
      esac
    done
    if [ -z "$id" ]; then
      echo "usage: ./run.sh new [--channel <ch>] <episode-id>" >&2
      exit 2
    fi
    AUTH="$REPO/content/$CHANNEL/$id/authored.yaml"
    RECIPE="$REPO/remotion/public/recipes/$id.json"
    if [ -f "$AUTH" ] || [ -f "$RECIPE" ]; then
      echo "already exists:"
      [ -f "$AUTH" ] && echo "  $AUTH"
      [ -f "$RECIPE" ] && echo "  $RECIPE"
      echo "refusing to overwrite. Edit them in place or rm them first."
      exit 1
    fi
    mkdir -p "$(dirname "$AUTH")" "$(dirname "$RECIPE")"
    if [ "$CHANNEL" = "gita" ]; then
      cat > "$AUTH" <<EOF
# $AUTH
# Edit, then: ./run.sh $id
topic: "<episode title>"
opener: "<spoken over the title card, ~2 sec>"

facts:
  - claim: "<one-sentence claim>"
    source: "<citation / URL>"
    verified: true

script:
  hook_variants:
    - {text: "<under 12 words, period at end>", score: 8.5}
  setup: >-
    <2–3 sentences setting the scene>
  beats:
    - >-
      <sentence 1 of the argument>
    - >-
      <sentence 2 — the twist>
    - >-
      <sentence 3 — the implication>
  payoff: "<one-sentence conclusion>"
  loop_line: "<~8-word callback>. <CTA question for the viewer>?"
  keywords: [kw1, kw2, kw3]

recitation:
  padas:
    - deva: "<Devanagari line 1>"
      words:
        - {iast: "<word 1>"}
        - {iast: "<word 2>"}
    - deva: "<Devanagari line 2>"
      words:
        - {iast: "<word 1>"}
        - {iast: "<word 2>"}
    - deva: "<Devanagari line 3>"
      words:
        - {iast: "<word 1>"}
    - deva: "<Devanagari line 4>"
      words:
        - {iast: "<word 1>"}
        - {iast: "<word 2>"}

metadata:
  title: "<YouTube title under 60 chars>"
  tags: [tag1, tag2]
  pinned_comment: "<CTA question for the viewer>"
EOF
      cat > "$RECIPE" <<EOF
{
  "verse_id": "$id",
  "channel_bug": "G",
  "audio": "$id/voice.wav",
  "timings": "$id/timings.json",
  "scenes": [
    { "type": "title", "from": 0.0, "to": 3.5,
      "props": { "book_chip": "<BOOK · ID>", "deva": ["<line 1>"], "latin": "<Latin subtitle>" } },
    { "type": "hook", "from": 3.5, "to": 8.0,
      "props": { "eyebrow": "<small line>", "headline": "<BIG>", "chip": "<chip>" } },
    { "type": "outro", "from": 40.0, "to": 46.0,
      "props": { "left_char": "krishna", "right_char": "arjuna", "halo_svg": "lotus",
                 "headline": "<final line>", "chips": ["<chip 1>", "<chip 2>"] } }
  ]
}
EOF
    else
      cat > "$AUTH" <<EOF
# $AUTH
# Edit, then: ./run.sh --channel $CHANNEL $id
episode_id: $id
channel: $CHANNEL
title: "<Short title under 60 chars>"

narration: |
  <Hook sentence — punchy, under 4 seconds.>
  <Story beat 1.>
  <Story beat 2 — the turn.>
  <Payoff sentence.>
EOF
      cat > "$RECIPE" <<EOF
{
  "episode_id": "$id",
  "channel": "$CHANNEL",
  "aspect_ratio": "9:16",
  "width": 1080,
  "height": 1920,
  "fps": 24,
  "scenes": [
    {
      "id": "scene_01_hook",
      "type": "ai_video",
      "cue": "<First 3-5 words of hook>",
      "chip": "<HOOK CHIP>",
      "duration_sec": 4.0,
      "image_prompt": "<9:16 keyframe prompt for mflux>",
      "motion_prompt": "<motion + camera prompt for ltx-2-mlx>"
    }
  ]
}
EOF
    fi
    echo "created ($CHANNEL):"
    echo "  $AUTH"
    echo "  $RECIPE"
    echo ""
    echo "edit both, then: ./run.sh --channel $CHANNEL $id"
    exit 0
    ;;

  *)
    # anything else → treat as render args (episode id + optional flags)
    exec "$REPO/bin/render-verse" "$@"
    ;;
esac
