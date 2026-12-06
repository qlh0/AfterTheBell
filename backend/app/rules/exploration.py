"""Parse attempted actions and commit only authored, scene-appropriate effects."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal, cast, get_args

from .. import game_state as gs
from ..memory import knowledge
from . import actions

Action = Literal[
    "discover_notebook", "read_notebook", "read_class_form",
    "talk_to_teacher", "give_space", "leave_scene", "return_to_gate",
    "visit_classroom", "visit_corridor", "visit_library", "visit_shop", "other",
]
DESTINATION_NAMES = {"教室": "classroom", "走廊": "corridor", "图书馆": "library", "小卖部": "shop"}
ACTIVITY_DESTINATIONS = {"visit_" + scene: scene for scene in DESTINATION_NAMES.values()}
CAMPUS_SCENES = ("classroom", "corridor", "library")
SCENE_LABELS = {**{scene: name for name, scene in DESTINATION_NAMES.items()}, "school_gate": "校门口"}
LOCAL_ACTIONS = {*ACTIVITY_DESTINATIONS, "give_space", "leave_scene", "return_to_gate"}
ACTIONS = tuple(action for action in get_args(Action) if action not in LOCAL_ACTIONS)
PROPS = {"read_notebook": "prop_notebook", "read_class_form": "prop_class_form"}
NOTEBOOK = "「我想试试理科重点班，那里的课程正是我想学的。可是换班以后，他还会等我一起放学吗？」"
FORM = "分班意向表｜姓名：许栀｜意向：申请理科重点班｜状态：意向登记，尚未确认。"

PROP_CAPTIONS = {"prop_notebook": NOTEBOOK, "prop_class_form": FORM}


@dataclass
class Effect:
    narration: str
    changes: list[dict]
    meaningful: bool = False


def recognize(text: str) -> Action | None:
    """None allows classification. 'other' blocks it for non-attempts and commands."""
    if (knowledge.blocks_instruction(text) or text.lstrip().startswith(("{", "[", "```"))
            or re.search(r"不(?:想|要|用|打算|找|看|翻|离开|回家)|别(?:找|看|翻|走|去|进|回)|不(?:去|进|前往|到|回)|如果|假如|假设|「|『|“", text)):
        return "other"
    destination = re.search(
        r"(?:前往|进入|进|去|走到|走进|走向|返回|回到|回|到)(?:一趟|趟)?\s*(教室|走廊|图书馆|小卖部)", text
    )
    if destination:
        return cast(Action, "visit_" + DESTINATION_NAMES[destination[1]])
    if re.search(r"(?:返回|回到|回)校门口", text):
        return "return_to_gate"
    if re.search(r"(?:找|询问|请教|走向|问|和|跟).{0,8}(?:老师|班主任)|(?:老师|班主任).{0,8}(?:聊|问|请教)", text):
        return "talk_to_teacher"
    if re.search(r"退后一步|退开一点|让开|给(?:她|许栀)一点空间", text):
        return "give_space"
    if "笔记本" in text and re.search(r"翻|读|打开|查看|看看|看一眼", text):
        return "read_notebook"
    if re.search(r"分班(?:意向)?表|意向表", text) and re.search(r"翻|读|打开|查|看|核对", text):
        return "read_class_form"
    if re.search(r"离开(?:当前场景|教室|这里|校门口|图书馆|走廊|小卖部)?|先走|回家|去校门口", text):
        return "leave_scene"
    if re.search(r"抽屉|(?:搜|探索|调查|观察).{0,8}教室|教室.{0,8}(?:搜|探索|调查|观察)", text):
        return "discover_notebook"
    return None


def classified(result: dict, text: str) -> Action:
    action = result.get("action")
    # The model does not supply narration, parameters, facts, or state changes.
    if set(result) != {"action"} or not isinstance(action, str) or action not in ACTIONS:
        return "other"
    if action in PROPS and not re.search(r"读|翻|打开|摊开|查看|看内容|看看|看一眼", text):
        return "other"
    if action == "talk_to_teacher" and not any(word in text for word in ("老师", "班主任")):
        return "other"
    return cast(Action, action)


def teacher_available(state: dict, profile: dict) -> bool:
    return (
        state["scene"] in profile.get("available_scenes", ())
        and state.get("time_slot", "after_school") in profile.get("available_time_slots", ())
        and state.get("active_storylet") != "school_gate_finale"
    )


def examine(state: dict, action: Action) -> Effect:
    if action in ("discover_notebook", "read_notebook", "read_class_form"):
        if state["scene"] != "classroom":
            return Effect("桌上的表和抽屉里的东西都还在教室，这里看不到。", [])
        if action == "discover_notebook":
            changes = gs.apply_fact_changes(state, ["notebook_discovered"], action)
            return Effect("许栀的抽屉半开着，一本笔记本露出一角。", changes, bool(changes))

        if action == "read_notebook":
            facts = ["notebook_discovered", "notebook_read"]
            line = "你从半开的抽屉里认出那本笔记本，翻到写着分班的那一页。" + NOTEBOOK
        else:
            facts = ["class_form_read"]
            line = FORM
        changes = gs.apply_fact_changes(state, facts, action)
        state["prop_view"] = PROPS[action]
        state["prop_scene"] = state["scene"]
        return Effect(line, changes, bool(changes))

    if action == "give_space":
        if state.get("active_storylet") == "school_gate_finale":
            return Effect("她在路口停下来，等你把话说完。", [])
        if state.get("teacher_active"):
            return Effect("老师仍站在你面前。你稍稍退开了一点。", [])
        if state.get("gave_space"):
            return Effect("你留在原地，安静地等她整理完。", [])
        state["gave_space"] = True
        changes, _ = actions.commit_actions(state, ["support_autonomy"], reason=action)
        return Effect("你往旁边让了让。她把剩下的东西自己整理好，朝你点点头。", changes, True)

    return Effect("你观察了一会儿，没有新的发现。", [])
