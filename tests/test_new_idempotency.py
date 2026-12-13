"""run.sh new idempotency — invoke in a tmpdir, assert refusal on re-run."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
RUN_SH = REPO / "run.sh"


@pytest.fixture
def tmp_repo(tmp_path: Path) -> Path:
    """Minimal repo copy: only the dirs run.sh `new` touches."""
    for d in ("content/gita", "remotion/public/recipes"):
        (tmp_path / d).mkdir(parents=True)
    # symlink run.sh (read-only; it uses REPO=$(dirname $0))
    shutil.copy(str(RUN_SH), str(tmp_path / "run.sh"))
    (tmp_path / "run.sh").chmod(0o755)
    return tmp_path


def _new(tmp_repo: Path, episode_id: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(tmp_repo / "run.sh"), "new", episode_id],
        capture_output=True,
        text=True,
        cwd=str(tmp_repo),
    )


def test_new_creates_files(tmp_repo: Path) -> None:
    r = _new(tmp_repo, "bg-99-01")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_repo / "content/gita/bg-99-01/authored.yaml").exists()
    assert (tmp_repo / "remotion/public/recipes/bg-99-01.json").exists()


def test_new_refuses_overwrite(tmp_repo: Path) -> None:
    _new(tmp_repo, "bg-99-01")  # first scaffold
    r = _new(tmp_repo, "bg-99-01")  # second — must refuse
    assert r.returncode != 0
    assert "refusing to overwrite" in r.stdout + r.stderr


def test_new_requires_id(tmp_repo: Path) -> None:
    r = subprocess.run(
        [str(tmp_repo / "run.sh"), "new"],
        capture_output=True,
        text=True,
        cwd=str(tmp_repo),
    )
    assert r.returncode != 0


def test_new_custom_channel_scaffolds_narration_and_ai_video(tmp_repo: Path) -> None:
    (tmp_repo / "content/mythology").mkdir(parents=True)
    r = subprocess.run(
        [str(tmp_repo / "run.sh"), "new", "--channel", "mythology", "ram-setu"],
        capture_output=True,
        text=True,
        cwd=str(tmp_repo),
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_repo / "content/mythology/ram-setu/authored.yaml").exists()
    assert (tmp_repo / "remotion/public/recipes/ram-setu.json").exists()
