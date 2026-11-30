"""游戏引擎：把「玩家输入 → 角色对白 → 规则提交 → 事件/结局」串成一次完整回合。

一次 /interact 的固定顺序（普通对话只调用一次角色 Agent，不串行调导演）：
    读状态 → 激活已排期事件 → 解析输入 → 角色回复（1 次 Agent）
    → 白名单动作提交 → 事件收尾 → 回合计数 → 场景推进
    → 目标/结局资格 → （必要时）确定性规划下一事件 → 乐观并发提交 → 返回完整 JSON
"""

from __future__ import annotations

import uuid
from typing import Any

from . import config
from . import game_state as gs
from . import records
from .agents import character
from .agents.mock_character import AgentReply
from .content import Content, load_content
from .db import Database, new_game_id
from .memory import knowledge, store as memory_store
from .narrative import director_llm, scheduler
from .rules import actions as action_rules
from .rules import class_talk
from .rules import goals as goal_rules
from .rules import endings as ending_rules
from .rules import affection, meaningful_turn, storylet_resolution, suggestions as suggestion_rules
from .rules import npc_intents
from .rules import storylet_progress as progress_rules
from .rules import threads as thread_rules

OPENING_NARRATION = [
    "放学铃响过二十分钟，教室里只剩下你们两个。这一周她回消息一直很慢，放学也总是先走——你还没找到机会问她。",
    "收书包时，她把桌角一张对折的纸压到课本最下面。你瞥见抬头印着「分班意向表」。",
    "你想起前几天在走廊，你随口跟陈屿说过一句「高中谈恋爱很麻烦」——当时她好像就在旁边。",
]
OPENING_LINE = "「你怎么还在？」"


class GameNotFound(Exception):
    pass


class VersionConflict(Exception):
    def __init__(self, current_version: int, state: dict[str, Any]) -> None:
        super().__init__(f"state_version 冲突：当前 {current_version}")
        self.current_version = current_version
        self.state = state


class EndingCommitted(Exception):
    def __init__(self, ending_id: str | None) -> None:
        super().__init__(f"本局已结束：{ending_id}")
        self.ending_id = ending_id


class GameNotEnded(Exception):
    def __init__(self, game_id: str) -> None:
        super().__init__(f"本局还没有结束：{game_id}")
        self.game_id = game_id


