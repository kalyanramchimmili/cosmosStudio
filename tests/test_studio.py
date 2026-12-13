"""Unit tests for multi-channel helpers, LTX grid math, and cache keys."""
from __future__ import annotations

from pathlib import Path

from agent.channels import channel_config, composition_id, resolve_channel
from providers.ltx_video import compute_clip_cache_key, snap_dim_32, snap_to_ltx_frame_grid
from providers.mflux_image import compute_image_cache_key, default_steps_for_model

REPO = Path(__file__).resolve().parent.parent


def test_composition_id_preserves_gita_and_converts_slugs() -> None:
    assert composition_id("bg-01-03") == "Bg0103"
    assert composition_id("bg-01-04-06") == "Bg010406"
    assert composition_id("hanuman-sindoor") == "HanumanSindoor"


def test_resolve_channel_from_repo(tmp_path: Path) -> None:
    (tmp_path / "content/gita/ep-01").mkdir(parents=True)
    (tmp_path / "content/gita/ep-01/authored.yaml").write_text("topic: test\n")
    (tmp_path / "remotion/public/recipes").mkdir(parents=True)
    (tmp_path / "remotion/public/recipes/story-01.json").write_text(
        '{"episode_id": "story-01", "channel": "mythology", "scenes": []}\n'
    )
    assert resolve_channel(tmp_path, "ep-01") == "gita"
    assert resolve_channel(tmp_path, "story-01") == "mythology"
    assert resolve_channel(tmp_path, "custom-ep", "mythology") == "mythology"
    assert resolve_channel(tmp_path, "unknown-ep") == "gita"


def test_channel_config_merges_audio_defaults() -> None:
    cfg = channel_config(REPO, "mythology")
    assert cfg["audio"]["target_lufs"] == -14.0
    assert "sfx_db" in cfg["audio"]


def test_ltx_frame_grid_8k_plus_1() -> None:
    for sec in (1.0, 2.0, 3.5, 4.0, 4.8, 5.0, 8.0):
        f = snap_to_ltx_frame_grid(sec, fps=24)
        assert 25 <= f <= 145
        assert (f - 1) % 8 == 0


def test_snap_dim_32() -> None:
    assert snap_dim_32(480) == 480
    assert snap_dim_32(832) == 832
    assert snap_dim_32(490) == 480


def test_cache_keys_are_deterministic_and_sensitive(tmp_path: Path) -> None:
    img = tmp_path / "ref.png"
    img.write_bytes(b"png-v1")
    k1 = compute_clip_cache_key(
        prompt="a", model_id="m", frames=97, width=480, height=832, fps=24, seed=1, image_path=img
    )
    k2 = compute_clip_cache_key(
        prompt="a", model_id="m", frames=97, width=480, height=832, fps=24, seed=1, image_path=img
    )
    assert k1 == k2

    img.write_bytes(b"png-v2")
    k3 = compute_clip_cache_key(
        prompt="a", model_id="m", frames=97, width=480, height=832, fps=24, seed=1, image_path=img
    )
    assert k3 != k1

    ik1 = compute_image_cache_key(
        prompt="p",
        model="schnell",
        quantize=8,
        steps=4,
        width=832,
        height=1216,
        seed=42,
        backend="mflux",
    )
    ik2 = compute_image_cache_key(
        prompt="p",
        model="schnell",
        quantize=8,
        steps=4,
        width=832,
        height=1216,
        seed=43,
        backend="mflux",
    )
    assert ik1 != ik2


def test_mflux_default_steps() -> None:
    assert default_steps_for_model("flux2-klein-4b") == 4
    assert default_steps_for_model("schnell") == 4
    assert default_steps_for_model("dev") == 20


def test_make_description_for_verse_and_story_channels(tmp_path: Path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "make_description", REPO / "bin/make-description.py"
    )
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    # 1. Verse channel (Gita) preserves Devanagari + IAST + translation
    (tmp_path / "config/channels").mkdir(parents=True)
    (tmp_path / "config/channels/gita.yaml").write_text(
        "name: Gita\npublish:\n  youtube_handle: '@testyt'\n  instagram_handle: '@testig'\n"
    )
    gita_dir = tmp_path / "content/gita/bg-01-03"
    gita_dir.mkdir(parents=True)
    (gita_dir / "authored.yaml").write_text(
        "recitation:\n"
        "  padas:\n"
        "    - deva: 'पश्यैताम्'\n"
        "      words: [{iast: 'paśyaitām'}]\n"
        "script:\n"
        "  setup: 'Duryodhana speaks.'\n"
        "  beats: []\n"
        "  payoff: 'A sharp warning.'\n"
    )
    yt, ig = mod.build_descriptions(tmp_path, "bg-01-03", translation="Behold this army.")
    assert "Chapter 1, Verse 3" in yt.read_text()
    assert "@testyt" in yt.read_text()
    assert "@testig" in ig.read_text()
    assert "Behold this army." in yt.read_text()

    # 2. Story channel (narration-only) produces clean title + recap + channel hashtags
    (tmp_path / "config/channels/mythology.yaml").write_text(
        "name: Mythology Shorts\npublish:\n  hashtags_yt: ['#HinduMythology', '#Shorts']\n"
    )
    myth_dir = tmp_path / "content/mythology/hanuman-sindoor"
    myth_dir.mkdir(parents=True)
    (myth_dir / "authored.yaml").write_text(
        "channel: mythology\n"
        "title: 'Why Did Lord Hanuman Apply Sindoor?'\n"
        "narration: 'One morning, {pause 0.3} Hanuman saw Sita applying sindoor.'\n"
    )
    myt, mig = mod.build_descriptions(tmp_path, "hanuman-sindoor")
    txt = myt.read_text()
    assert "Why Did Lord Hanuman Apply Sindoor? | Mythology Shorts" in txt
    assert "One morning, Hanuman saw Sita applying sindoor." in txt
    assert "{pause" not in txt
    assert "#HinduMythology" in txt
    assert mig.exists()
