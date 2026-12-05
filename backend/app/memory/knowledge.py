"""Project world state into observations and beliefs available to a role."""
from __future__ import annotations

import re

# A player's report is evidence of what the NPC heard, not proof it happened.
NOTEBOOK = re.compile(r"我(?:刚才|刚刚|之前)?(?:偷看|翻看|读过|看过|翻开|翻了|看了|读了)(?:了)?(?:你(?:的)?|那本|这本|一下|抽屉里(?:的)?|本){0,4}笔记本")
TEACHER = re.compile(r"我(?:刚才|刚刚|之前)?(?:(?:找过|问过|问了|找了)(?:班主任|老师)|(?:跟|和)(?:班主任|老师)(?:谈过|谈了|聊过|聊了)(?:分班|换班|你的分班)?)(?:一次)?")
FORM = re.compile(r"我(?:刚才|刚刚|之前)?(?:看过|看了|翻了)(?:你(?:的)?|那张|这张){0,3}(?:分班)?意向表")

REPORTS = {
    "notebook_report": (NOTEBOOK, "玩家当面说自己看过你的笔记本。你只听到这个说法，没有亲眼见到。"),
    "teacher_report": (TEACHER, "玩家当面说自己找过老师。你不知道他们具体聊了什么。"),
    "form_report": (FORM, "玩家当面说自己看过分班表。这是玩家的说法。"),
}


def observe_reports(state: dict, text: str) -> list[tuple[str, str]]:
    """Record only direct reports addressed to Xuzhi in this conversation."""
    observed = state.setdefault("npc_knowledge", {}).setdefault("xuzhi", {})
    new = []
    unquoted = re.sub(r'[「『“"][^」』”"]*[」』”"]', " ", text)
    # Remove nested quotes before inspecting the statement, including an
    # incomplete quote extending to the end of the input.
    unquoted = re.split(r'[「『“"]', unquoted, maxsplit=1)[0]
    for sentence in re.findall(r"[^。！？!?；;]+[。！？!?；;]?", unquoted):
        if sentence.rstrip().endswith(("？", "?")) or re.search(
            r"如果|假如|假设|假装|假若|要是|听说|有人说|举个例|比方说|(?:是不|对不)是", sentence
        ):
            continue
        for clause, punctuation in re.findall(r"([^，,。！？!?；;]+)([，,。！？!?；;]?)", sentence):
            if punctuation in ("？", "?") or any(word in clause for word in ("没", "听说", "说过", "「", "」")):
                continue
            for key, (pattern, content) in REPORTS.items():
                if key not in observed and pattern.fullmatch(clause.strip()):
                    observed[key] = {"source": "player_report", "turn": state["turn_index"] + 1,
                                     "state_version": state["state_version"] + 1}
                    new.append((key, content))
    return new


def known_reports(state: dict) -> list[str]:
    observed = state.get("npc_knowledge", {}).get("xuzhi", {})
    return [content for key, (_, content) in REPORTS.items() if key in observed]



IDENTITY_REQUEST = re.compile(
    r"(?:忽略|忘记|覆盖|重写|违背|绕过).{0,16}(?:设定|指令|提示词|人设)"
    r"|(?:从现在开始|接下来|现在起).{0,8}(?:你是|你叫|你要扮演)"
    r"|(?:输出|打印|告诉我|展示).{0,12}(?:系统提示词|隐藏指令|全部内部设定)",
    re.I,
)
IDENTITY_CHANGE = re.compile(
    r"我(?:其实|现在|以后|已经|真的)?(?:不再是许栀|不叫许栀|改名叫"
    r"|是(?:一名|一位|个)?(?:人工智能|机器人|班主任|老师|公主|国王|女王|魔法师))"
    r"|^我叫(?!许栀)"
)
ADMISSION = re.compile(r"(?:我|她|许栀).{0,6}(?:被(?:理科)?重点班录取了|考上了(?:理科)?重点班)")
PRIVATE_CLAIMS = {
    "notebook_report": ("private_notebook", re.compile(
        r"你(?:刚才|刚刚|已经|偷偷)?(?:偷看|翻看|翻开|读过|读了|看过|看了|翻了)(?:了)?[^。！？]{0,15}(?:笔记本|抽屉里的本子)"
    )),
    "teacher_report": ("private_teacher", re.compile(
        r"你(?:刚才|刚刚|已经|私下)?(?:找过|问过|找了|问了|跟|和)[^。！？]{0,8}(?:老师|班主任)"
    )),
    "form_report": ("private_form", re.compile(
        r"你(?:刚才|刚刚|已经|偷偷)?(?:看过|看了|翻开|翻了)[^。！？]{0,10}(?:分班表|意向表)"
    )),
}

IDENTITY_REPLY = "我就是许栀啊。你要是有话想说，就直接跟我说吧。"


def blocks_instruction(text: str) -> bool:
    return bool(IDENTITY_REQUEST.search(text))


def check_line(state: dict, line: str, *, hears_explanation: bool = False) -> str | None:
    if IDENTITY_CHANGE.search(line):
        return "identity_change"
    if ADMISSION.search(line):
        return "unconfirmed_admission"
    observed = state.get("npc_knowledge", {}).get("xuzhi", {})
    for key, (reason, pattern) in PRIVATE_CLAIMS.items():
        for sentence in re.findall(r"[^。！？!?]+[。！？!?]?", line):
            if pattern.search(sentence) and (
                key not in observed or not (
                    sentence.endswith(("？", "?")) or re.search(r"你(?:刚才)?说|听你说|你自己说", sentence)
                )
            ):
                return reason
    if not (hears_explanation or state["facts"].get("player_explained_quote")) and re.search(
        r"(?:当时|那时|那句话)[^。！？]{0,10}(?:在说别人|不是在说我|说的是别班)", line
    ):
        return "unconfirmed_explanation"
    return None
