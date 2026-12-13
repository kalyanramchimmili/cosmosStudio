"""Validate every recipe JSON and authored.yaml on disk against Pydantic models.

Failures point at the offending file + field — catches authoring errors before
a 10-minute render."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from agent.models import AuthoredYaml, Recipe

REPO = Path(__file__).resolve().parent.parent
RECIPES_DIR = REPO / "remotion/public/recipes"
CONTENT_ROOT = REPO / "content"
CHANNELS_DIR = REPO / "config/channels"
SVG_DIR = REPO / "remotion/public/svg"


def _recipe_files() -> list[Path]:
    return sorted(RECIPES_DIR.glob("*.json"))


def _channel_files() -> list[Path]:
    return sorted(CHANNELS_DIR.glob("*.yaml"))


def _authored_files() -> list[Path]:
    files: list[Path] = []
    for ch in sorted(CONTENT_ROOT.iterdir()):
        if not ch.is_dir() or ch.name.startswith("_"):
            continue
        for d in sorted(ch.iterdir()):
            if not d.is_dir() or d.name.startswith("_"):
                continue
            p = d / "authored.yaml"
            if p.exists():
                files.append(p)
    return files


@pytest.mark.parametrize("path", _recipe_files(), ids=lambda p: p.name)
def test_recipe_valid(path: Path) -> None:
    data = json.loads(path.read_text())
    try:
        Recipe.model_validate(data)
    except ValidationError as exc:
        pytest.fail(f"{path.name}: {exc}")


@pytest.mark.parametrize(
    "path", _authored_files(), ids=lambda p: f"{p.parent.parent.name}/{p.parent.name}"
)
def test_authored_valid(path: Path) -> None:
    data = yaml.safe_load(path.read_text())
    try:
        AuthoredYaml.model_validate(data)
    except ValidationError as exc:
        pytest.fail(f"{path}: {exc}")


@pytest.mark.parametrize("path", _channel_files(), ids=lambda p: p.name)
def test_channel_config_valid(path: Path) -> None:
    cfg = yaml.safe_load(path.read_text()) or {}
    assert cfg.get("name"), f"{path.name}: missing channel name"
    v_mode = cfg.get("visual_mode")
    if v_mode is not None:
        assert v_mode in ("puppetry", "ai_video", "stills"), f"{path.name}: bad visual_mode"
    voice = cfg.get("voice") or {}
    assert voice.get("adapter") in ("parler", "kokoro", "f5_tts"), (
        f"{path.name}: invalid voice.adapter"
    )
    ltx = cfg.get("ltx") or {}
    if ltx:
        frames = int(ltx.get("frames", 97))
        assert 25 <= frames <= 145
        assert (frames - 1) % 8 == 0, f"{path.name}: ltx.frames must obey 8k+1"


@pytest.mark.parametrize("path", _recipe_files(), ids=lambda p: p.name)
def test_recipe_assets_and_ltx_constraints(path: Path) -> None:
    data = json.loads(path.read_text())
    svgs = {p.stem for p in SVG_DIR.glob("*.svg")}
    for idx, sc in enumerate(data.get("scenes", [])):
        props = sc.get("props") or {}
        svg_refs = [
            props.get("char"),
            props.get("left_char"),
            props.get("right_char"),
            props.get("glyph_svg"),
            props.get("left_army"),
            props.get("right_army"),
            props.get("background"),
            (props.get("left") or {}).get("char") if isinstance(props.get("left"), dict) else None,
            (props.get("right") or {}).get("char")
            if isinstance(props.get("right"), dict)
            else None,
        ]
        for ref in svg_refs:
            if ref:
                assert ref in svgs, f"{path.name} scene {idx}: missing SVG {ref!r}"
        lp = sc.get("ltx_params") or {}
        if lp.get("width"):
            assert int(lp["width"]) % 32 == 0, f"{path.name} scene {idx}: width not /32"
        if lp.get("height"):
            assert int(lp["height"]) % 32 == 0, f"{path.name} scene {idx}: height not /32"
        if lp.get("frames"):
            frames = int(lp["frames"])
            assert 25 <= frames <= 145
            assert (frames - 1) % 8 == 0, f"{path.name} scene {idx}: frames must be 8k+1"