class Engine:
    def __init__(self, db: Database, content: Content | None = None) -> None:
        self.db = db
        self.content = content or load_content()

    # ---------------- 对外：开始 ----------------

    def start(self, exploration: bool = False) -> dict[str, Any]:
        game_id = new_game_id()
        state = gs.default_state(game_id, self.content.goal_ids(), self.content.budget())
        thread_rules.sync(state)
        state["npc"]["current_emotion"] = gs.derive_emotion(state)
        opening = list(OPENING_NARRATION)
        if exploration:
            state.update(exploration=True, scene_steps=0)
            opening[1:] = ["她桌上压着分班意向表，抽屉还露出一本笔记本。老师在走廊收表，有问题可以去找他。"]
        self.db.create_game(state)
        branch = state["branch_id"]
        self.db.add_event(game_id, "game_started", "system", "committed",
                          {"scene": state["scene"]}, 0, branch_id=branch)
        for line in opening:
            self.db.add_turn(game_id, 0, "narration", line, branch_id=branch)
        self.db.add_turn(game_id, 0, "xuzhi", OPENING_LINE, {"opening": True}, branch_id=branch)
        return {
            "game_id": game_id,
            "state_version": state["state_version"],
            "narration": opening,
            "dialogue": OPENING_LINE,
            "emotion": "guarded",
            "presentation": self._presentation(state),
            "state": self._public_state(state),
            "suggestions": suggestion_rules.suggestions(state),
        }

    # ---------------- 对外：一次对话 ----------------

    def interact(
        self,
        game_id: str,
        text: str,
        request_id: str,
        expected_state_version: int | None = None,
        mode: str = "dialogue",
    ) -> dict[str, Any]:
        state = self.db.load_state(game_id)
        if state is None:
            raise GameNotFound(game_id)
        branch_id = state.get("branch_id", "main")
        cached = self.db.get_cached_response(game_id, request_id, branch_id)
        if cached is not None:
            return cached
        if state["ending_phase"] == "committed":
            raise EndingCommitted(state.get("ending_id"))
        if expected_state_version is not None and expected_state_version != state["state_version"]:
            raise VersionConflict(state["state_version"], state)

        if state.get("exploration"):
            if mode == "action":
                return self._explore(state, text, request_id)
            if mode == "dialogue" and state.get("teacher_active"):
                return self._explore(state, text, request_id, teacher_followup=True)
            state["teacher_active"] = False

        base_version = state["state_version"]
        changes: list[dict[str, Any]] = []
        narration: list[str] = []
        events: list[dict[str, Any]] = []
        memories: list[dict[str, Any]] = []

        # 1. 新回合开始：激活已排期事件（或直接进入 finale）
        activation = None
        if config.STORYLETS_ENABLED:
            activation = scheduler.try_activate(state, self.content.storylets)
        if activation is not None:
            narration.extend(activation.exposition)
            narration.append(activation.cue)
            changes.append({
                "path": "active_storylet",
                "before": None,
                "after": activation.storylet.id,
                "reason": f"activated:{activation.how}",
            })
            events.append({
                "event_id": activation.storylet.id,
                "kind": "storylet",
                "status": "activated",
                "payload": {"how": activation.how, "title": activation.storylet.title},
            })

        active = self.content.storylets.get(state["active_storylet"])
        exploration = bool(state.get("exploration"))
        before = state["relationship"]["affection"]
        reward, reward_reasons = 0, []
        disclosure = None

        # 2. 解析玩家输入（规则，不依赖模型）
        analysis = meaningful_turn.analyze(text)
        reports = knowledge.observe_reports(state, text)
        for key, detail in reports:
            memories.append({"kind": "belief", "content": detail, "importance": 5,
                             "source_event_id": key, "source": "player_report",
                             "tags": ["notebook" if key == "notebook_report" else "class_change"]})

        # 3. 角色回复：普通对话只在这里调用一次 Agent
        expected_ending = None
        if active is not None and active.kind == "finale":
            expected_ending = ending_rules.preview_ending(state, self.content)
        reply = character.reply(
            state, analysis, active, expected_ending, db=self.db, game_id=game_id
        )
        self._record_llm(game_id, reply, branch_id)
        if exploration:
            boundary = affection.crossed_boundary(analysis) or "control_autonomy" in analysis.actions
            disclosure_score = min(before, 44) if state.get("boundary_unresolved") else before
            disclosure, authored = affection.disclosure(disclosure_score, analysis, boundary)
            if authored and (active is None or active.kind != "finale"):
                reply.dialogue = authored
                reply.emotion = {"boundary": "annoyed", "guarded": "guarded",
                                 "class_reason": "normal", "class_worry": "soft"}[disclosure]
                if disclosure in ("class_reason", "class_worry"):
                    revealed = state.setdefault("xuzhi_disclosures", {})
                    revealed["class_reason"] = True
                    revealed[disclosure] = True
            else:
                disclosure = None
                if reply.source != "llm" and any(key == "notebook_report" for key, _ in reports):
                    reply.dialogue = "你说你看过了？那是我自己的本子。你先告诉我，你看到哪儿了？"
                    reply.emotion = "guarded"
        if getattr(reply, "beat", None):
            narration.append(reply.beat)

        # 3.5 分班只讲一次：事件外问到、她也说清了计划，也算「谈过分班」
        class_changes = (class_talk.commit(state, analysis, reply.dialogue)
                         if not exploration or disclosure in ("class_reason", "class_worry") else [])
        if class_changes:
            changes.extend(class_changes)
            events.append({
                "event_id": "class_talk",
                "kind": "storylet",
                "status": "resolved",
                "payload": {"outcome": "class_talk", "reason": "玩家问到分班，她说清了自己的打算"},
            })

        # 4. 提交动作（白名单 + 每回合上限）
        #    规则动作优先；模型只能补充低风险动作（care / small_talk 等）。
        final_actions, action_notes = meaningful_turn.resolve_actions(analysis, reply.actions)
        action_changes, notes = action_rules.commit_actions(
            state, final_actions, reason=f"turn:{state['turn_index']}", analysis=analysis
        )
        notes.extend(action_notes)
        if reply.notes:
            notes.extend(reply.notes)
        if exploration:
            reward, reward_reasons = affection.score_dialogue(state, analysis, boundary)
            action_changes = [change for change in action_changes if change["path"] != "relationship.affection"]
            state["relationship"]["affection"] = affection.limit_turn(before, reward)
        changes.extend(action_changes)

        # 4.5 她的主动意图：只排期、不结算；上下文不成立就忽略
        preferred_intent = None
        if (exploration and before >= 75 and state["scene"] == "school_gate"
                and state["facts"].get("class_change_discussed") and "class_change" in analysis.topics
                and not state.get("boundary_unresolved")):
            preferred_intent = "invite_walk_home"
        npc_event = self._maybe_npc_initiative(state, reply, preferred_intent)
        if npc_event is not None:
            events.append(npc_event)
            if preferred_intent and npc_event["status"] == "scheduled":
                reply.dialogue += "分班以后，你还愿意等我一起走吗？"
                disclosure = "invites_future_walk"

        # 5. 事件推进：证据足够才结算；否则等待 / 超时放弃（绝不默认成功）
        ending_block: dict[str, Any] | None = None
        resolved_id: str | None = None
        if active is not None:
            resolved_set = state.setdefault("resolved_storylets", [])
            progress_rules.update_evidence(state, active, analysis, reply.actions)
            state["storylet_turns"] = int(state.get("storylet_turns", 0)) + 1

            if active.kind == "finale":
                ev = progress_rules.evaluate(state, active, analysis)
                if ev.outcome and active.id not in resolved_set and (not state.get("exploration") or state["scene_steps"] >= 9):
                    resolution = ending_rules.resolve(state, self.content)
                    changes.extend(resolution.changes)
                    ending_block = ending_rules.ending_block(state, self.content)
                    resolved_id = active.id
                    resolved_set.append(active.id)
                    state["last_storylet_resolved_turn"] = state["turn_index"]
                    events.append({
                        "event_id": active.id,
                        "kind": "storylet",
                        "status": "resolved",
                        "payload": {
                            "ending": state["ending_id"],
                            "failed_goals": resolution.failed_goals,
                            "reason": ev.reason,
                            "evidence": ev.evidence or state.get("storylet_evidence", {}),
                        },
                    })
                    memories.append({
                        "kind": "ending",
                        "content": f"结局：{ending_block['title']}",
                        "importance": 5,
                        "tags": ["ending", state.get("ending_id") or ""],
                    })
                else:
                    state["storylet_stage"] = "interacting"
                    events.append({
                        "event_id": active.id, "kind": "storylet", "status": "pending",
                        "payload": {"reason": ev.reason, "evidence": state.get("storylet_evidence", {})},
                    })
            else:
                ev = progress_rules.evaluate(state, active, analysis)
                if ev.outcome and active.id not in resolved_set:
                    allowed = progress_rules.allowed_outcomes(state, active, analysis)
                    chosen = reply.storylet_outcome if reply.storylet_outcome in allowed else ev.outcome
                    resolution = storylet_resolution.resolve(state, active, analysis, chosen)
                    if resolution is not None:
                        if exploration:
                            state["relationship"]["affection"] = affection.limit_turn(before, reward, resolution.outcome)
                            resolution.changes = [change for change in resolution.changes
                                                  if change["path"] != "relationship.affection"]
                            if resolution.outcome in affection.EVENT_BONUSES:
                                reward_reasons.append(affection.EVENT_BONUSES[resolution.outcome][1])
                            if resolution.outcome in affection.EVENT_PENALTIES:
                                reward_reasons.append("这次对话谈僵了")
                        changes.extend(resolution.changes)
                        narration.extend(resolution.narration)
                        scheduler.clear_active(state)
                        resolved_id = active.id
                        resolved_set.append(active.id)
                        state["last_storylet_resolved_turn"] = state["turn_index"]
                        events.append({
                            "event_id": active.id,
                            "kind": "storylet",
                            "status": "resolved",
                            "payload": {
                                "outcome": resolution.outcome,
                                "proposed_outcome": reply.storylet_outcome,
                                "reason": ev.reason,
                                "evidence": dict(state.get("storylet_evidence", {})),
                            },
                        })
                        if resolution.memory is not None:
                            kind, content, importance, tags = resolution.memory
                            memories.append({
                                "kind": kind,
                                "content": content,
                                "importance": importance,
                                "tags": tags,
                                "source_event_id": resolved_id,
                                "source": "observed_event",
                            })
                else:
                    abandon, why = progress_rules.should_abandon(state, active)
                    if abandon:
                        state.setdefault("abandoned_storylets", []).append({
                            "id": active.id,
                            "reason": why,
                            "turn": state["turn_index"],
                        })
                        scheduler.clear_active(state)
                        narration.append("她没再继续这个话题。")
                        events.append({
                            "event_id": active.id, "kind": "storylet", "status": "abandoned",
                            "payload": {"reason": why, "evidence": state.get("storylet_evidence", {})},
                        })
                    else:
                        state["storylet_stage"] = "interacting"
                        events.append({
                            "event_id": active.id, "kind": "storylet", "status": "pending",
                            "payload": {"reason": ev.reason, "evidence": state.get("storylet_evidence", {})},
                        })

        # 6. 回合计数
        state["turn_index"] += 1
        if analysis.is_meaningful:
            state["meaningful_turns"] += 1

        # 7. 场景推进：放学了就该走，避免玩家永远困在教室
        moved = False
        if state.get("exploration"):
            moved = self._exploration_step(state, narration, events)
            if moved and active and state["active_storylet"] and state["scene"] not in active.allowed_scenes:
                scheduler.clear_active(state)
        elif state["scene"] == "classroom" and (
            "leave" in analysis.topics or gs.progress(state) >= 5
        ):
            state["scene"] = "school_gate"
            moved = True
            narration.append("你们收好各自的东西，一前一后下了楼。校门口的路灯刚亮。")
            changes.append({
                "path": "scene",
                "before": "classroom",
                "after": "school_gate",
                "reason": "after_school",
            })
            events.append({"event_id": "scene_transition", "kind": "scene", "status": "committed",
                           "payload": {"to": "school_gate"}})

        # 8. 目标与结局资格
        changes.extend(goal_rules.record_goal_progress(state, self.content))
        if not state.get("exploration") and ending_rules.maybe_make_eligible(state):
            changes.append({
                "path": "ending_phase",
                "before": "none",
                "after": "eligible",
                "reason": "finale_reachable",
            })
            events.append({"event_id": "ending_eligible", "kind": "ending", "status": "eligible",
                           "payload": {}})

        # 9. 规划下一事件：关键节点才请导演；普通闲聊不触发
        planning_status = "not_required"
        director_choice = None
        if state["ending_phase"] != "committed" and config.STORYLETS_ENABLED:
            reason = (
                "storylet_resolved" if resolved_id
                else ("advance" if moved else "turn")
            )
            plan = scheduler.plan_next(
                state,
                self.content.storylets,
                reason,
                chooser=lambda st, el: director_llm.choose(
                    st, el, self.content, self.db, game_id, why=reason
                ),
            )
            planning_status = plan.status
            director_choice = plan.director
            self._record_director(game_id, director_choice, branch_id)
            if plan.status != "not_required":
                events.append({
                    "event_id": plan.storylet_id or "no_event",
                    "kind": "director",
                    "status": plan.status,
                    "payload": {
                        "reason": plan.reason,
                        "choice": plan.storylet_id,
                        "source": getattr(director_choice, "source", "deterministic"),
                        "director_reason": getattr(director_choice, "reason", ""),
                        "based_on_version": state["state_version"],
                    },
                })

        # 9.5 兜底收束：没有可用事件（或消融对照关掉 Storylet）时，也不能无限聊下去
        force_at = (
            int(state["budget"]["soft_end_at"])
            if not config.STORYLETS_ENABLED
            else int(state["budget"]["hard_end_at"])
        )
        exploration_done = state.get("exploration") and state["scene"] == "school_gate" and state["scene_steps"] >= 10
        if state["ending_phase"] != "committed" and (exploration_done or not state.get("exploration") and (
            gs.progress(state) >= force_at or state["turn_index"] >= force_at
        )):
            resolution = ending_rules.resolve(state, self.content)
            changes.extend(resolution.changes)
            ending_block = ending_rules.ending_block(state, self.content)
            narration.append("天已经完全黑下来了，你们站在校门口，谁都没有先走。")
            events.append({
                "event_id": "forced_finale",
                "kind": "ending",
                "status": "committed",
                "payload": {"reason": "hard_end_without_finale", "ending": state["ending_id"]},
            })

        # 9.6 线索状态与事实对齐（幂等；读档分支自带快照）
        changes.extend(thread_rules.sync(state))

        # 10. 收尾：情绪 → 版本 → 乐观并发提交 → 日志
        emotion = reply.emotion if reply.emotion in gs.EMOTIONS else gs.derive_emotion(state)
        if state["relationship"]["respect_for_autonomy"] < 35 or state["ending_phase"] == "committed":
            emotion = gs.derive_emotion(state)
        state["npc"]["current_emotion"] = emotion
        if state.get("exploration"):
            state["sprite_override"] = director_llm.select_sprite(state["scene"], emotion, reply.dialogue)
            after = state["relationship"]["affection"]
            state["last_step"] = {"mode": "dialogue", "text": text, "previous_version": base_version,
                                  "affection_before": before, "affection_after": after,
                                  "reasons": reward_reasons, "disclosure": disclosure}
            if after != before:
                changes.append({"path": "relationship.affection", "before": before,
                                "after": after, "reason": "、".join(reward_reasons)})
            state["prop_view"] = None
        state["state_version"] = base_version + 1
        current_active = self.content.storylets.get(state["active_storylet"])

        response = self._interact_response(
            state=state,
            request_id=request_id,
            reply=reply,
            analysis=analysis,
            narration=narration,
            changes=changes,
            planning_status=planning_status,
            storylet=current_active,
            ending_block=ending_block,
            notes=notes,
        )

        def write_context(conn):
            self._persist_turn_logs(game_id, state, text, reply, analysis, narration, events,
                                    memories, branch_id, connection=conn)

        if not self.db.save_state_cas(state, base_version, request_id, "interact", response, write_context):
            latest = self.db.load_state(game_id) or state
            raise VersionConflict(latest.get("state_version", -1), latest)

        # 结局提交后保存一份对局记录（失败不影响对局；/record 可按需重建）
        if ending_block is not None and state["ending_phase"] == "committed":
            try:
                records.save(self.db, state, self.content, ending_block)
            except Exception:
                pass
        return response

    def _exploration_step(self, state, narration, events, leave=False):
        state["scene_steps"] += 1
        if state["scene"] == "classroom" and (leave or state["scene_steps"] >= 10):
            state["scene"] = "school_gate"
            state["scene_steps"] = 0
            narration.append("你们收好东西，一前一后下了楼。校门口的路灯刚亮。")
            events.append({"event_id": "scene_transition", "kind": "scene", "status": "committed",
                           "payload": {"to": "school_gate"}})
            return True
        if leave:
            state["scene_steps"] = 10
        return False

    def _explore(self, state, text, request_id, teacher_followup=False):
        if teacher_followup:
            plan = {"action": "talk_to_teacher"}
        elif text == "离开当前场景":
            plan = {"action": "leave_scene"}
        else:
            plan = director_llm.plan_action(state["scene"], text, talking_to_teacher=state.get("teacher_active", False))
        action = plan.get("action")
        classroom = state["scene"] == "classroom"
        narration = []
        events = []
        state["prop_view"] = None
        state["teacher_active"] = False
        teacher_dialogue = ""
        facts = state["facts"]
        score = state["relationship"]["affection"]
        reward_reasons = []
        event_id = None
        if action in ("discover_notebook", "read_notebook") and classroom:
            facts["old_note_seen"] = True
            event_id = "notebook"
            if action == "read_notebook":
                facts["notebook_read"] = facts["player_knows_class_change"] = True
                state["prop_view"] = "prop_notebook"
                narration.append("「我想试试理科重点班，那里的课程正是我想学的。可是换班以后，他还会等我一起放学吗？」")
            else:
                narration.append("许栀的抽屉半开着，一本笔记本露出一角。你可以翻看它。")
        elif action == "read_class_form" and classroom:
            event_id = "class_form"
            facts["class_form_read"] = facts["player_knows_class_change"] = True
            state["prop_view"] = "prop_class_form"
            narration.append("分班意向表｜姓名：许栀｜意向：申请理科重点班｜状态：意向登记，尚未确认。")
        elif action == "talk_to_teacher":
            state["prop_view"] = "teacher_gojo"
            state["teacher_active"] = True
            if not facts.get("teacher_consulted"):
                event_id = "teacher"
            facts["teacher_consulted"] = facts["player_knows_class_change"] = True
            if teacher_followup:
                recent = self.db.recent_turns(state["game_id"], limit=6, branch_id=state["branch_id"],
                                              character_id="teacher")
                teacher_memories = memory_store.recall(
                    self.db, state["game_id"], text, k=3, branch_id=state["branch_id"], character_id="teacher"
                )
                teacher_dialogue = director_llm.teacher_reply(
                    text, [("老师：" if turn["role"] == "teacher" else "学生：") + turn["text"][:180]
                           for turn in recent],
                    profile=self.content.characters["teacher"],
                    memories=[item["content"][:180] for item in teacher_memories],
                )
            else:
                teacher_dialogue = director_llm.TEACHER_OPENING
        elif action == "give_space":
            event_id = "give_space"
            narration.append("你退开一点，给许栀让出位置。她放松了些，自己把书包整理好。")
            rewards = state.setdefault("affection_rewards", [])
            if "give_space" not in rewards:
                rewards.append("give_space")
                state["relationship"]["affection"] = affection.limit_turn(score, 4)
                reward_reasons.append("主动给她留出空间")
        elif action == "leave_scene":
            narration.append("你收好东西，准备离开。")
        elif not classroom and action in ("read_notebook", "read_class_form", "discover_notebook"):
            narration.append("你已经到了校门口，桌子和抽屉都留在教室里。")
        text_from_director = plan.get("narration")
        if isinstance(text_from_director, str) and text_from_director.strip() and (
            action == "other"
        ):
            narration.insert(0, text_from_director.strip()[:240])
        if not narration and not teacher_dialogue:
            narration.append("你观察了一会儿，没有新的发现。")
        if event_id:
            events.append({"event_id": event_id, "kind": "exploration", "status": "resolved",
                           "payload": {"action": action}})

        base_version = state["state_version"]
        action_scene = state["scene"]
        state["last_step"] = {"mode": "teacher" if teacher_followup else "action", "text": text, "previous_version": base_version,
                              "affection_before": score, "affection_after": state["relationship"]["affection"],
                              "reasons": reward_reasons, "disclosure": action if state["prop_view"] else None}
        state["turn_index"] += 1
        moved = self._exploration_step(state, narration, events, leave=action == "leave_scene")
        if moved or state["scene_steps"] >= 10:
            state["teacher_active"] = False
        goal_rules.record_goal_progress(state, self.content)
        thread_rules.sync(state)
        ending = None
        if state["scene"] == "school_gate" and state["scene_steps"] >= 10:
            ending_rules.resolve(state, self.content)
            ending = ending_rules.ending_block(state, self.content)
        else:
            if moved and state["active_storylet"]:
                active = self.content.storylets.get(state["active_storylet"])
                if active is not None and state["scene"] not in active.allowed_scenes:
                    scheduler.clear_active(state)
            scheduler.plan_next(
                state, self.content.storylets, "advance" if moved else "turn",
                chooser=lambda st, el: director_llm.choose(st, el, self.content, self.db, state["game_id"], why="action"),
            )
        state["state_version"] += 1
        presentation = self._presentation(state)
        if state["prop_view"]:
            presentation["prop_scene"] = action_scene
            state["prop_scene"] = action_scene
        response = {
            "game_id": state["game_id"], "request_id": request_id,
            "state_version": state["state_version"], "speaker": "teacher" if teacher_dialogue else "narrator",
            "dialogue": teacher_dialogue,
            "narration": narration, "presentation": presentation,
            "state": self._public_state(state), "turn": self._turn_view(state),
            "can_advance": ending is None, "ending": ending,
            "suggestions": suggestion_rules.suggestions(state, self.content.storylets.get(state["active_storylet"])),
        }
        game_id = state["game_id"]
        branch = state["branch_id"]
        version = state["state_version"]
        index = state["turn_index"]

        def write_context(conn):
            self.db.add_turn(game_id, index, "player", text, state["last_step"], branch_id=branch,
                             state_version=version, connection=conn)
            for line in narration:
                self.db.add_turn(game_id, index, "narration", line, branch_id=branch,
                                 state_version=version, connection=conn)
            if teacher_dialogue:
                self.db.add_turn(game_id, index, "teacher", teacher_dialogue, branch_id=branch,
                                 state_version=version, connection=conn)
            for event in events:
                self.db.add_event(game_id, event["event_id"], event["kind"], event["status"],
                                  event["payload"], version, branch_id=branch, connection=conn)
            if teacher_followup and any(word in text for word in ("成绩", "学习", "作业", "考试", "复习", "分班", "换班")):
                memory_store.remember(self.db, game_id, "conversation", f"学生向我问过：{text[:120]}",
                                      importance=4, turn_index=index, source_event_id=f"teacher_turn:{version}",
                                      tags=["learning", "class_change"], branch_id=branch, character_id="teacher",
                                      source="direct_dialogue", state_version=version, connection=conn)
            if action == "give_space" and reward_reasons:
                memory_store.remember(self.db, game_id, "impression", "玩家主动退开，给我留了整理书包的空间。",
                                      importance=4, turn_index=index, source_event_id=f"action:{version}",
                                      tags=["respect", "care"], branch_id=branch, character_id="xuzhi",
                                      source="observed_action", state_version=version, emotion="relieved", connection=conn)

        if not self.db.save_state_cas(state, base_version, request_id, "interact", response, write_context):
            latest = self.db.load_state(game_id) or state
            raise VersionConflict(latest["state_version"], latest)
        if ending:
            try:
                records.save(self.db, state, self.content, ending)
            except (OSError, ValueError):
                pass
        return response

    def timeline(self, game_id, branch_id):
        with self.db.read() as conn:
            row = conn.execute(
                "SELECT MAX(version) FROM state_snapshots WHERE game_id=? AND branch_id=?", (game_id, branch_id)
            ).fetchone()
        version = row[0]
        if version is None:
            raise GameNotFound(game_id)
        steps = []
        while version is not None:
            state = self.db.load_snapshot(game_id, version)
            if not state:
                break
            step = state.get("last_step")
            steps.append({"version": version, "index": state["turn_index"],
                          "scene": state["scene"], "remaining": self._turn_view(state)["scene_remaining"],
                          **({"mode": step["mode"], "text": step["text"]} if step else {})})
            version = step.get("previous_version") if step else None
        return {"steps": list(reversed(steps))}

    # ---------------- 对外：推进/离场 ----------------

    def advance(
        self,
        game_id: str,
        request_id: str,
        intent: str = "continue",
        expected_state_version: int | None = None,
    ) -> dict[str, Any]:
        state = self.db.load_state(game_id)
        if state is None:
            raise GameNotFound(game_id)
        branch_id = state.get("branch_id", "main")
        cached = self.db.get_cached_response(game_id, request_id, branch_id)
        if cached is not None:
            return cached
        if state["ending_phase"] == "committed":
            raise EndingCommitted(state.get("ending_id"))
        if expected_state_version is not None and expected_state_version != state["state_version"]:
            raise VersionConflict(state["state_version"], state)

        base_version = state["state_version"]
        if state.get("exploration"):
            return self._explore(state, "离开当前场景", request_id)

        narration: list[str] = []
        changes: list[dict[str, Any]] = []
        events: list[dict[str, Any]] = []

        if state["scene"] == "classroom" or intent == "leave_classroom":
            if state["scene"] != "school_gate":
                state["scene"] = "school_gate"
                narration.append("你们收好各自的东西，一前一后下了楼。校门口的路灯刚亮。")
                changes.append({"path": "scene", "before": "classroom", "after": "school_gate",
                                "reason": "player_advance"})

        activation = None
        if config.STORYLETS_ENABLED:
            activation = scheduler.try_activate(state, self.content.storylets)
        planning_status = "not_required"
        if activation is not None:
            narration.extend(activation.exposition)
            narration.append(activation.cue)
            changes.append({"path": "active_storylet", "before": None,
                            "after": activation.storylet.id, "reason": f"activated:{activation.how}"})
            events.append({"event_id": activation.storylet.id, "kind": "storylet",
                           "status": "activated", "payload": {"how": activation.how}})
            planning_status = "activated"
        else:
            plan = scheduler.plan_next(
                state,
                self.content.storylets,
                "advance",
                chooser=lambda st, el: director_llm.choose(
                    st, el, self.content, self.db, game_id, why="advance"
                ),
            ) if config.STORYLETS_ENABLED else None
            if plan is not None:
                planning_status = plan.status
                self._record_director(game_id, plan.director, branch_id)
                if plan.status != "not_required":
                    events.append({
                        "event_id": plan.storylet_id or "no_event",
                        "kind": "director",
                        "status": plan.status,
                        "payload": {
                            "reason": plan.reason,
                            "choice": plan.storylet_id,
                            "source": getattr(plan.director, "source", "deterministic"),
                            "director_reason": getattr(plan.director, "reason", ""),
                            "based_on_version": state["state_version"],
                        },
                    })

        changes.extend(goal_rules.record_goal_progress(state, self.content))
        changes.extend(thread_rules.sync(state))
        if ending_rules.maybe_make_eligible(state):
            changes.append({"path": "ending_phase", "before": "none", "after": "eligible",
                            "reason": "finale_reachable"})

        state["npc"]["current_emotion"] = gs.derive_emotion(state)
        state["state_version"] = base_version + 1
        active = self.content.storylets.get(state["active_storylet"])
        response = {
            "game_id": game_id,
            "request_id": request_id,
            "state_version": state["state_version"],
            "narration": narration,
            "presentation": self._presentation(state),
            "active_event_id": state["active_storylet"],
            "can_advance": True,
            "planning_status": planning_status,
            "turn": self._turn_view(state),
            "state": self._public_state(state),
            "ending": None,
            "suggestions": suggestion_rules.suggestions(state, active),
        }
        response["presentation"]["event_title"] = active.title if active else None
        response["presentation"]["event_badge"] = active is not None

        def write_context(conn):
            self.db.add_turn(game_id, state["turn_index"], "narration",
                             "\n".join(narration) or "（你们站了一会儿。）", branch_id=branch_id,
                             state_version=state["state_version"], connection=conn)
            for ev in events:
                self.db.add_event(game_id, ev["event_id"], ev["kind"], ev["status"], ev["payload"],
                                  state["state_version"], branch_id=branch_id, connection=conn)

        if not self.db.save_state_cas(state, base_version, request_id, "advance", response, write_context):
            latest = self.db.load_state(game_id) or state
            raise VersionConflict(latest.get("state_version", -1), latest)
        return response

    # ---------------- 对外：读取 ----------------

    def get_state(self, game_id: str, include_internal: bool = False) -> dict[str, Any]:
        state = self.db.load_state(game_id)
        if state is None:
            raise GameNotFound(game_id)
        payload = {
            "game_id": game_id,
            "branch_id": state.get("branch_id", "main"),
            "authoritative": True,
            "state_version": state["state_version"],
        }
        if include_internal:
            payload["state"] = state
        else:
            payload["state"] = self._public_state(state)
        return payload

    def get_events(self, game_id: str) -> dict[str, Any]:
        state = self.db.load_state(game_id)
        if state is None:
            raise GameNotFound(game_id)
        branch = state.get("branch_id", "main")
        return {"game_id": game_id, "branch_id": branch,
                "events": self.db.list_events(game_id, branch_id=branch),
                "metrics": self.db.llm_metrics(game_id, branch_id=branch)}

    def get_metrics(self, game_id: str) -> dict[str, Any]:
        """M3 指标面板：分用途的调用数、延迟分位、token、失败原因 + 本局进度。"""
        state = self.db.load_state(game_id)
        if state is None:
            raise GameNotFound(game_id)
        stats = self.db.llm_stats(game_id, branch_id=state.get("branch_id", "main"))
        stats["session"] = {
            "branch_id": state.get("branch_id", "main"),
            "scene": state["scene"],
            "turn_index": state["turn_index"],
            "meaningful_turns": state["meaningful_turns"],
            "progress": gs.progress(state),
            "budget": state["budget"],
            "ending_phase": state["ending_phase"],
            "ending_id": state["ending_id"],
            "used_storylets": list(state.get("used_storylets") or []),
            "active_storylet": state["active_storylet"],
            "scheduled_storylet": state["scheduled_storylet"],
        }
        return stats

    def get_record(self, game_id: str, branch_id: str | None = None) -> dict[str, Any]:
        """读取本局记录；如果结局记录缺失，从当前状态与日志重建并补存。"""
        state = self.db.load_state(game_id)
        if state is None:
            raise GameNotFound(game_id)
        branch = branch_id or state.get("branch_id", "main")
        record = self.db.get_record(game_id, branch)
        if record is not None:
            return record
        if state["ending_phase"] != "committed":
            raise GameNotEnded(game_id)
        return records.save(self.db, state, self.content, None)

    def list_records(self, limit: int = 30) -> dict[str, Any]:
        return {"records": self.db.list_records(limit)}

    def restore(self, game_id: str, version: int) -> dict[str, Any]:
        """读档：把服务端快照恢复成**新的时间线分支**（历史不丢、未来不泄漏）。"""
        snapshot = self.db.load_snapshot(game_id, version)
        if snapshot is None:
            raise GameNotFound(f"{game_id}@v{version}")
        current = self.db.load_state(game_id)
        if current is None:
            raise GameNotFound(game_id)
        base_version = current["state_version"]

        from_branch = snapshot.get("branch_id", "main")
        new_branch = "b" + uuid.uuid4().hex[:6]
        snapshot["branch_id"] = new_branch
        snapshot["state_version"] = base_version + 1
        # 旧时间线的进行中/已排期事件与导演计划一律不带入新分支
        if not snapshot.get("exploration"):
            self._reset_legacy_events(snapshot)
        def write_context(conn):
            self.db.copy_branch_context(
                game_id, from_branch=from_branch, to_branch=new_branch,
                max_turn_index=int(snapshot.get("turn_index", 0)), max_state_version=version, connection=conn,
            )
            self.db.add_event(game_id, "restore", "system", "committed",
                              {"restored_version": version, "from_branch": from_branch},
                              snapshot["state_version"], branch_id=new_branch, connection=conn)

        if not self.db.save_state_cas(snapshot, base_version, write_context=write_context):
            latest = self.db.load_state(game_id) or snapshot
            raise VersionConflict(latest.get("state_version", -1), latest)
        return {"restored_from": version, "state_version": snapshot["state_version"],
                "branch_id": new_branch, "state": self._public_state(snapshot),
                "presentation": self._presentation(snapshot),
                "history": self.db.all_turns(game_id, new_branch),
                "suggestions": suggestion_rules.suggestions(snapshot, self.content.storylets.get(snapshot["active_storylet"])),
                "emotion": snapshot["npc"]["current_emotion"],
                "ending": ending_rules.ending_block(snapshot, self.content) if snapshot["ending_id"] else None}

    @staticmethod
    def _reset_legacy_events(snapshot):
        snapshot["active_storylet"] = None
        snapshot["storylet_stage"] = "none"
        snapshot["storylet_evidence"] = {}
        snapshot["storylet_turns"] = 0
        snapshot["storylet_started_turn"] = None
        snapshot["scheduled_storylet"] = None
        snapshot["scheduled_at_version"] = None
        snapshot["last_plan_turn"] = -1

    # ---------------- 内部 ----------------

    def _maybe_npc_initiative(self, state: dict[str, Any], reply: AgentReply, preferred_intent: str | None = None) -> dict[str, Any] | None:
        """把她的主动意图变成「排期」，不直接提交任何事实。"""
        intent = preferred_intent or getattr(reply, "npc_intent", None)
        if not intent or not config.STORYLETS_ENABLED:
            return None
        if state["active_storylet"] or state["scheduled_storylet"]:
            return None
        if state["ending_phase"] in ("prepared", "committed"):
            return None
        if int(state["turn_index"]) - int(state.get("last_npc_intent_turn", -10)) < 2:
            return None
        ok, _why = npc_intents.validate(state, intent)
        if not ok:
            return None

        state["last_npc_intent_turn"] = state["turn_index"]
        state["npc"]["last_intent"] = intent
        sid = npc_intents.storylet_for(intent)
        if sid and self.content.storylets.is_still_eligible(sid, state):
            state["scheduled_storylet"] = sid
            state["scheduled_at_version"] = state["state_version"]
            state["last_plan_turn"] = state["turn_index"]
            return {
                "event_id": sid,
                "kind": "npc",
                "status": "scheduled",
                "payload": {"intent": intent, "why": npc_intents.INTENTS[intent]["why"]},
            }
        return {"event_id": "npc_intent", "kind": "npc", "status": "noted",
                "payload": {"intent": intent}}

    def _record_llm(self, game_id: str, reply: AgentReply, branch_id: str = "main") -> None:
        """把这次角色调用的指标落库；mock 路径没有 model，直接跳过。"""
        if not reply.model:
            return
        self.db.add_llm_call(
            game_id=game_id,
            purpose="character",
            model=reply.model,
            latency_ms=reply.latency_ms,
            prompt_tokens=reply.prompt_tokens,
            completion_tokens=reply.completion_tokens,
            ok=reply.source == "llm",
            error=reply.error,
            branch_id=branch_id,
        )

    def _record_director(self, game_id: str, choice: Any, branch_id: str = "main") -> None:
        """记录导演调用指标（确定性打分不落库）。"""
        if choice is None or not getattr(choice, "model", ""):
            return
        self.db.add_llm_call(
            game_id=game_id,
            purpose="director",
            model=choice.model,
            latency_ms=choice.latency_ms,
            prompt_tokens=choice.prompt_tokens,
            completion_tokens=choice.completion_tokens,
            ok=getattr(choice, "source", "") == "llm",
            error=getattr(choice, "error", ""),
            branch_id=branch_id,
        )

    def _turn_view(self, state: dict[str, Any]) -> dict[str, Any]:
        return {
            "index": state["turn_index"],
            "meaningful_turns": state["meaningful_turns"],
            "progress": gs.progress(state),
            "budget": int(state["budget"]["max_meaningful_turns"]),
            "near_end": gs.near_end(state),
            "scene_remaining": max(0, 10 - state.get("scene_steps", 0)),
        }

    def _public_state(self, state: dict[str, Any]) -> dict[str, Any]:
        # goals 属于系统信息，默认不下发给玩家可见层
        return {
            "scene": state["scene"],
            "ending_phase": state["ending_phase"],
            "ending_id": state["ending_id"],
            "turn": self._turn_view(state),
            "can_advance": state["ending_phase"] != "committed",
            "goals": {},
            "meters": {"affection": state["relationship"]["affection"]}
            if state.get("exploration") else {},
        }

    def _presentation(self, state: dict[str, Any]) -> dict[str, Any]:
        emotion = state["npc"]["current_emotion"]
        return {
            "scene_id": state["scene"],
            "sprite_id": state.get("sprite_override") or gs.sprite_for(emotion),
            "prop_view": state.get("prop_view"),
            "prop_scene": state.get("prop_scene"),
            "teacher_active": state.get("teacher_active", False),
            "event_title": None,
            "event_badge": False,
        }

    def _interact_response(
        self,
        state: dict[str, Any],
        request_id: str,
        reply: AgentReply,
        analysis: meaningful_turn.Analysis,
        narration: list[str],
        changes: list[dict[str, Any]],
        planning_status: str,
        storylet: Any,
        ending_block: dict[str, Any] | None,
        notes: list[str],
    ) -> dict[str, Any]:
        presentation = self._presentation(state)
        if storylet is not None:
            presentation["event_title"] = storylet.title
            presentation["event_badge"] = True
        return {
            "game_id": state["game_id"],
            "request_id": request_id,
            "state_version": state["state_version"],
            "speaker": "xuzhi",
            "dialogue": reply.dialogue,
            "emotion": state["npc"]["current_emotion"],
            "narration": narration,
            "presentation": presentation,
            # 只下发玩家可感知的变化：内部数值与事实名不进玩家可见层
            "committed_changes": self._public_changes(changes, show_affection=bool(state.get("exploration"))),
            "active_event_id": state["active_storylet"],
            "can_advance": state["ending_phase"] != "committed",
            "planning_status": planning_status,
            "scheduled_event_id": state["scheduled_storylet"],
            "turn": self._turn_view(state),
            "state": self._public_state(state),
            "ending": ending_block,
            "suggestions": suggestion_rules.suggestions(state, storylet),
            "ui_hints": {
                "dialogue_source": reply.source,
                "meaningful": analysis.is_meaningful,
                "meaningful_reason": analysis.meaningful_reason,
                "mood_shift": self._mood_shift(changes),
                "notes": notes,
                "llm": {
                    "model": reply.model or None,
                    "latency_ms": reply.latency_ms,
                    "input_tokens": reply.prompt_tokens,
                    "output_tokens": reply.completion_tokens,
                },
            },
        }

    @staticmethod
    def _public_changes(changes: list[dict[str, Any]], show_affection: bool = False) -> list[dict[str, Any]]:
        allowed = {"scene", "ending_phase"}
        if show_affection:
            allowed.add("relationship.affection")
        return [c for c in changes if c.get("path") in allowed]

    @staticmethod
    def _mood_shift(changes: list[dict[str, Any]]) -> str | None:
        """把内部数值变化翻译成玩家可感知的定性描述，不暴露具体数值。"""
        net = 0
        for change in changes:
            path = str(change.get("path", ""))
            if not path.startswith("relationship."):
                continue
            try:
                net += int(change.get("after", 0)) - int(change.get("before", 0))
            except (TypeError, ValueError):
                continue
        if net >= 5:
            return "她的态度明显松动了一点"
        if net >= 2:
            return "气氛缓和了一些"
        if net <= -5:
            return "她明显收起了原本的松动"
        if net <= -2:
            return "她的语气冷了一点"
        return None

    def _persist_turn_logs(
        self,
        game_id: str,
        state: dict[str, Any],
        text: str,
        reply: AgentReply,
        analysis: meaningful_turn.Analysis,
        narration: list[str],
        events: list[dict[str, Any]],
        memories: list[dict[str, Any]],
        branch_id: str = "main",
        *, connection=None,
    ) -> None:
        idx = state["turn_index"]
        version = state["state_version"]
        self.db.add_turn(game_id, idx, "player", text, {
            "topics": sorted(analysis.topics),
            "meaningful": analysis.is_meaningful,
            "reason": analysis.meaningful_reason,
            **(state["last_step"] if state.get("exploration") else {}),
        }, branch_id=branch_id, state_version=version, connection=connection)
        for line in narration:
            self.db.add_turn(game_id, idx, "narration", line, branch_id=branch_id, state_version=version, connection=connection)
        self.db.add_turn(game_id, idx, "xuzhi", reply.dialogue, {
            "source": reply.source,
            "emotion": state["npc"]["current_emotion"],
        }, branch_id=branch_id, state_version=version, connection=connection)

        for ev in events:
            self.db.add_event(game_id, ev["event_id"], ev["kind"], ev["status"], ev["payload"],
                              version, branch_id=branch_id, connection=connection)

        important = set(analysis.actions) & {
            "promise", "explain_own_words", "express_romance", "control_autonomy", "support_autonomy", "apology",
        }
        if important:
            memories.append({
                "kind": "episode",
                "content": f"我听到玩家说：{analysis.normalized[:120]}（这是对方的表达）",
                "importance": 5,
                "source": "direct_dialogue",
                "tags": sorted(analysis.topics),
            })
        for mem in memories:
            memory_store.remember(
                self.db, game_id, mem["kind"], mem["content"],
                importance=int(mem.get("importance", 3)),
                turn_index=idx,
                source_event_id=mem.get("source_event_id") or f"turn:{version}",
                tags=list(mem.get("tags") or []),
                branch_id=branch_id,
                character_id="xuzhi", source=mem.get("source", "observed_event"),
                emotion=state["npc"]["current_emotion"], state_version=version, connection=connection,
            )
