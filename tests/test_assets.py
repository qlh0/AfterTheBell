"""运行素材尺寸检查：防止再次出现立绘/背景超出 1280×720。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
IMAGES = ROOT / "game" / "images"


def test_runtime_images_fit_screen():
    for path in sorted(IMAGES.glob("bg_*.png")):
        assert Image.open(path).size == (1280, 720), f"{path.name} 未裁到 1280×720"
    for path in sorted(IMAGES.glob("xuzhi_*.png")):
        width, height = Image.open(path).size
        assert height <= 720, f"{path.name} 高度 {height} 超出画面"
        assert width <= 1280, f"{path.name} 宽度 {width} 超出画面"

def test_visual_catalog_matches_real_images_and_renpy_declarations():
    import json
    from app import game_state as gs
    from app.narrative import visual_director

    catalog = json.loads((ROOT / "content" / "visual_assets.json").read_text(encoding="utf-8"))
    script = (ROOT / "game" / "script.rpy").read_text(encoding="utf-8")
    for name in catalog:
        with Image.open(IMAGES / f"{name}.png") as asset:
            width, height = asset.size
            assert 0 < width <= 1280 and 0 < height <= 720
            asset.verify()
        if not name.startswith("prop_"):
            assert f'images/{name}.png' in script
    assert set(visual_director.xuzhi_catalog()) == set(gs.EMOTION_TO_SPRITE.values())


def test_visual_director_uses_a_role_whitelist_and_defaults(monkeypatch):
    from app import config
    from app.narrative import visual_director

    assert not visual_director.should_select(event_beat=False, emotion="sad")
    assert not visual_director.should_select(event_beat=True, emotion="happy")
    monkeypatch.setattr(config, "VISUAL_DIRECTOR_ENABLED", False)
    assert not visual_director.should_select(event_beat=True, emotion="sad")
    for invalid in ("teacher_gojo", "images/xuzhi_normal.png", ["xuzhi_smile"], None):
        assert visual_director.select_sprite(
            "classroom", "sad", "我想静一会儿。", lambda *args: {"sprite": invalid}
        ) == "xuzhi_sad"
    assert visual_director.select_sprite(
        "classroom", "sad", "我想静一会儿。", lambda *args: {"sprite": "xuzhi_guarded"}
    ) == "xuzhi_guarded"
