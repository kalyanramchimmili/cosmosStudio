"""Local MLX video generation via `ltx-2-mlx` (LTX-2.3 / LTX-2.5).

Memory guardrails for quantized local execution on unified-memory devices:
- Width and height must be divisible by 32 (default 480x832 keeps ~400k px, avoiding swap).
- Frame count must follow `8 * k + 1` (e.g. 49=2s, 73=3s, 97=4s, 121=5s, 145=6s @ 24 fps).
- Sets `LTX2_COMPUTE_DTYPE=float16` and `--distilled` for fast Metal execution.
- Caches clips by SHA-256 of prompt + params + keyframe contents to skip unchanged scenes.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from agent.util import ffmpeg


def snap_to_ltx_frame_grid(
    duration_sec: float,
    fps: int = 24,
    min_frames: int = 25,
    max_frames: int = 145,
) -> int:
    """Snap a target duration in seconds to LTX's required `8 * k + 1` frame grid."""
    raw = max(min_frames, round(duration_sec * fps))
    k = round((raw - 1) / 8)
    snapped = 8 * k + 1
    return max(min_frames, min(max_frames, snapped))


def snap_dim_32(px: int) -> int:
    """Round a pixel dimension to the nearest positive multiple of 32."""
    return max(32, round(px / 32) * 32)


def find_ltx_runner(ltx_dir: Path | None = None) -> tuple[list[str], Path | None]:
    """Return `(command_prefix, cwd)` for invoking `ltx-2-mlx`, or `([], None)` if absent."""
    env_dir = os.environ.get("LTX_DIR")
    candidates = [
        ltx_dir,
        Path(env_dir).expanduser() if env_dir else None,
        Path(__file__).resolve().parent.parent.parent / "ltx-2-mlx",
        Path.home() / "ltx-2-mlx",
        Path.home() / "Desktop" / "Projects" / "Personal" / "ltx-2-mlx",
    ]
    for cand in candidates:
        if cand and cand.is_dir():
            uv = shutil.which("uv") or "uv"
            return ([uv, "run", "ltx-2-mlx"], cand)

    exe = shutil.which("ltx-2-mlx")
    if exe:
        return ([exe], None)
    return ([], None)


def _file_digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_clip_cache_key(
    *,
    prompt: str,
    model_id: str,
    frames: int,
    width: int,
    height: int,
    fps: int,
    seed: int,
    image_path: Path | None = None,
) -> str:
    """Compute a deterministic SHA-256 key for an LTX clip and optional keyframe image."""
    payload: dict[str, Any] = {
        "prompt": prompt,
        "model_id": model_id,
        "frames": frames,
        "width": width,
        "height": height,
        "fps": fps,
        "seed": seed,
        "image_sha256": _file_digest(image_path) if image_path and image_path.is_file() else None,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _read_meta(meta_path: Path) -> dict[str, Any]:
    if not meta_path.is_file():
        return {}
    try:
        return json.loads(meta_path.read_text())
    except Exception:
        return {}


def generate_scene_clip(
    *,
    prompt: str,
    output_path: Path,
    duration_sec: float,
    seed: int = 42,
    image_path: Path | None = None,
    model_id: str = "dgrauet/ltx-2.3-mlx-q4",
    width: int = 480,
    height: int = 832,
    fps: int = 24,
    low_ram: bool = False,
    ltx_dir: Path | None = None,
    normalize: bool = True,
    force: bool = False,
) -> Path:
    """Generate one vertical AI video clip via `ltx-2-mlx` with deterministic caching."""
    frames = snap_to_ltx_frame_grid(duration_sec, fps=fps)
    w32 = snap_dim_32(width)
    h32 = snap_dim_32(height)
    resolved_img = image_path.resolve() if image_path else None
    if resolved_img and not resolved_img.is_file():
        raise FileNotFoundError(f"reference image not found: {resolved_img}")

    cache_key = compute_clip_cache_key(
        prompt=prompt,
        model_id=model_id,
        frames=frames,
        width=w32,
        height=h32,
        fps=fps,
        seed=seed,
        image_path=resolved_img,
    )
    meta_path = output_path.with_suffix(output_path.suffix + ".meta.json")
    if not force and output_path.is_file() and _read_meta(meta_path).get("sha256") == cache_key:
        return output_path

    runner, cwd = find_ltx_runner(ltx_dir)
    if not runner:
        raise RuntimeError(
            "ltx-2-mlx not found (set LTX_DIR, clone to ~/ltx-2-mlx or ../ltx-2-mlx, or install on PATH)."
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    raw_out = output_path.with_suffix(".raw.mp4") if normalize else output_path

    cmd = [*runner, "generate"]
    if resolved_img:
        cmd.extend(["--image", str(resolved_img), "0", "1.0", "guide"])
    cmd.extend(
        [
            "--prompt",
            prompt,
            "--distilled",
            "-H",
            str(h32),
            "-W",
            str(w32),
            "-f",
            str(frames),
            "--frame-rate",
            str(fps),
            "--seed",
            str(seed),
            "--model",
            model_id,
            "-o",
            str(raw_out.resolve()),
        ]
    )
    if low_ram:
        cmd.append("--low-ram")

    env = {
        **os.environ,
        "LTX2_COMPUTE_DTYPE": os.environ.get("LTX2_COMPUTE_DTYPE", "float16"),
        "HF_HUB_ENABLE_HF_TRANSFER": os.environ.get("HF_HUB_ENABLE_HF_TRANSFER", "1"),
    }
    ca_bundle = Path("/tmp/ca-with-zscaler.pem")
    if ca_bundle.is_file():
        env.setdefault("SSL_CERT_FILE", str(ca_bundle))
        env.setdefault("REQUESTS_CA_BUNDLE", str(ca_bundle))

    t0 = time.monotonic()
    subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env, check=True)
    elapsed = round(time.monotonic() - t0, 1)

    if normalize:
        ffmpeg(
            "-i",
            str(raw_out),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(fps),
            "-movflags",
            "+faststart",
            "-c:a",
            "aac",
            str(output_path),
        )
        raw_out.unlink(missing_ok=True)

    meta_path.write_text(
        json.dumps(
            {
                "sha256": cache_key,
                "model_id": model_id,
                "frames": frames,
                "width": w32,
                "height": h32,
                "fps": fps,
                "seed": seed,
                "elapsed_sec": elapsed,
            },
            indent=2,
        )
        + "\n"
    )
    return output_path
