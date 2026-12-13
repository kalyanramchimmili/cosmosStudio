"""Indic Parler-TTS worker (ai4bharat/indic-parler-tts, Apache-2.0 weights).

Runs in its own venv (torch + parler-tts), NOT the project .venv:
    <parler python> providers/parler_worker.py job.json

job.json: {"model": "ai4bharat/indic-parler-tts",
           "items": [{"text": "...", "description": "...", "seed": 0, "out": "/abs/clip.wav"}, ...]}
Loads the model once and writes one wav per item at the model's native rate.
providers/indic_parler.py builds the job and stitches the clips.
"""
from __future__ import annotations

import json
import sys
import time

import truststore

truststore.inject_into_ssl()  # macOS keychain certs: works behind TLS-inspecting proxies

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import torch  # noqa: E402
from parler_tts import ParlerTTSForConditionalGeneration  # noqa: E402
from transformers import AutoTokenizer  # noqa: E402


def main() -> None:
    with open(sys.argv[1], encoding="utf-8") as fh:
        job = json.load(fh)
    name = job.get("model", "ai4bharat/indic-parler-tts")
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    t0 = time.time()
    model = ParlerTTSForConditionalGeneration.from_pretrained(name).to(dev)
    tok = AutoTokenizer.from_pretrained(name)
    dtok = AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path)
    sr = model.config.sampling_rate
    print(f"[parler] loaded on {dev} in {time.time() - t0:.0f}s", flush=True)
    for it in job["items"]:
        torch.manual_seed(int(it.get("seed", 0)))
        t = time.time()
        d = dtok(it["description"], return_tensors="pt").to(dev)
        p = tok(it["text"], return_tensors="pt").to(dev)
        extra = {"max_length": int(it["max_length"])} if it.get("max_length") else {}
        audio = model.generate(input_ids=d.input_ids, attention_mask=d.attention_mask,
                               prompt_input_ids=p.input_ids, prompt_attention_mask=p.attention_mask, **extra)
        a = audio.cpu().numpy().squeeze().astype(np.float32)
        sf.write(it["out"], a, sr)
        print(f"[parler] {len(a) / sr:4.1f}s in {time.time() - t:3.0f}s  {it['text'][:60]}", flush=True)


if __name__ == "__main__":
    main()
