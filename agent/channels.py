"""Channel discovery, config loading, and composition-ID helpers.

Keeps CLI scripts (`run.sh`, `bin/render-verse`, `bin/regen-voice.py`,
`bin/mix-audio.py`) channel-agnostic instead of hardcoding `gita`.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

DEFAULT_AUDIO_CFG: dict[str, Any] = {
    "target_lufs": -14.0,
    "true_peak_db": -1.5,
    "music_under_voice_db": -20.0,
    "sfx_master_db": -8.0,
    "sfx_db": {
        "tick": -12,
        "bell": -9,
        "bell_soft": -8,
        "conch": -6,
        "boom": -4,
        "whoosh": -16,
        "heartbeat": -8,
        "wind": -14,
    },
    "whoosh_on_cut": True,
    "music_moves": {"drop": -18, "low": -6, "swell": 4},
}


def list_channels(repo: Path) -> list[str]:
    """Return configured channel names from `config/channels/*.yaml`."""
    cfg_dir = repo / "config" / "channels"
    if not cfg_dir.is_dir():
        return []
    return sorted(p.stem for p in cfg_dir.glob("*.yaml"))


def resolve_channel(repo: Path, episode_id: str, channel: str | None = None) -> str:
    """Resolve the channel for an episode from explicit arg, recipe, or content dirs."""
    if channel:
        return channel

    recipe_path = repo / "remotion" / "public" / "recipes" / f"{episode_id}.json"
    if recipe_path.is_file():
        try:
            data = json.loads(recipe_path.read_text())
            if isinstance(data, dict) and data.get("channel"):
                return str(data["channel"])
        except Exception:
            pass

    content_root = repo / "content"
    if content_root.is_dir():
        matches: list[str] = []
        for ch_dir in sorted(content_root.iterdir()):
            if not ch_dir.is_dir() or ch_dir.name.startswith("_"):
                continue
            ep_dir = ch_dir / episode_id
            if (ep_dir / "authored.yaml").is_file():
                try:
                    auth = yaml.safe_load((ep_dir / "authored.yaml").read_text()) or {}
                    if isinstance(auth, dict) and auth.get("channel"):
                        return str(auth["channel"])
                except Exception:
                    pass
                matches.append(ch_dir.name)
        if len(matches) == 1:
            return matches[0]
        if matches:
            return matches[0]

    return "gita"


def channel_config(repo: Path, channel: str) -> dict[str, Any]:
    """Load `config/channels/<channel>.yaml` merged with safe audio defaults."""
    cfg_path = repo / "config" / "channels" / f"{channel}.yaml"
    if not cfg_path.is_file():
        raise FileNotFoundError(f"channel config not found: {cfg_path}")
    cfg = yaml.safe_load(cfg_path.read_text()) or {}

    audio = {**DEFAULT_AUDIO_CFG, **(cfg.get("audio") or {})}
    audio["sfx_db"] = {
        **DEFAULT_AUDIO_CFG["sfx_db"],
        **((cfg.get("audio") or {}).get("sfx_db") or {}),
    }
    audio["music_moves"] = {
        **DEFAULT_AUDIO_CFG["music_moves"],
        **((cfg.get("audio") or {}).get("music_moves") or {}),
    }
    cfg["audio"] = audio
    return cfg


def composition_id(episode_id: str) -> str:
    """Map episode slug to a valid Remotion `<Composition id>` identifier.

    Preserves the historical `bg-01-03` -> `Bg0103` mapping and converts any
    other slug (`hanuman-sindoor`) to PascalCase (`HanumanSindoor`).
    """
    if episode_id.startswith("bg-"):
        return "Bg" + re.sub(r"[^a-zA-Z0-9]", "", episode_id[3:])
    parts = [p for p in re.split(r"[^a-zA-Z0-9]+", episode_id) if p]
    return "".join(p[:1].upper() + p[1:] for p in parts) or "Episode"


def _cli() -> None:
    if len(sys.argv) < 3:
        sys.exit("usage: python -m agent.channels <resolve|comp-id|lufs> <arg> [channel]")
    cmd, arg = sys.argv[1], sys.argv[2]
    repo = Path(__file__).resolve().parent.parent
    if cmd == "resolve":
        ch = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] else None
        print(resolve_channel(repo, arg, ch))
    elif cmd == "comp-id":
        print(composition_id(arg))
    elif cmd == "lufs":
        cfg = channel_config(repo, arg)
        print(cfg["audio"]["target_lufs"])
    else:
        sys.exit(f"unknown subcommand: {cmd}")


if __name__ == "__main__":
    _cli()
