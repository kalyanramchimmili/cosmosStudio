"""FastAPI route tests — shape checks only, no subprocess rendering."""
from __future__ import annotations

from pathlib import Path

import pytest

# httpx is required by FastAPI TestClient — in [dev] extra
try:
    from fastapi.testclient import TestClient
    from web.app import app
    WEB_AVAILABLE = True
except ImportError:
    WEB_AVAILABLE = False

pytestmark = pytest.mark.skipif(not WEB_AVAILABLE, reason="fastapi/httpx not installed")


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_channels_returns_list(client) -> None:
    r = client.get("/api/channels")
    assert r.status_code == 200
    body = r.json()
    assert isinstance(body, list)
    assert len(body) >= 1
    ch = body[0]
    for key in ("name", "niche", "episode_count", "done_count", "svg_count"):
        assert key in ch, f"missing key {key!r} in channel response"


def test_episodes_returns_list(client, tmp_path: Path, monkeypatch) -> None:
    import web.app as webapp

    (tmp_path / "content/gita/ep-01").mkdir(parents=True)
    (tmp_path / "content/gita/ep-01/authored.yaml").write_text("topic: t\n")
    (tmp_path / "remotion/public/recipes").mkdir(parents=True)
    monkeypatch.setattr(webapp, "ROOT", tmp_path)

    r = client.get("/api/channels/gita/episodes")
    assert r.status_code == 200
    episodes = r.json()
    assert isinstance(episodes, list)
    assert len(episodes) == 1
    ep = episodes[0]
    for key in ("id", "has_authored", "has_recipe", "has_voice", "done"):
        assert key in ep, f"missing key {key!r} in episode response"


def test_svgs_returns_list(client) -> None:
    r = client.get("/api/channels/gita/svgs")
    assert r.status_code == 200
    svgs = r.json()
    assert isinstance(svgs, list)


def test_new_refuses_existing_episode(client, tmp_path: Path, monkeypatch) -> None:
    import web.app as webapp

    (tmp_path / "content/gita/ep-exists").mkdir(parents=True)
    (tmp_path / "content/gita/ep-exists/authored.yaml").write_text("topic: t\n")
    (tmp_path / "remotion/public/recipes").mkdir(parents=True)
    (tmp_path / "run.sh").write_text(
        "#!/usr/bin/env bash\necho 'refusing to overwrite' >&2\nexit 1\n"
    )
    (tmp_path / "run.sh").chmod(0o755)
    monkeypatch.setattr(webapp, "ROOT", tmp_path)

    r = client.post("/api/new", json={"episode_id": "ep-exists"})
    assert r.status_code == 400, f"expected 400, got {r.status_code}: {r.text}"
    assert "refusing to overwrite" in r.text.lower() or "already exists" in r.text.lower()


def test_new_rejects_empty_id(client) -> None:
    # run.sh prints "usage" and exits 2 for empty id — FastAPI should surface 400
    r = client.post("/api/new", json={"episode_id": ""})
    # either validation error (422) or the shell's non-zero exit (400) — not 200
    assert r.status_code in (400, 422), f"unexpected status {r.status_code}"


def test_channel_config_and_images(client) -> None:
    r = client.get("/api/channels/mythology/config")
    assert r.status_code == 200
    cfg = r.json()
    assert cfg["visual_mode"] == "ai_video"
    assert "voice" in cfg

    r2 = client.get("/api/channels/mythology/images")
    assert r2.status_code == 200
    assert isinstance(r2.json(), list)


def test_voice_catalog_shape(client) -> None:
    r = client.get("/api/voice/catalog")
    assert r.status_code == 200
    body = r.json()
    assert [a["id"] for a in body["adapters"]] == ["parler", "kokoro", "f5_tts"]
    assert len(body["parler_speakers"]) >= 1
    assert len(body["kokoro_voices"]) >= 1
    assert "sample_url" in body["parler_speakers"][0]
    assert "sample_url" in body["kokoro_voices"][0]
    assert len(body["f5_voices"]) >= 1


def test_pipeline_stage_parser() -> None:
    from web.app import _parse_pipeline_stages

    log = "[1/7] voice regen\n[1b/7] scene cues\n[1c/7] ai_video\n[4/7] render Remotion\n"
    stages = _parse_pipeline_stages(log, "running")
    by_id = {s["id"]: s["status"] for s in stages}
    assert by_id["voice"] == "passed"
    assert by_id["mix"] == "passed"
    assert by_id["clips"] == "passed"
    assert by_id["remotion"] == "running"
    assert by_id["package"] == "pending"
    assert by_id["done"] == "pending"

    failed = _parse_pipeline_stages("[1/7] voice regen\n[1b/7] scene cues\n", "failed")
    f_by_id = {s["id"]: s["status"] for s in failed}
    assert f_by_id["voice"] == "passed"
    assert f_by_id["mix"] == "failed"
    assert f_by_id["clips"] == "skipped"


def test_create_channel_in_isolated_root(client, tmp_path, monkeypatch) -> None:
    import web.app as webapp

    (tmp_path / "config/channels").mkdir(parents=True)
    (tmp_path / "config/providers.yaml").write_text("tts:\n  free:\n    adapter: parler\n")
    monkeypatch.setattr(webapp, "ROOT", tmp_path)

    r = client.post(
        "/api/channels",
        json={
            "name": "suspense-stories",
            "display_name": "Suspense Stories",
            "visual_mode": "stills",
            "voice_adapter": "parler",
            "speaker": "Divya",
            "tone": "warm",
        },
    )
    assert r.status_code == 200, r.text
    assert (tmp_path / "config/channels/suspense-stories.yaml").is_file()
    assert (tmp_path / "style/suspense-stories/style-sheet.md").is_file()


def test_doctor_endpoint_shape(client) -> None:
    r = client.get("/api/doctor")
    assert r.status_code == 200
    body = r.json()
    for key in ("machine", "tools", "tts", "models", "summary"):
        assert key in body
    assert body["summary"]["status"] in ("healthy", "degraded", "needs_setup")


def test_channel_create_validation(client) -> None:
    bad_slug = client.post("/api/channels", json={"name": "Bad Slug!"})
    assert bad_slug.status_code == 400

    dup = client.post("/api/channels", json={"name": "gita"})
    assert dup.status_code == 400

    bad_mode = client.post(
        "/api/channels", json={"name": "valid-slug-test", "visual_mode": "3d_vr"}
    )
    assert bad_mode.status_code == 400


def test_path_traversal_rejected(client) -> None:
    r = client.get("/files/gita/bg-01-01/..%2F..%2Fpyproject.toml")
    assert r.status_code in (400, 404)
