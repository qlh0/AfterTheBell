"""对外 HTTP 契约（Pydantic）。客户端只看到这里定义的字段。"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from .game_state import EMOTION_TO_SPRITE, SCENES

SCENE_IDS = SCENES
SPRITE_IDS = frozenset(EMOTION_TO_SPRITE.values()) | {"teacher_gojo", "xuzhi_sad", "xuzhi_angry"}
InteractionMode = Literal["dialogue", "xuzhi", "action", "teacher"]
EMOTIONS = ("guarded", "normal", "relieved", "happy", "hurt", "sad", "annoyed", "soft")
ENDING_PHASES = ("none", "eligible", "prepared", "committed")
PLANNING_STATUS = ("not_required", "scheduled", "skipped", "activated", "none")


class Suggestion(BaseModel):
    """可放入对话或行动输入框的参考文本。"""

    id: str
    label: str
    text: str


class Presentation(BaseModel):
    scene_id: str = "classroom"
    sprite_id: str = "xuzhi_guarded"
    day: Literal[1, 2] = 1
    day_label: str = "第一天"
    teacher_active: bool = False
    prop_view: Literal["prop_notebook", "prop_class_form"] | None = None
    prop_scene: Literal["classroom"] | None = None
    prop_caption: str = ""
    event_title: str | None = None
    event_badge: bool = False
    action_suggestions: list[Suggestion] = Field(default_factory=list)

    @field_validator("scene_id")
    @classmethod
    def _scene_whitelisted(cls, v: str) -> str:
        if v not in SCENE_IDS:
            raise ValueError(f"scene_id 不在白名单: {v}")
        return v

    @field_validator("sprite_id")
    @classmethod
    def _sprite_whitelisted(cls, v: str) -> str:
        if v not in SPRITE_IDS:
            raise ValueError(f"sprite_id 不在白名单: {v}")
        return v


class Change(BaseModel):
    path: str
    before: Any = None
    after: Any = None
    reason: str = ""


class TurnView(BaseModel):
    index: int = 0
    meaningful_turns: int = 0
    progress: int = 0
    budget: int = 12
    near_end: bool = False


class PublicState(BaseModel):
    scene: str = "classroom"
    day: Literal[1, 2] = 1
    day_label: str = "第一天"
    ending_phase: str = "none"
    ending_id: str | None = None
    turn: TurnView = Field(default_factory=TurnView)
    can_advance: bool = True
    goals: dict[str, str] = Field(default_factory=dict)


class EndingBlock(BaseModel):
    id: str
    title: str
    subtitle: str = ""
    epilogue: list[str] = Field(default_factory=list)
    closing_line: str = ""


class StartRequest(BaseModel):
    player_name: str | None = Field(default=None, max_length=16)


class StartResponse(BaseModel):
    game_id: str
    state_version: int
    narration: list[str] = Field(default_factory=list)
    dialogue: str = ""
    emotion: str = "guarded"
    presentation: Presentation = Field(default_factory=Presentation)
    state: PublicState = Field(default_factory=PublicState)
    suggestions: list[Suggestion] = Field(default_factory=list)


class InteractRequest(BaseModel):
    mode: InteractionMode = "dialogue"
    text: str = Field(min_length=1, max_length=300)
    request_id: str = Field(min_length=8, max_length=64)
    expected_state_version: int | None = None

    @field_validator("text")
    @classmethod
    def _strip_text(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("text 不能为空")
        return v


class AdvanceRequest(BaseModel):
    request_id: str = Field(min_length=8, max_length=64)
    expected_state_version: int | None = None
    intent: Literal["continue", "leave_classroom", "find_xuzhi", "continue_scene"] = "continue"


class DiaryEntry(BaseModel):
    """玩家能翻开的一页：原话 + 她的旁注，没有数值。"""

    turn: int = 0
    day: int = 1
    day_label: str = ""
    scene: str = ""
    scene_label: str = ""
    label: str = ""
    quote: str = ""
    note: str = ""


class DiaryUpdate(BaseModel):
    updated: bool = False
    banner: str = ""
    notice: str = ""
    entry: DiaryEntry | None = None
    count: int = 0


class DiaryResponse(BaseModel):
    game_id: str
    branch_id: str
    count: int
    entries: list[DiaryEntry]


class TeacherHandoff(BaseModel):
    presentation: Presentation
    dialogue: str
    scene_opening: str = ""


class SceneHandoff(BaseModel):
    presentation: Presentation
    dialogue: str
    narration: list[str]
    arrival: str


class InteractResponse(BaseModel):
    game_id: str
    request_id: str
    state_version: int
    speaker: Literal["xuzhi", "teacher", "narrator"] = "xuzhi"
    teacher_handoff: TeacherHandoff | None = None
    scene_handoff: SceneHandoff | None = None
    dialogue: str = ""
    emotion: str = "guarded"
    narration: list[str] = Field(default_factory=list)
    scene_opening: str = ""
    presentation: Presentation = Field(default_factory=Presentation)
    committed_changes: list[Change] = Field(default_factory=list)
    active_event_id: str | None = None
    can_advance: bool = True
    planning_status: str = "not_required"
    scheduled_event_id: str | None = None
    turn: TurnView = Field(default_factory=TurnView)
    state: PublicState = Field(default_factory=PublicState)
    ending: EndingBlock | None = None
    suggestions: list[Suggestion] = Field(default_factory=list)
    diary: DiaryUpdate = Field(default_factory=DiaryUpdate)
    ui_hints: dict[str, Any] = Field(default_factory=dict)


class AdvanceResponse(BaseModel):
    game_id: str
    request_id: str
    state_version: int
    narration: list[str] = Field(default_factory=list)
    scene_opening: str = ""
    presentation: Presentation = Field(default_factory=Presentation)
    active_event_id: str | None = None
    can_advance: bool = True
    planning_status: str = "not_required"
    turn: TurnView = Field(default_factory=TurnView)
    state: PublicState = Field(default_factory=PublicState)
    ending: EndingBlock | None = None
    suggestions: list[Suggestion] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    error: str
    detail: str = ""


class ConflictResponse(BaseModel):
    error: str = "state_version_conflict"
    detail: str = ""
    current_state_version: int
    state: PublicState | None = None
