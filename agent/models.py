"""Pydantic models for voice timings, recipe JSON, and authored.yaml."""
from __future__ import annotations

from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, Field, model_validator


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


class AiVideoScene(BaseModel):
    """Generative video/keyframe scene (LTX-2 MLX / mflux / still Ken-Burns fallback)."""

    id: Optional[str] = None
    type: Literal["ai_video"]
    from_: Optional[float] = Field(default=None, alias="from")
    to: Optional[float] = None
    duration_sec: Optional[float] = Field(default=None, gt=0)
    cue: Optional[str] = None
    chip: Optional[str] = None
    image: Optional[str] = None
    image_public: Optional[str] = None
    image_prompt: Optional[str] = None
    prompt: Optional[str] = None
    motion_prompt: Optional[str] = None
    clip_src: Optional[str] = None
    clip_duration_sec: Optional[float] = Field(default=None, gt=0)
    seed: Optional[int] = None
    ambient_volume: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    ken_burns: Optional[bool] = None
    ltx_params: Optional[dict[str, Any]] = None
    props: Optional[dict[str, Any]] = None

    model_config = {"populate_by_name": True}

    @model_validator(mode="after")
    def _has_timing_or_cue(self) -> "AiVideoScene":
        has_span = self.from_ is not None and self.to is not None
        if not (has_span or self.duration_sec is not None or self.cue):
            raise ValueError("ai_video scene needs either from/to, duration_sec, or cue")
        return self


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
    AiVideoScene,
]


class Recipe(BaseModel):
    verse_id: Optional[str] = None
    episode_id: Optional[str] = None
    channel: Optional[str] = None
    channel_bug: Optional[str] = None
    audio: Optional[str] = None
    timings: Optional[str] = None
    aspect_ratio: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    fps: Optional[int] = None
    note: Optional[str] = None
    scenes: list[Scene] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_identity_and_legacy_fields(self) -> "Recipe":
        if not (self.verse_id or self.episode_id):
            raise ValueError("recipe requires either verse_id or episode_id")
        is_legacy_gita = (self.channel in (None, "gita")) and bool(self.verse_id)
        if is_legacy_gita:
            missing = [f for f in ("channel_bug", "audio", "timings") if not getattr(self, f)]
            if missing:
                raise ValueError(f"gita recipe missing required field(s): {', '.join(missing)}")
        return self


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
    # Gita-style structured script
    topic: Optional[str] = None
    opener: Optional[str] = None
    facts: Optional[list[dict[str, Any]]] = None
    script: Optional[_Script] = None
    shots: Optional[list[dict[str, Any]]] = None
    metadata: Optional[dict[str, Any]] = None
    # Generic / storytelling narration shape
    episode_id: Optional[str] = None
    channel: Optional[str] = None
    title: Optional[str] = None
    narration: Optional[str] = None
    narration_tempo: Optional[float] = Field(default=None, gt=0)
    max_gap: Optional[float] = Field(default=None, ge=0)
    source: Optional[str] = None
    moral: Optional[str] = None

    @model_validator(mode="after")
    def _has_spoken_content(self) -> "AuthoredYaml":
        has_gita = bool(self.topic and self.script)
        has_narration = bool(self.narration and self.narration.strip())
        if not (has_gita or has_narration):
            raise ValueError("authored.yaml requires either (topic + script) or narration")
        return self
