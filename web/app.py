"""cosmosStudio web studio — FastAPI + vanilla HTML.

Manage channels, generate mflux keyframe images, audition & configure voices
(Parler / Kokoro / F5-TTS), edit episodes, and monitor GitLab-style render pipelines.

Run:
    .venv/bin/python -m web.app          # http://localhost:3000
    PORT=3001 .venv/bin/python -m web.app
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import wave
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from providers.voice_presets import (
    DEFAULT_PARLER_BASE,
    PARLER_SPEAKERS,
    PARLER_TONES,
    SAMPLE_TEXT,
    attach_sample_urls,
    f5_voice_list,
    generate_preset_sample,
    kokoro_voice_list,
    presets_dir,
    wav_duration,
)

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).parent / "static"
AUDITION_DIR = ROOT / "content" / "tts_auditions" / "studio"
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,39}$")

app = FastAPI(title="cosmosStudio")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ---------------- helpers ----------------


def _safe_under(base: Path, *parts: str) -> Path:
    resolved_base = base.resolve()
    target = (resolved_base.joinpath(*parts)).resolve()
    if resolved_base != target and resolved_base not in target.parents:
        raise HTTPException(400, "invalid path")
    return target


def _infer_visual_mode(cfg: dict[str, Any]) -> str:
    if cfg.get("visual_mode") in ("puppetry", "ai_video", "stills"):
        return str(cfg["visual_mode"])
    if cfg.get("ltx"):
        return "ai_video"
    return "puppetry"


def _find_rendered_mp4(ep_dir: Path) -> Path | None:
    for candidate in (
        ep_dir / f"final-{ep_dir.name}.mp4",
        ep_dir / f"final-{ep_dir.name}-yt.mp4",
        ep_dir / f"remotion-{ep_dir.name}.mp4",
        ep_dir / "remotion.mp4",
    ):
        if candidate.is_file():
            return candidate
    return None


def _channel_images(channel: str) -> list[dict[str, Any]]:
    base = ROOT / "style" / channel
    if not base.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for sub in ("images", "characters"):
        root = base / sub
        if not root.is_dir():
            continue
        for p in sorted(root.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                continue
            rel = p.relative_to(base).as_posix()
            out.append(
                {
                    "name": p.name,
                    "folder": sub,
                    "rel_path": f"style/{channel}/{rel}",
                    "url": f"/style-files/{channel}/{rel}",
                    "size": p.stat().st_size,
                    "mtime": p.stat().st_mtime,
                }
            )
    out.sort(key=lambda x: x["mtime"], reverse=True)
    return out


def _channels() -> list[dict[str, Any]]:
    out = []
    for p in sorted((ROOT / "config/channels").glob("*.yaml")):
        cfg = yaml.safe_load(p.read_text()) or {}
        name = p.stem
        svg_dir = ROOT / "style" / name / "svg"
        if not svg_dir.is_dir():
            svg_dir = ROOT / "remotion/public/svg"
        svg_count = len(list(svg_dir.glob("*.svg"))) if svg_dir.exists() else 0
        imgs = _channel_images(name)
        episodes = _episodes(name)
        done = sum(1 for e in episodes if e["done"])
        voice_cfg = cfg.get("voice") or {}
        parler_cfg = voice_cfg.get("parler") or {}
        prov = yaml.safe_load((ROOT / "config/providers.yaml").read_text()) or {}
        default_adapter = (prov.get("tts") or {}).get("free", {}).get("adapter", "parler")
        out.append(
            {
                "name": name,
                "display_name": cfg.get("name", name),
                "niche": cfg.get("niche", ""),
                "visual_mode": _infer_visual_mode(cfg),
                "voice_adapter": voice_cfg.get("adapter") or default_adapter,
                "voice_speaker": parler_cfg.get("speaker") or voice_cfg.get("kokoro_voice", ""),
                "svg_count": svg_count,
                "image_count": len(imgs),
                "episode_count": len(episodes),
                "done_count": done,
            }
        )
    return out


def _episodes(channel: str) -> list[dict[str, Any]]:
    cdir = ROOT / "content" / channel
    if not cdir.exists():
        return []
    out = []
    for d in sorted(cdir.iterdir()):
        if not d.is_dir() or d.name.startswith("_"):
            continue
        has_auth = (d / "authored.yaml").exists()
        has_voice = (d / "voice.wav").exists()
        has_rec = (ROOT / f"remotion/public/recipes/{d.name}.json").exists()
        final = _find_rendered_mp4(d)
        out.append(
            {
                "id": d.name,
                "has_authored": has_auth,
                "has_recipe": has_rec,
                "has_voice": has_voice,
                "done": final is not None,
                "mp4_name": final.name if final else None,
                "final_size": final.stat().st_size if final else None,
            }
        )
    return out


def _recipe_svgs(channel: str | None = None) -> list[str]:
    if channel and (ROOT / "style" / channel / "svg").is_dir():
        return sorted(p.stem for p in (ROOT / "style" / channel / "svg").glob("*.svg"))
    svg_dir = ROOT / "remotion/public/svg"
    return sorted(p.stem for p in svg_dir.glob("*.svg")) if svg_dir.exists() else []


def _kokoro_voices() -> list[dict[str, str]]:
    return kokoro_voice_list(ROOT)


# ---------------- doctor / machine health ----------------


_DOCTOR_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}


def _sysctl(key: str) -> str:
    try:
        return subprocess.check_output(["sysctl", "-n", key], text=True, timeout=1).strip()
    except Exception:
        return ""


def _dir_size_gb(path: Path) -> float:
    total = 0
    for p in path.rglob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            continue
    return round(total / (1024**3), 2)


def _hf_models() -> list[dict[str, Any]]:
    import platform as _plat
    cache = Path.home() / ".cache/huggingface/hub"
    if not cache.is_dir():
        return []
    want = {"dgrauet/ltx-2.3-mlx-q4", "dgrauet/ltx-2.3-mlx-q8", "black-forest-labs/FLUX.2-klein-4B"}
    out: list[dict[str, Any]] = []
    for entry in cache.iterdir():
        if not entry.is_dir() or not entry.name.startswith("models--"):
            continue
        name = entry.name.removeprefix("models--").replace("--", "/", 1).replace("--", "/")
        out.append(
            {
                "name": name,
                "size_gb": _dir_size_gb(entry),
                "pinned": any(w in name for w in want),
            }
        )
    out.sort(key=lambda m: (-m["pinned"], -m["size_gb"]))
    _ = _plat  # keep import local; mypy-friendly
    return out


def _doctor_report() -> dict[str, Any]:
    import platform as _plat
    import time as _time

    if _DOCTOR_CACHE["data"] and _time.time() - _DOCTOR_CACHE["ts"] < 30:
        return _DOCTOR_CACHE["data"]  # type: ignore[return-value]

    # machine
    chip = _sysctl("machdep.cpu.brand_string") or _plat.processor() or _plat.machine()
    mem_total_b = int(_sysctl("hw.memsize") or 0)
    disk = shutil.disk_usage(str(ROOT))
    machine = {
        "chip": chip,
        "cores": os.cpu_count() or 0,
        "mem_total_gb": round(mem_total_b / (1024**3), 1) if mem_total_b else None,
        "disk_free_gb": round(disk.free / (1024**3), 1),
        "disk_total_gb": round(disk.total / (1024**3), 1),
        "python": _plat.python_version(),
        "platform": f"{_plat.system()} {_plat.release()}",
    }

    # tools
    tool_names = [
        ("ffmpeg", "ffmpeg", "Video / audio muxing"),
        ("ffprobe", "ffprobe", "Media inspection"),
        ("node", "node", "Remotion renderer"),
        ("npm", "npm", "Remotion deps"),
        ("uv", "uv", "Python envs"),
        ("mflux-generate-flux2", "mflux-generate-flux2", "FLUX.2 Klein image gen"),
        ("mflux-generate", "mflux-generate", "FLUX schnell / dev image gen"),
    ]
    tools: list[dict[str, Any]] = []
    for label, cmd, note in tool_names:
        path = shutil.which(cmd)
        tools.append({"name": label, "ok": path is not None, "path": path or "", "note": note})

    # ltx-2-mlx repo presence (checks common locations)
    ltx_candidates = [
        Path(os.environ.get("LTX_DIR", "")) if os.environ.get("LTX_DIR") else None,
        ROOT.parent / "ltx-2-mlx",
        Path.home() / "ltx-2-mlx",
        Path.home() / "Desktop/Projects/Personal/ltx-2-mlx",
    ]
    ltx_path = next((p for p in ltx_candidates if p and p.is_dir()), None)
    tools.append(
        {
            "name": "ltx-2-mlx",
            "ok": ltx_path is not None,
            "path": str(ltx_path) if ltx_path else "",
            "note": "Image-to-video pipeline",
        }
    )

    # tts backends
    prov = yaml.safe_load((ROOT / "config/providers.yaml").read_text()) or {}
    parler_py = Path((prov.get("tts") or {}).get("free", {}).get("python", "")).expanduser()
    f5_sample = (prov.get("tts") or {}).get("free", {}).get("sample", "")
    tts = [
        {
            "name": "Indic Parler-TTS",
            "ok": parler_py.is_file(),
            "path": str(parler_py),
            "note": "Emotion-conditioned Indian English (Apache-2.0)",
        },
        {
            "name": "Kokoro-82M",
            "ok": (ROOT / "data/models/kokoro-v1.0.onnx").is_file()
            and (ROOT / "data/models/voices-v1.0.bin").is_file(),
            "path": "data/models/kokoro-*",
            "note": "Fast CPU multi-voice (Apache-2.0)",
        },
        {
            "name": "F5-TTS",
            "ok": Path(ROOT / f5_sample).is_file() if f5_sample else False,
            "path": f5_sample or "—",
            "note": "Zero-shot voice clone (CC-BY-NC)",
        },
    ]

    # models cached
    models = _hf_models()

    checks = tools + tts
    passing = sum(1 for c in checks if c["ok"])
    data = {
        "machine": machine,
        "tools": tools,
        "tts": tts,
        "models": models,
        "summary": {
            "passing": passing,
            "total": len(checks),
            "status": "healthy"
            if passing == len(checks)
            else "degraded"
            if passing >= len(checks) - 2
            else "needs_setup",
        },
    }
    _DOCTOR_CACHE["ts"] = _time.time()
    _DOCTOR_CACHE["data"] = data
    return data


# ---------------- runs & pipeline stages ----------------

_runs: dict[str, dict[str, Any]] = {}
_image_jobs: dict[str, dict[str, Any]] = {}

PIPELINE_STAGES = [
    ("voice", "1. Voice & Timings", "[1/7]"),
    ("mix", "2. Audio Mix", "[1b/7]"),
    ("clips", "3. Clips & Keyframes", "[1c/7]"),
    ("remotion", "4. Remotion Render", "[4/7]"),
    ("package", "5. Mux & Outro", "[5/7]"),
    ("done", "6. Final MP4", "[7/7]"),
]


def _parse_pipeline_stages(log_text: str, overall_status: str) -> list[dict[str, str]]:
    """Derive GitLab-CI–style stage states from `bin/render-verse` log markers."""
    seen: list[int] = [i for i, (_, _, marker) in enumerate(PIPELINE_STAGES) if marker in log_text]
    highest = max(seen) if seen else -1
    kept_voice = "voice kept (--keep-voice)" in log_text
    stills_fallback = (
        "keeping keyframe image fallback" in log_text or "no ai_video scenes" in log_text
    )

    stages: list[dict[str, str]] = []
    for idx, (sid, label, _) in enumerate(PIPELINE_STAGES):
        if overall_status == "done":
            st = "passed"
        elif overall_status == "failed":
            if idx < highest:
                st = "passed"
            elif idx == highest:
                st = "failed"
            else:
                st = "skipped"
        else:  # running
            if idx < highest:
                st = "passed"
            elif idx == highest:
                st = "running"
            else:
                st = "pending"

        if sid == "voice" and kept_voice and st in ("passed", "running"):
            st = "skipped"
        if sid == "clips" and stills_fallback and st == "passed":
            st = "skipped"
        stages.append({"id": sid, "label": label, "status": st})
    return stages


class ChannelCreateReq(BaseModel):
    name: str
    display_name: str = ""
    niche: str = ""
    visual_mode: str = "ai_video"  # puppetry | ai_video | stills
    voice_adapter: str = "parler"  # parler | kokoro | f5_tts
    speaker: str = "Divya"
    tone: str = "warm"


class ChannelVoiceReq(BaseModel):
    adapter: str = "parler"
    speaker: str = "Divya"
    tone: str = "warm"
    tone_desc: str = ""
    base: str = DEFAULT_PARLER_BASE
    kokoro_voice: str = "hf_alpha"
    speed: float = 1.05
    visual_mode: str | None = None


class RunReq(BaseModel):
    episode_id: str
    channel: str | None = None
    visual_mode: str | None = None
    keep_voice: bool = False
    force_clips: bool = False


class NewReq(BaseModel):
    episode_id: str
    channel: str | None = None


class EpisodeSaveReq(BaseModel):
    authored: dict[str, Any] | None = None
    recipe: dict[str, Any] | None = None


class ImageGenReq(BaseModel):
    channel: str
    prompt: str
    model: str = "flux2-klein-4b"
    folder: str = "images"
    filename: str = "scene_01.png"
    width: int = 832
    height: int = 1216
    quantize: int = 8
    steps: int | None = None
    seed: int = 42
    force: bool = True


class VoiceSampleReq(BaseModel):
    adapter: str = "parler"
    text: str = Field(min_length=3)
    speaker: str = "Divya"
    tone: str = "warm"
    description: str = ""
    kokoro_voice: str = "hf_alpha"
    speed: float = 1.08


def _spawn_render(req: RunReq) -> str:
    log_path = ROOT / "data" / "runs" / f"{req.episode_id}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [str(ROOT / "run.sh")]
    if req.channel:
        cmd.extend(["--channel", req.channel])
    if req.keep_voice:
        cmd.append("--keep-voice")
    if req.force_clips:
        cmd.append("--force-clips")
    if req.visual_mode == "stills":
        cmd.append("--images-only")
    cmd.append(req.episode_id)
    f = log_path.open("w")
    proc = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=str(ROOT))
    _runs[req.episode_id] = {
        "pid": proc.pid,
        "proc": proc,
        "log": str(log_path),
        "status": "running",
        "channel": req.channel,
    }
    return req.episode_id


# ---------------- routes ----------------


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (STATIC_DIR / "index.html").read_text()


@app.get("/api/doctor")
def api_doctor(force: bool = False) -> JSONResponse:
    if force:
        _DOCTOR_CACHE["ts"] = 0.0
        _DOCTOR_CACHE["data"] = None
    return JSONResponse(_doctor_report())


@app.get("/api/channels")
def api_channels() -> JSONResponse:
    return JSONResponse(_channels())


@app.post("/api/channels")
def api_create_channel(req: ChannelCreateReq) -> JSONResponse:
    slug = req.name.strip().lower()
    if not SLUG_RE.match(slug):
        raise HTTPException(400, "Channel ID must be 2–40 lowercase letters, digits, '-' or '_'.")
    cfg_path = ROOT / "config/channels" / f"{slug}.yaml"
    if cfg_path.exists():
        raise HTTPException(400, f"Channel already exists: {slug}")
    if req.visual_mode not in ("puppetry", "ai_video", "stills"):
        raise HTTPException(400, "visual_mode must be puppetry, ai_video, or stills")

    tone_desc = PARLER_TONES.get(req.tone, PARLER_TONES["warm"])
    cfg: dict[str, Any] = {
        "name": req.display_name.strip() or slug.replace("-", " ").title(),
        "niche": req.niche.strip() or f"{slug} vertical short-form stories",
        "visual_mode": req.visual_mode,
        "language": "en",
        "voice": {
            "adapter": req.voice_adapter,
            "speed": 1.05,
            "kokoro_voice": "hf_alpha" if req.speaker in ("Divya", "Mary") else "hm_omega",
            "parler": {
                "speaker": req.speaker,
                "base": DEFAULT_PARLER_BASE,
                "max_words": 45,
                "default_tone": req.tone if req.tone in PARLER_TONES else "warm",
                "tones": dict(PARLER_TONES),
                "cast": {},
                "respell": {},
            },
        },
        "audio": {
            "target_lufs": -14.0,
            "true_peak_db": -1.5,
            "music_under_voice_db": -20,
            "whoosh_on_cut": True,
        },
    }
    if req.visual_mode == "ai_video":
        cfg["ltx"] = {
            "model": "dgrauet/ltx-2.3-mlx-q4",
            "mode": "distilled",
            "frames": 97,
            "frame_rate": 24,
            "compute_dtype": "float16",
        }
    elif req.visual_mode == "puppetry":
        (ROOT / "style" / slug / "svg").mkdir(parents=True, exist_ok=True)

    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True))
    (ROOT / "content" / slug).mkdir(parents=True, exist_ok=True)
    (ROOT / "style" / slug / "images").mkdir(parents=True, exist_ok=True)
    (ROOT / "style" / slug / "characters").mkdir(parents=True, exist_ok=True)
    ss = ROOT / "style" / slug / "style-sheet.md"
    if not ss.exists():
        ss.write_text(
            f"# {cfg['name']} — Style Sheet\n\n"
            f"- **Visual Mode**: `{req.visual_mode}`\n"
            f"- **Voice**: `{req.voice_adapter}` ({req.speaker}, `{req.tone}`: {tone_desc})\n"
            "- **Format**: `9:16` (`1080x1920`), captions in lower safe zone.\n"
        )
    doc_dir = ROOT / "docs" / slug
    doc_dir.mkdir(parents=True, exist_ok=True)
    if not (doc_dir / "README.md").exists():
        (doc_dir / "README.md").write_text(
            f"# {cfg['name']}\n\n{cfg['niche']}\n\nVisual mode: `{req.visual_mode}`.\n"
        )
    return JSONResponse({"created": slug, "visual_mode": req.visual_mode})


@app.get("/api/channels/{channel}/config")
def api_channel_config(channel: str) -> JSONResponse:
    p = _safe_under(ROOT / "config/channels", f"{channel}.yaml")
    if not p.is_file():
        raise HTTPException(404, f"channel not found: {channel}")
    cfg = yaml.safe_load(p.read_text()) or {}
    prov = yaml.safe_load((ROOT / "config/providers.yaml").read_text()) or {}
    default_adapter = (prov.get("tts") or {}).get("free", {}).get("adapter", "parler")
    v = cfg.get("voice") or {}
    parler = v.get("parler") or {}
    return JSONResponse(
        {
            "name": channel,
            "display_name": cfg.get("name", channel),
            "niche": cfg.get("niche", ""),
            "visual_mode": _infer_visual_mode(cfg),
            "voice": {
                "adapter": v.get("adapter") or default_adapter,
                "speed": float(v.get("speed", 1.05)),
                "kokoro_voice": v.get("kokoro_voice", "hm_omega"),
                "speaker": parler.get("speaker", "Divya"),
                "default_tone": parler.get("default_tone", "warm"),
                "tones": parler.get("tones") or PARLER_TONES,
                "base": parler.get("base", ""),
            },
        }
    )


@app.post("/api/channels/{channel}/voice")
def api_save_channel_voice(channel: str, req: ChannelVoiceReq) -> JSONResponse:
    p = _safe_under(ROOT / "config/channels", f"{channel}.yaml")
    if not p.is_file():
        raise HTTPException(404, f"channel not found: {channel}")
    cfg = yaml.safe_load(p.read_text()) or {}
    if req.visual_mode in ("puppetry", "ai_video", "stills"):
        cfg["visual_mode"] = req.visual_mode
    v = cfg.setdefault("voice", {})
    v["adapter"] = req.adapter
    v["speed"] = req.speed
    v["kokoro_voice"] = req.kokoro_voice
    parler = v.setdefault("parler", {})
    parler["speaker"] = req.speaker
    parler["default_tone"] = req.tone
    if req.base.strip():
        parler["base"] = req.base.strip()
    tones = parler.setdefault("tones", dict(PARLER_TONES))
    if req.tone_desc.strip():
        tones[req.tone] = req.tone_desc.strip()
    elif req.tone not in tones:
        tones[req.tone] = PARLER_TONES.get(req.tone, PARLER_TONES["warm"])
    p.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True))
    return JSONResponse({"saved": channel, "adapter": req.adapter, "speaker": req.speaker})


@app.get("/api/channels/{channel}/episodes")
def api_episodes(channel: str) -> JSONResponse:
    return JSONResponse(_episodes(channel))


@app.get("/api/channels/{channel}/episodes/{episode_id}")
def api_get_episode(channel: str, episode_id: str) -> JSONResponse:
    ep_dir = _safe_under(ROOT / "content", channel, episode_id)
    auth_path = ep_dir / "authored.yaml"
    rec_path = _safe_under(ROOT / "remotion/public/recipes", f"{episode_id}.json")
    authored = yaml.safe_load(auth_path.read_text()) if auth_path.is_file() else None
    recipe = json.loads(rec_path.read_text()) if rec_path.is_file() else None
    return JSONResponse(
        {"id": episode_id, "channel": channel, "authored": authored, "recipe": recipe}
    )


@app.post("/api/channels/{channel}/episodes/{episode_id}")
def api_save_episode(channel: str, episode_id: str, req: EpisodeSaveReq) -> JSONResponse:
    ep_dir = _safe_under(ROOT / "content", channel, episode_id)
    ep_dir.mkdir(parents=True, exist_ok=True)
    if req.authored is not None:
        (ep_dir / "authored.yaml").write_text(
            yaml.safe_dump(req.authored, sort_keys=False, allow_unicode=True)
        )
    if req.recipe is not None:
        rec_path = _safe_under(ROOT / "remotion/public/recipes", f"{episode_id}.json")
        rec_path.parent.mkdir(parents=True, exist_ok=True)
        rec_path.write_text(json.dumps(req.recipe, indent=2, ensure_ascii=False) + "\n")
    return JSONResponse({"saved": episode_id})


@app.get("/api/channels/{channel}/svgs")
def api_svgs(channel: str) -> JSONResponse:
    return JSONResponse(_recipe_svgs(channel))


@app.get("/api/channels/{channel}/images")
def api_images(channel: str) -> JSONResponse:
    return JSONResponse(_channel_images(channel))


@app.get("/style-files/{channel}/{subpath:path}")
def api_style_file(channel: str, subpath: str) -> FileResponse:
    p = _safe_under(ROOT / "style", channel, subpath)
    if not p.is_file():
        raise HTTPException(404, str(p))
    return FileResponse(str(p))


@app.post("/api/images/generate")
def api_generate_image(req: ImageGenReq) -> JSONResponse:
    clean_name = Path(req.filename).name
    if not clean_name.endswith(".png"):
        clean_name = f"{Path(clean_name).stem}.png"
    folder_parts = [part for part in Path(req.folder).parts if part not in ("..", ".", "")]
    if not folder_parts or folder_parts[0] not in ("images", "characters"):
        folder_parts = ["images", *folder_parts]
    out_path = _safe_under(ROOT / "style", req.channel, *folder_parts, clean_name)
    job_id = hashlib.sha1(f"{out_path}:{req.seed}:{req.prompt}".encode()).hexdigest()[:10]
    rel = out_path.relative_to(ROOT / "style" / req.channel).as_posix()
    _image_jobs[job_id] = {
        "job_id": job_id,
        "status": "running",
        "rel_path": f"style/{req.channel}/{rel}",
        "url": f"/style-files/{req.channel}/{rel}",
        "error": None,
    }

    def _run() -> None:
        try:
            from providers.mflux_image import generate_image

            generate_image(
                prompt=req.prompt,
                output_path=out_path,
                model=req.model,
                quantize=req.quantize,
                steps=req.steps,
                width=req.width,
                height=req.height,
                seed=req.seed,
                force=req.force,
            )
            _image_jobs[job_id]["status"] = "done"
        except Exception as exc:
            _image_jobs[job_id]["status"] = "failed"
            _image_jobs[job_id]["error"] = str(exc)

    threading.Thread(target=_run, daemon=True).start()
    return JSONResponse(_image_jobs[job_id])


@app.get("/api/images/jobs")
def api_image_jobs() -> JSONResponse:
    return JSONResponse(list(_image_jobs.values())[-12:][::-1])


@app.get("/api/voice/catalog")
def api_voice_catalog() -> JSONResponse:
    prov = yaml.safe_load((ROOT / "config/providers.yaml").read_text()) or {}
    parler_py = Path((prov.get("tts") or {}).get("free", {}).get("python", "")).expanduser()
    f5_sample = (prov.get("tts") or {}).get("free", {}).get("sample", "")
    return JSONResponse(
        {
            "adapters": [
                {
                    "id": "parler",
                    "label": "Indic Parler-TTS (Recommended)",
                    "available": parler_py.is_file(),
                    "note": "Emotion & Indian English prosody via text descriptions (Apache-2.0)",
                },
                {
                    "id": "kokoro",
                    "label": "Kokoro-82M (Fast CPU)",
                    "available": (ROOT / "data/models/kokoro-v1.0.onnx").is_file(),
                    "note": "Crisp fast multi-voice synthesis with IPA lexicon (Apache-2.0)",
                },
                {
                    "id": "f5_tts",
                    "label": "F5-TTS (Voice Clone)",
                    "available": Path(ROOT / f5_sample).is_file() if f5_sample else False,
                    "note": "Zero-shot clone of a 10–15s reference WAV (CC-BY-NC non-commercial)",
                },
            ],
            "sample_text": SAMPLE_TEXT,
            "parler_speakers": attach_sample_urls(ROOT, "parler", PARLER_SPEAKERS),
            "parler_tones": PARLER_TONES,
            "kokoro_voices": attach_sample_urls(ROOT, "kokoro", _kokoro_voices()),
            "f5_voices": attach_sample_urls(ROOT, "f5_tts", f5_voice_list(ROOT)),
            "f5_sample": f5_sample,
        }
    )


@app.post("/api/voice/presets/{adapter}/{voice_id}")
def api_get_or_gen_preset(adapter: str, voice_id: str) -> JSONResponse:
    try:
        out = generate_preset_sample(ROOT, adapter, voice_id)
        return JSONResponse(
            {
                "url": f"/preset-samples/{adapter}/{out.name}",
                "duration": wav_duration(out),
            }
        )
    except FileNotFoundError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@app.post("/api/voice/presets/generate")
def api_generate_all_presets(adapter: str = "all") -> JSONResponse:
    if adapter not in ("all", "parler", "kokoro", "f5_tts"):
        raise HTTPException(400, "invalid adapter")
    cmd = [
        str(ROOT / ".venv/bin/python"),
        str(ROOT / "bin/gen-voice-samples.py"),
        "--adapter",
        adapter,
    ]
    proc = subprocess.Popen(cmd, cwd=str(ROOT))
    return JSONResponse({"started": True, "pid": proc.pid, "adapter": adapter})


@app.get("/preset-samples/{adapter}/{filename}")
def api_preset_sample_file(adapter: str, filename: str) -> FileResponse:
    p = _safe_under(presets_dir(ROOT), adapter, filename)
    if not p.is_file():
        raise HTTPException(404, str(p))
    return FileResponse(str(p), media_type="audio/wav")


@app.post("/api/voice/sample")
def api_voice_sample(req: VoiceSampleReq) -> JSONResponse:
    AUDITION_DIR.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(
        json.dumps(req.model_dump(), sort_keys=True).encode("utf-8")
    ).hexdigest()[:12]
    wav_path = AUDITION_DIR / f"{req.adapter}_{key}.wav"

    if not wav_path.is_file():
        if req.adapter == "kokoro":
            model_onnx = ROOT / "data/models/kokoro-v1.0.onnx"
            voices_bin = ROOT / "data/models/voices-v1.0.bin"
            if not (model_onnx.is_file() and voices_bin.is_file()):
                raise HTTPException(400, "Kokoro model files missing under data/models/")
            import soundfile as sf
            from kokoro_onnx import Kokoro

            k = Kokoro(str(model_onnx), str(voices_bin))
            audio, sr = k.create(req.text, voice=req.kokoro_voice, speed=req.speed, lang="en-gb")
            sf.write(wav_path, audio, sr)
        elif req.adapter == "parler":
            prov = yaml.safe_load((ROOT / "config/providers.yaml").read_text()) or {}
            parler_py = Path((prov.get("tts") or {}).get("free", {}).get("python", "")).expanduser()
            if not parler_py.is_file():
                raise HTTPException(400, f"Parler venv python not found: {parler_py}")
            from providers.audio_fx import write_wav
            from providers.indic_parler import ParlerTTS

            tone_desc = req.description.strip() or PARLER_TONES.get(req.tone, PARLER_TONES["warm"])
            desc = f"{req.speaker} speaks {tone_desc}. {DEFAULT_PARLER_BASE}"
            tts = ParlerTTS(parler_py, cache=AUDITION_DIR / "parler_cache")
            clips = tts.render([(req.text, desc)], [0])
            write_wav(clips[0], wav_path)
        elif req.adapter == "f5_tts":
            prov = yaml.safe_load((ROOT / "config/providers.yaml").read_text()) or {}
            sample = ROOT / (prov.get("tts") or {}).get("free", {}).get("sample", "")
            if not sample.is_file():
                raise HTTPException(400, f"F5 reference sample missing: {sample}")
            from providers.f5_tts import F5TTS

            F5TTS(sample=sample, ref_text="", speed=req.speed).synthesize(req.text, wav_path)
        else:
            raise HTTPException(400, f"Unsupported adapter: {req.adapter}")

    with wave.open(str(wav_path)) as w:
        dur = round(w.getnframes() / w.getframerate(), 2)
    return JSONResponse({"url": f"/auditions/{wav_path.name}", "duration": dur})


@app.get("/auditions/{filename}")
def api_audition_file(filename: str) -> FileResponse:
    p = _safe_under(AUDITION_DIR, filename)
    if not p.is_file():
        raise HTTPException(404, str(p))
    return FileResponse(str(p), media_type="audio/wav")


@app.post("/api/new")
def api_new(req: NewReq) -> JSONResponse:
    cmd = [str(ROOT / "run.sh"), "new"]
    if req.channel:
        cmd.extend(["--channel", req.channel])
    cmd.append(req.episode_id)
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT))
    if r.returncode != 0:
        raise HTTPException(400, r.stdout + r.stderr)
    return JSONResponse({"created": req.episode_id, "output": r.stdout})


@app.post("/api/render")
def api_render(req: RunReq) -> JSONResponse:
    try:
        _spawn_render(req)
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    r = _runs[req.episode_id]
    return JSONResponse({"episode_id": req.episode_id, "pid": r["pid"], "status": r["status"]})


@app.get("/api/runs")
def api_runs() -> JSONResponse:
    out = []
    for eid, r in list(_runs.items()):
        proc = r.get("proc")
        if proc is not None:
            rc = proc.poll()
            if rc is None:
                r["status"] = "running"
            elif rc == 0:
                r["status"] = "done"
            else:
                r["status"] = "failed"
        else:
            try:
                os.kill(r["pid"], 0)
                r["status"] = "running"
            except ProcessLookupError:
                r["status"] = "done"
        tail = ""
        full_log = ""
        p = Path(r["log"])
        if p.exists():
            full_log = p.read_text(errors="replace")
            tail = full_log[-4096:]
        out.append(
            {
                "episode_id": eid,
                "pid": r["pid"],
                "log": r["log"],
                "status": r["status"],
                "channel": r.get("channel"),
                "stages": _parse_pipeline_stages(full_log, r["status"]),
                "log_tail": tail,
            }
        )
    return JSONResponse(out)


@app.get("/files/{channel}/{episode_id}/{name}")
def api_file(channel: str, episode_id: str, name: str) -> FileResponse:
    p = _safe_under(ROOT / "content", channel, episode_id, name)
    if not p.exists():
        raise HTTPException(404, str(p))
    return FileResponse(str(p))


def main() -> None:
    import uvicorn

    print(f"\n   cosmosStudio dashboard → http://localhost:{os.environ.get('PORT', '3000')}\n")
    uvicorn.run(
        "web.app:app",
        host="127.0.0.1",
        port=int(os.environ.get("PORT", "3000")),
        reload=False,
    )


if __name__ == "__main__":
    main()
