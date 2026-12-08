#!/usr/bin/env bash
# run.sh — single entry point for cosmosStudio.
#
#   ./run.sh <episode-id>          render an episode (requires authored.yaml + recipe.json)
#   ./run.sh --keep-voice <id>     re-render with the existing voice-over (visuals / mix changes only)
#   ./run.sh new <episode-id>      scaffold stub authored.yaml + recipe.json for a new episode
#   ./run.sh list [--channel]      list episodes under content/ (all channels by default, or --gita to scope)
#   ./run.sh web                   launch the web dashboard at http://localhost:3000
#   ./run.sh tests                 run pytest + ruff + tsc + shellcheck (skips missing tools)
#   ./run.sh audition <respell>... audition one or more Parler respellings (~30 s model load + ~5 s/word)
#   ./run.sh --help                this message
#
# Examples:
#   ./run.sh new bg-01-04          # creates empty authored.yaml + recipe.json
#   # ... edit those two files ...
#   ./run.sh bg-01-04              # render it
#   ./run.sh web                   # browse channels + render from the browser
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd)"
CHANNEL="gita"   # TODO: make this an arg once a second channel ships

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
    arg="${arg#--}"          # strip optional "--" prefix: --bhakti → bhakti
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
        [[ "$id" == _* ]] && continue   # skip _slokas and other underscore-prefix dirs
        has_mp4="  "
        [ -f "$d/remotion.mp4" ] && has_mp4="✓ "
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
    id="${2:-}"
    if [ -z "$id" ]; then
      echo "usage: ./run.sh new <episode-id>" >&2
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
    echo "created:"
    echo "  $AUTH"
    echo "  $RECIPE"
    echo ""
    echo "edit both, then: ./run.sh $id"
    exit 0
    ;;

  *)
    # anything else → treat as an episode id and render
    exec "$REPO/bin/render-verse" "$@"
    ;;
esac
