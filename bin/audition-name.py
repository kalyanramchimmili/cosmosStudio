"""Audition one Parler respelling in a sample sentence before committing to a full render.

    ~/.venvs/parler/bin/python bin/audition-name.py <respelled-form> [...more]

Example:
    ~/.venvs/parler/bin/python bin/audition-name.py Dhuryodhanaa Duryodhan Dhur-yoh-dhan

Each argument is rendered as a separate take in the same sample sentence using the Raghav
narrator description from config/channels/gita.yaml. Wav files land in
content/tts_auditions/names/ and the concatenated reel is at content/tts_auditions/names/all.wav."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import truststore

truststore.inject_into_ssl()

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import torch  # noqa: E402
from parler_tts import ParlerTTSForConditionalGeneration  # noqa: E402
from transformers import AutoTokenizer  # noqa: E402

if len(sys.argv) < 2:
    sys.exit("usage: audition-name.py <respell> [more respells ...]")

OUT = Path("content/tts_auditions/names")
OUT.mkdir(parents=True, exist_ok=True)

DESC = (
    "Raghav speaks calmly, like a storyteller, slightly expressive, at a slightly slow, "
    "unhurried pace. He has an Indian English accent and a deep, warm voice with a low pitch. "
    "The recording is of very high quality, with very clear audio and the voice sounding close up."
)
TEMPLATE = (
    "In the next verse we will see how {w} stepped forward to his teacher. "
    "Subscribe for next verse."
)

dev = "mps" if torch.backends.mps.is_available() else "cpu"
t0 = time.time()
model = ParlerTTSForConditionalGeneration.from_pretrained("ai4bharat/indic-parler-tts").to(dev)
tok = AutoTokenizer.from_pretrained("ai4bharat/indic-parler-tts")
dtok = AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path)
sr = model.config.sampling_rate
print(f"loaded on {dev} in {time.time() - t0:.0f}s")

reel = []
for word in sys.argv[1:]:
    torch.manual_seed(0)
    t = time.time()
    d = dtok(DESC, return_tensors="pt").to(dev)
    p = tok(TEMPLATE.format(w=word), return_tensors="pt").to(dev)
    audio = model.generate(
        input_ids=d.input_ids,
        attention_mask=d.attention_mask,
        prompt_input_ids=p.input_ids,
        prompt_attention_mask=p.attention_mask,
    )
    a = audio.cpu().numpy().squeeze().astype(np.float32)
    f = OUT / f"{word}.wav"
    sf.write(f, a, sr)
    reel += [a, np.zeros(int(0.6 * sr), np.float32)]
    print(f"  {f.name}: {len(a) / sr:.1f}s in {time.time() - t:.0f}s")

if len(sys.argv) > 2:
    sf.write(OUT / "all.wav", np.concatenate(reel), sr)
    print(f"reel: {OUT / 'all.wav'}")
print(f"→ open {OUT}")
