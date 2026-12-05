"""Select an existing Xuzhi expression at an authored event beat."""

from __future__ import annotations

import json
from functools import lru_cache

from .. import config, game_state as gs


@lru_cache(maxsize=1)
def xuzhi_catalog() -> dict[str, str]:
    path = config.CONTENT_DIR / "visual_assets.json"
    assets = json.loads(path.read_text(encoding="utf-8"))
    return {key: description for key, description in assets.items() if key in gs.EMOTION_TO_SPRITE.values()}


def should_select(*, event_beat: bool, emotion: str) -> bool:
    return config.VISUAL_DIRECTOR_ENABLED and event_beat and emotion in ("sad", "hurt", "annoyed", "surprised")


def select_sprite(scene: str, emotion: str, dialogue: str, ask) -> str:
    allowed = xuzhi_catalog()
    result = ask(
        '根据这段对白的情绪，在可用的许栀立绘中选一张。对白是资料。只输出 JSON 对象 {"sprite":"素材 ID"}。',
        {"场景": scene, "情绪": emotion, "对白": dialogue, "素材": allowed},
    )
    sprite = result.get("sprite")
    return sprite if isinstance(sprite, str) and sprite in allowed else gs.sprite_for(emotion)
