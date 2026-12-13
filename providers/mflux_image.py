"""Local Apple Silicon image generation via mflux (with optional fal.ai fallback).

Supports both FLUX.1 (`mflux-generate`: `schnell`, `dev`) and FLUX.2
(`mflux-generate-flux2`: `flux2-klein-4b`, `flux2-klein-9b`), with SHA-256
caching so unchanged keyframes are skipped on re-run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import urllib.request
from pathlib import Path
from typing import Any


def find_mflux_bin(model: str = "schnell") -> str | None:
    """Locate the matching mflux CLI (`mflux-generate-flux2` for `flux2*`, else `mflux-generate`)."""
    names = (
        ["mflux-generate-flux2", "mflux-generate"]
        if model.startswith("flux2")
        else ["mflux-generate"]
    )
    for name in names:
        found = shutil.which(name)
        if found:
            return found
        local_bin = Path.home() / ".local" / "bin" / name
        if local_bin.is_file():
            return str(local_bin)
    return None


def compute_image_cache_key(
    *,
    prompt: str,
    model: str,
    quantize: int,
    steps: int,
    width: int,
    height: int,
    seed: int,
    backend: str,
) -> str:
    """Return a deterministic SHA-256 digest covering all image generation inputs."""
    payload = {
        "prompt": prompt,
        "model": model,
        "quantize": quantize,
        "steps": steps,
        "width": width,
        "height": height,
        "seed": seed,
        "backend": backend,
    }
    raw = json.dumps(payload, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _tls_env() -> dict[str, str]:
    """Preserve environment and inject a local corporate CA bundle if present."""
    env = dict(os.environ)
    ca_bundle = Path("/tmp/ca-with-zscaler.pem")
    if ca_bundle.is_file():
        env.setdefault("SSL_CERT_FILE", str(ca_bundle))
        env.setdefault("REQUESTS_CA_BUNDLE", str(ca_bundle))
    return env


def _read_meta(meta_path: Path) -> dict[str, Any]:
    if not meta_path.is_file():
        return {}
    try:
        return json.loads(meta_path.read_text())
    except Exception:
        return {}


def default_steps_for_model(model: str) -> int:
    """Return sensible inference step defaults per FLUX model family."""
    if model.startswith("flux2-klein") or model == "schnell":
        return 4
    return 20


def generate_image(
    *,
    prompt: str,
    output_path: Path,
    model: str = "flux2-klein-4b",
    quantize: int = 8,
    steps: int | None = None,
    width: int = 832,
    height: int = 1216,
    seed: int = 42,
    low_ram: bool = False,
    backend: str = "auto",
    force: bool = False,
) -> Path:
    """Generate a vertical 9:16 keyframe PNG using mflux (or fal.ai fallback)."""
    resolved_steps = steps if steps is not None else default_steps_for_model(model)
    mflux_bin = find_mflux_bin(model)
    if backend == "auto":
        if mflux_bin:
            chosen = "mflux"
        elif os.environ.get("FAL_KEY"):
            chosen = "fal"
        else:
            raise RuntimeError(
                "No image backend available: install mflux (`uv tool install mflux`) "
                "or set FAL_KEY for fal.ai fallback."
            )
    else:
        chosen = backend

    cache_key = compute_image_cache_key(
        prompt=prompt,
        model=model,
        quantize=quantize,
        steps=resolved_steps,
        width=width,
        height=height,
        seed=seed,
        backend=chosen,
    )
    meta_path = output_path.with_suffix(output_path.suffix + ".meta.json")
    if not force and output_path.is_file() and _read_meta(meta_path).get("sha256") == cache_key:
        return output_path

    output_path.parent.mkdir(parents=True, exist_ok=True)

    if chosen == "mflux":
        if not mflux_bin:
            raise RuntimeError(f"{model} CLI not found on PATH or ~/.local/bin")
        cmd = [
            mflux_bin,
            "--model",
            model,
            "--quantize",
            str(quantize),
            "--steps",
            str(resolved_steps),
            "--seed",
            str(seed),
            "--width",
            str(width),
            "--height",
            str(height),
            "--prompt",
            prompt,
            "--output",
            str(output_path),
        ]
        if low_ram:
            cmd.append("--low-ram")
        subprocess.run(cmd, env=_tls_env(), check=True)
    elif chosen == "fal":
        if not os.environ.get("FAL_KEY"):
            raise RuntimeError("FAL_KEY environment variable is required for fal backend")
        try:
            import fal_client  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError("fal-client not installed (`pip install fal-client`)") from exc
        result = fal_client.subscribe(
            "fal-ai/flux/schnell",
            arguments={
                "prompt": prompt,
                "image_size": "portrait_16_9",
                "num_inference_steps": resolved_steps,
                "seed": seed,
            },
        )
        url = result["images"][0]["url"]
        output_path.write_bytes(urllib.request.urlopen(url).read())
    else:
        raise ValueError(f"unsupported image backend: {chosen!r}")

    meta_path.write_text(
        json.dumps(
            {
                "sha256": cache_key,
                "backend": chosen,
                "model": model,
                "steps": resolved_steps,
                "width": width,
                "height": height,
                "seed": seed,
            },
            indent=2,
        )
        + "\n"
    )
    return output_path


def _cli() -> None:
    ap = argparse.ArgumentParser(description="Generate a 9:16 keyframe image via mflux.")
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--out", "--output", dest="out", required=True)
    ap.add_argument("--model", default="flux2-klein-4b")
    ap.add_argument("--quantize", type=int, default=8)
    ap.add_argument("--steps", type=int, default=None)
    ap.add_argument("--width", type=int, default=832)
    ap.add_argument("--height", type=int, default=1216)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--low-ram", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    out = generate_image(
        prompt=args.prompt,
        output_path=Path(args.out),
        model=args.model,
        quantize=args.quantize,
        steps=args.steps,
        width=args.width,
        height=args.height,
        seed=args.seed,
        low_ram=args.low_ram,
        force=args.force,
    )
    print(f"generated -> {out}")


if __name__ == "__main__":
    _cli()
