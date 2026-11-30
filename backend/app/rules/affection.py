"""Player-facing relationship rules for the exploration game."""
from .. import game_state as gs

REWARDED_ACTIONS = {
    "care": (3, "关心她"),
    "ask_distance": (2, "认真问起她最近的状态"),
    "apology": (5, "主动道歉"),
    "explain_own_words": (6, "解释走廊里那句话"),
    "support_autonomy": (6, "尊重她自己决定"),
    "express_romance": (5, "明确表达心意"),
    "discuss_class_future": (5, "认真谈分班后怎么相处"),
}
EVENT_BONUSES = {
    "clarified": (6, "误会说清了"),
    "repaired": (6, "修复了冲突"),
    "discussed_respectfully": (5, "谈清了分班"),
    "walked_and_talked": (4, "同行并谈到两人的事"),
    "walked_together": (3, "接受同行"),
    "shared_warmth": (3, "接住共同回忆"),
    "nostalgia_shared": (2, "接住旧笔记本的话题"),
    "admitted_distance": (2, "谈到她最近的疏远"),
}
EVENT_PENALTIES = {"worse", "worsened", "conflict_emerged", "distance_kept"}


def score_dialogue(state, analysis, across_boundary):
    if across_boundary or "control_autonomy" in analysis.actions:
        state["boundary_unresolved"] = True
        return -8, ["越过她的界限"]
    repairing_boundary = state.get("boundary_unresolved")
    if "apology" in analysis.actions:
        state["boundary_unresolved"] = False
    already = state.setdefault("affection_rewards", [])
    rewards = []
    for key, (amount, description) in REWARDED_ACTIONS.items():
        if key in analysis.actions and key not in already:
            if key == "apology" and not (repairing_boundary or analysis.topics & {"misunderstanding", "distance", "class_change"}):
                continue
            already.append(key)
            rewards.append((amount, description))
    knows_worry = state["facts"].get("notebook_read") or state["facts"].get("teacher_consulted")
    if knows_worry and "discuss_class_future" in analysis.actions and "responded_to_clue" not in already:
        already.append("responded_to_clue")
        rewards.append((8, "用线索回应她对分班后的担心"))
    return max((amount for amount, _ in rewards), default=0), [reason for _, reason in rewards]


def limit_turn(before, amount, outcome=None):
    if outcome in EVENT_PENALTIES:
        amount = min(amount, -6)
    elif amount >= 0 and outcome in EVENT_BONUSES:
        bonus, _ = EVENT_BONUSES[outcome]
        amount = max(amount, bonus) if outcome in ("clarified", "repaired") else amount + bonus
    return gs.clamp(before + max(-8, min(9, amount)))


def crossed_boundary(analysis):
    text = analysis.normalized
    return "笔记本" in text and any(word in text for word in ("必须", "不许", "逼你", "非说不可", "给我说"))


def disclosure(score, analysis, boundary=False):
    if boundary:
        return "boundary", "这事我想自己决定。你先听我把话说完，好吗？"
    if "class_change" not in analysis.topics or not analysis.is_question:
        return None, None
    if score < 45:
        return "guarded", "这个我想自己决定。等我想好了再说吧。"
    if score < 60:
        return "class_reason", "重点班的理科课更适合我，我想自己试试。"
    return "class_worry", "重点班的理科课更适合我。就是有点怕，换班以后放学碰不到你了。"


def can_clarify(state):
    rel = state["relationship"]
    if state.get("exploration"):
        return rel["affection"] >= 48 and not state.get("boundary_unresolved")
    return rel["trust"] >= 42 and rel["respect_for_autonomy"] >= 40
