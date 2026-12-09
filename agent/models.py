"""Pydantic models used by the voice pipeline (providers/whisper_stt.py).

Trimmed from the original: only the types that providers still need."""
from __future__ import annotations

from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, Field


class WordTiming(BaseModel):
    word: str
    start: float
    end: float


class Timings(BaseModel):
    source: str
    duration: float
    words: list[WordTiming] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Recipe schema  (mirrors remotion/src/recipe.ts)
# ---------------------------------------------------------------------------

ChipTint = Literal["gold", "cream", "hot", "cool", "maroon"]
PoseKey = Literal["idle", "sanjaya_reporting", "dhrit_grieving", "dhrit_listening"]
HaloColor = Literal["gold", "hot", "cool"]


class _SceneBase(BaseModel):
    from_: float = Field(alias="from")
    to: float

    model_config = {"populate_by_name": True}


class _CharSide(BaseModel):
    char: str
    pose: PoseKey
    label: Optional[str] = None
    chip_tint: Optional[ChipTint] = None
    icon: Optional[str] = None


class TitleScene(_SceneBase):
    type: Literal["title"]
    props: dict[str, Any]  # book_chip, deva, latin — loose enough for future fields


class HookScene(_SceneBase):
    type: Literal["hook"]
    props: dict[str, Any]  # eyebrow, headline, chip


class TwoArmiesScene(_SceneBase):
    type: Literal["two_armies"]
    props: dict[str, Any]  # left_army, right_army, keyword, background


class DialogueScene(_SceneBase):
    type: Literal["dialogue"]
    props: dict[str, Any]  # left, right, background — _CharSide shape


class VersePlaqueScene(_SceneBase):
    type: Literal["verse_plaque"]
    props: dict[str, Any]


class EmphasisScene(_SceneBase):
    type: Literal["emphasis"]
    props: dict[str, Any]


class ReflectionScene(_SceneBase):
    type: Literal["reflection"]
    props: dict[str, Any]


class OutroScene(_SceneBase):
    type: Literal["outro"]
    props: dict[str, Any]  # left_char, right_char, headline, chips


class SpotlightScene(_SceneBase):
    type: Literal["spotlight"]
    props: dict[str, Any]  # char, pose, background, eyebrow, headline, glow


class QuizScene(_SceneBase):
    type: Literal["quiz"]
    props: dict[str, Any]  # eyebrow, word, question, options, answer, reveal, countdown


Scene = Union[
    TitleScene,
    HookScene,
    TwoArmiesScene,
    DialogueScene,
    VersePlaqueScene,
    EmphasisScene,
    ReflectionScene,
    OutroScene,
    SpotlightScene,
    QuizScene,
]


class Recipe(BaseModel):
    verse_id: str
    channel_bug: str
    audio: str
    timings: str
    scenes: list[Scene] = Field(min_length=1)


# ---------------------------------------------------------------------------
# AuthoredYaml schema  (mirrors what bin/regen-voice.py reads)
# ---------------------------------------------------------------------------

class _HookVariant(BaseModel):
    text: str
    score: float


class _Script(BaseModel):
    hook_variants: list[_HookVariant] = Field(min_length=1)
    setup: str
    beats: list[str]
    payoff: str
    loop_line: str
    facts_used: Optional[list[int]] = None
    keywords: Optional[list[str]] = None


class AuthoredYaml(BaseModel):
    topic: str
    opener: Optional[str] = None
    facts: Optional[list[dict[str, Any]]] = None
    script: _Script
    shots: Optional[list[dict[str, Any]]] = None
    metadata: Optional[dict[str, Any]] = None
