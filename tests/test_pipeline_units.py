"""Unit tests for cue resolution, Whisper alignment, voice presets, and schema invariants."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from pydantic import ValidationError

from agent.models import AiVideoScene, AuthoredYaml, WordTiming
from providers.voice_presets import (
    PARLER_SPEAKERS,
    attach_sample_urls,
    kokoro_voice_list,
    preset_path,
)
from providers.whisper_stt import align, norm, spell_digits

REPO = Path(__file__).resolve().parent.parent


def _load_mix_audio():
    spec = importlib.util.spec_from_file_location("mix_audio", REPO / "bin/mix-audio.py")
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_resolve_cues_handles_repeated_phrases_sequentially() -> None:
    mix = _load_mix_audio()
    words = [
        {"word": "First", "start": 0.2, "end": 0.5},
        {"word": "my", "start": 0.6, "end": 0.8},
        {"word": "sons", "start": 0.8, "end": 1.1},
        {"word": "went", "start": 1.2, "end": 1.5},
        {"word": "then", "start": 2.0, "end": 2.2},
        {"word": "my", "start": 2.3, "end": 2.5},
        {"word": "sons", "start": 2.5, "end": 2.9},
        {"word": "returned.", "start": 3.0, "end": 3.4},
    ]
    recipe = {
        "scenes": [
            {"type": "hook", "cue": "First", "from": 0.0, "to": 0.0},
            {"type": "emphasis", "cue": "my sons", "from": 0.0, "to": 0.0},
            {"type": "outro", "cue": "my sons", "from": 0.0, "to": 0.0},
        ]
    }
    changed = mix.resolve_cues(recipe, words, duration=3.5)
    assert changed is True
    s0, s1, s2 = recipe["scenes"]
    assert s0["from"] == 0.0
    assert s1["from"] == 0.45  # 0.6 - 0.15 pre-roll
    assert s0["to"] == s1["from"]
    assert s2["from"] == 2.15  # second "my sons" at 2.3 - 0.15
    assert s1["to"] == s2["from"]
    assert s2["to"] == 4.0  # duration 3.5 + TAIL 0.5


def test_resolve_cues_fails_on_missing_phrase() -> None:
    mix = _load_mix_audio()
    words = [{"word": "Hello", "start": 0.1, "end": 0.4}]
    recipe = {"scenes": [{"type": "hook", "cue": "not spoken anywhere"}]}
    with pytest.raises(SystemExit):
        mix.resolve_cues(recipe, words, duration=1.0)


def test_whisper_spell_digits_and_align() -> None:
    assert norm("Arjuna’s!") == "arjuna's"
    spelled = spell_digits([WordTiming(word="1.3", start=1.0, end=1.6)])
    assert [w.word for w in spelled] == ["one", "point", "three"]
    assert spelled[0].start == 1.0
    assert spelled[-1].end == 1.6

    script = ["One", "morning", "in", "Ayodhya."]
    heard = [
        WordTiming(word="one", start=0.1, end=0.3),
        WordTiming(word="morning", start=0.3, end=0.7),
        WordTiming(word="in", start=0.7, end=0.9),
        WordTiming(word="ayodhya", start=0.9, end=1.4),
    ]
    timed, ratio = align(script, heard)
    assert ratio == 1.0
    assert [w.word for w in timed] == script


def test_voice_presets_catalog_and_urls(tmp_path: Path) -> None:
    assert any(s["id"] == "Divya" for s in PARLER_SPEAKERS)
    kokoro = kokoro_voice_list(REPO)
    assert len(kokoro) >= 4
    p = preset_path(tmp_path, "kokoro", "af_heart")
    p.parent.mkdir(parents=True)
    p.write_bytes(b"RIFF")
    attached = attach_sample_urls(tmp_path, "kokoro", [{"id": "af_heart"}, {"id": "bf_emma"}])
    assert attached[0]["sample_url"] == "/preset-samples/kokoro/af_heart.wav"
    assert attached[1]["sample_url"] is None


def test_models_reject_invalid_ai_video_and_authored() -> None:
    with pytest.raises(ValidationError):
        AiVideoScene(type="ai_video")  # missing timing and cue
    with pytest.raises(ValidationError):
        AiVideoScene(type="ai_video", cue="hello", ambient_volume=1.5)
    with pytest.raises(ValidationError):
        AuthoredYaml(topic="missing both script and narration")
    ok = AuthoredYaml(narration="Short test story.", narration_tempo=1.0)
    assert ok.narration_tempo == 1.0
