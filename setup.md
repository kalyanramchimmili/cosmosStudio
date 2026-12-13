# Setup — one-time machine prep

Install dependencies, verify local tools, and optionally configure AI image/video generation. After this, see [development.md](development.md).

---

## Requirements

- **macOS** (Apple Silicon recommended for MLX/AI video) or Linux
- **Python 3.11+**
- **Node 18+**
- **ffmpeg** + **ffprobe** on `$PATH`
- **uv** (or `pip`) for Python package management

---

## Step 1: Python environment

```bash
uv venv
uv pip install -e ".[dev,web]"
```

Installs core pipeline deps (`kokoro-onnx`, `faster-whisper`, `pydantic`, `pyyaml`, `numpy`, `truststore`) plus `pytest`/`ruff` and the FastAPI dashboard (`fastapi`, `uvicorn`).

### Voice backends (pick one or install all)

1. **Indic Parler-TTS (default)** — description-driven expressive speech (Apache-2.0 weights). Requires PyTorch in its own venv (`providers/parler_worker.py`):
   ```bash
   uv venv --python 3.12 ~/.venvs/parler
   VIRTUAL_ENV=~/.venvs/parler uv pip install "git+https://github.com/huggingface/parler-tts.git" soundfile truststore "protobuf>=5.26"
   ```
   The model is gated: agree to access on [ai4bharat/indic-parler-tts](https://huggingface.co/ai4bharat/indic-parler-tts), create a Read token, then run `~/.venvs/parler/bin/hf auth login`.
2. **Kokoro-82M** — fast local multi-voice synthesis with IPA lexicon support (Apache-2.0 weights):
   ```bash
   mkdir -p data/models && cd data/models
   curl -LO https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
   curl -LO https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
   cd ../..
   ```
3. **F5-TTS (optional)** — zero-shot voice cloning (CC-BY-NC non-commercial weights):
   ```bash
   uv pip install -e ".[f5]"
   ```
   Set `tts.free.adapter: f5_tts` in `config/providers.yaml` and see Step 4 below.

Pre-generate preset audition WAVs for the Studio UI anytime with:

```bash
./run.sh voice-samples --adapter kokoro   # or --adapter all
```

---

## Step 2: Node toolchain (Remotion)

```bash
cd remotion
npm install
cd ..
```

Installs Remotion 4, React, and headless Chrome dependencies.

---

## Step 3: Verify system tools & optional AI video stack

**macOS:**
```bash
brew install ffmpeg
```

**Optional — Local AI keyframes (`mflux`) & AI video (`ltx-2-mlx`) for `ai_video` / `stills` channels (Apple Silicon):**

- **Keyframes (`mflux` / FLUX.2 Klein)**:
  ```bash
  uv tool install mflux
  ```
- **LTX-2 MLX (`ltx-2-mlx`)**:
  ```bash
  git clone https://github.com/dgrauet/ltx-2-mlx.git ~/ltx-2-mlx
  cd ~/ltx-2-mlx && uv sync --all-extras && cd -
  ```
  Or set `LTX_DIR=/path/to/ltx-2-mlx`. Use `dgrauet/ltx-2.3-mlx-q4` (default in `providers/ltx_video.py`) for typical laptop unified-memory budgets.

**Check everything at once:**
```bash
./run.sh doctor
```

---

## Step 4: Voice-clone sample (F5-TTS only)

If using `f5_tts`, record 10–15 seconds of clear mono speech (`22.05 kHz` WAV):

1. Save as `content/tts_auditions/ref_<your_name>.wav`.
2. Point `config/providers.yaml` → `tts.free.sample` at it.
3. Set `voice.sample_text` in `config/channels/<channel>.yaml` to the exact transcript word for word.

Voice references stay local and gitignored.

---

## Step 5: Pronunciations lexicon (optional)

Words a TTS backend mispronounces go in `config/channels/<channel>.yaml` under `voice.pronunciations` (Kokoro/F5), `voice.ipa` (Kokoro IPA), or `voice.parler.respell` (Parler):

```yaml
pronunciations:
  Yosemite: "Yoh-sem-it-ee"
  Nguyen:   "Ngwen"
```

Captions always display the original spelling from `authored.yaml`; respellings apply only to the synthesized audio. Channel-specific lexicons live in each channel's config and `docs/<channel>/README.md`.

---

## Step 6: Smoke test

Run the test suite and verify the toolchain:

```bash
./run.sh doctor
./run.sh tests
```

Or launch the Studio UI:

```bash
./run.sh web                 # http://localhost:3000
```

---

## Troubleshooting

- **`ffmpeg: command not found`**: Install via `brew install ffmpeg` (macOS) or your system package manager.
- **`Parler venv python not found`**: Install the separate venv in Step 1 (`~/.venvs/parler`) or switch a channel's `voice.adapter` to `kokoro`.
- **`sample_text mismatch` (F5-TTS)**: `sample_text` must match your reference WAV transcript word for word.

---

**Next:** [development.md](development.md) — author and render your first episode. · **Back:** [README.md](README.md)
