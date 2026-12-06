## 与后端通信的唯一出口。
## 所有网络调用都集中在这里：Ren'Py 其它脚本不直接碰 HTTP。
## 首版使用普通 HTTP/JSON（renpy.fetch），一次请求拿完整结果，不做流式。

init -10 python:
    import os
    import uuid

    ATB_API_BASE = os.environ.get("ATB_API_URL", "http://127.0.0.1:8756")
    ATB_SCENES = ("classroom", "school_gate", "corridor", "library", "shop")
    ATB_SPRITES = (
        "xuzhi_normal", "xuzhi_guarded", "xuzhi_smile", "xuzhi_shy", "xuzhi_surprised",
        "xuzhi_angry", "xuzhi_sad", "teacher_gojo",
    )
    ATB_PROPS = ("prop_notebook", "prop_class_form")

    def atb_literal(value):
        return (value or "").replace("{", "{{").replace("[", "[[")

    def atb_image_valid(image_id, allowed):
        return image_id in allowed and renpy.loadable("images/%s.png" % image_id)

    def atb_new_request_id():
        return "req_" + uuid.uuid4().hex[:12]

    def atb_http(path, payload=None, timeout=45):
        """返回 (data, error)。任何失败都变成可展示的错误字符串，不抛异常。"""
        url = ATB_API_BASE + path
        try:
            if payload is None:
                data = renpy.fetch(url, method="GET", timeout=timeout, result="json")
            else:
                data = renpy.fetch(url, method="POST", json=payload, timeout=timeout, result="json")
        except Exception as e:
            code = getattr(e, "status_code", None)
            if code in (404, 409, 422):
                return None, "%s: %s" % (code, e)
            return None, str(e)
        if isinstance(data, dict) and data.get("error"):
            return None, str(data.get("detail") or data["error"])
        return data, None

    def atb_boot():
        """启动时探活：后端没起来就给出明确提示，而不是白屏等超时。"""
        data, err = atb_http("/health", timeout=6)
        if err:
            store.backend_ok = False
            store.backend_error = err
            return False
        store.backend_ok = True
        store.backend_error = ""
        return True

    def atb_commit_presentation(presentation):
        scene = presentation.get("scene_id")
        store.scene_id = scene if scene in ATB_SCENES else "classroom"
        store.day = int(presentation.get("day", 1) or 1)
        store.day_label = presentation.get("day_label", "第一天")
        sprite = presentation.get("sprite_id")
        store.sprite_id = sprite if atb_image_valid(sprite, ATB_SPRITES) else "xuzhi_guarded"
        store.current_event_title = presentation.get("event_title")
        store.teacher_active = bool(presentation.get("teacher_active"))
        store.action_suggestions = presentation.get("action_suggestions", [])
        prop = presentation.get("prop_view")
        prop_scene = presentation.get("prop_scene")
        if atb_image_valid(prop, ATB_PROPS) and prop_scene in ATB_SCENES:
            store.prop_view = prop
            store.prop_scene = prop_scene
            store.prop_caption = presentation.get("prop_caption") or ""
        else:
            store.prop_view = store.prop_scene = None
            store.prop_caption = ""

    def atb_apply_presentation(presentation, initial=False):
        new_day = int(presentation.get("day", 1) or 1)
        if new_day > int(store.day or 1) and not initial:
            # 先让玩家在当前场景读完这一轮（例如她的“明天见”），
            # 下一次操作前再黑屏转场，避免跨天回复出现在错误背景上。
            store.pending_day_presentation = dict(presentation)
            store.pending_day_break = presentation.get("day_label", "第二天")
            return
        atb_commit_presentation(presentation)

    def atb_render_scene(transition=True):
        """按后端给的白名单 scene/sprite 切换画面；不执行任何模型输出的代码。"""
        changed = False
        if store.displayed_scene != store.scene_id:
            renpy.scene()
            renpy.show("bg " + store.scene_id)
            store.displayed_scene = store.scene_id
            store.displayed_sprite = None
            changed = True
        sprite = store.sprite_id.replace("xuzhi_", "xuzhi ")
        if store.displayed_sprite != store.sprite_id:
            renpy.show(sprite, tag="atb_character", at_list=[sprite_pos])
            store.displayed_sprite = store.sprite_id
            changed = True
        if changed and transition:
            renpy.with_statement(Dissolve(0.25))

    def atb_append(who, text):
        store.chat_log.append({"who": who, "text": text})
        if len(store.chat_log) > 80:
            store.chat_log = store.chat_log[-80:]

    def atb_set_turn(narration, dialogue, speaker="xuzhi"):
        """底部面板分页：有旁白先只显示旁白，点「继续」才进入对话页。"""
        store.current_narration = list(narration or [])
        store.current_dialogue = dialogue or ""
        store.current_speaker = speaker if speaker in ("xuzhi", "teacher", "narrator") else "xuzhi"
        store.panel_mode = "narration" if store.current_narration else "dialogue"

    def atb_visible_suggestions():
        """已经点过/发过的建议不再出现；同一轮里相同文本只留一个。"""
        seen = set()
        out = []
        for sug in store.suggestions:
            text = (sug.get("text") or "").strip()
            if not text or text in store.used_suggestions or text in seen:
                continue
            seen.add(text)
            out.append(sug)
        return out

    def atb_mark_suggestion_used(text):
        text = (text or "").strip()
        if text and text not in store.used_suggestions:
            store.used_suggestions.append(text)
            if len(store.used_suggestions) > 100:
                store.used_suggestions = store.used_suggestions[-100:]

    def atb_fill_suggestion(text, kind="dialogue"):
        """填入对应的草稿，并在下一帧把光标移到末尾。"""
        if kind == "action":
            store.action_text = text
        else:
            store.input_text = text
            atb_mark_suggestion_used(text)
        store.input_focus = kind
        store.input_caret_end = True
        renpy.restart_interaction()

    def atb_apply_input_caret():
        if not store.input_caret_end:
            return
        store.input_caret_end = False
        screen = renpy.get_screen("chat_ui")
        widget_id = "action_input" if store.input_focus == "action" else "chat_input"
        widget = screen.widgets.get(widget_id) if screen is not None else None
        if widget is None or not hasattr(widget, "caret_pos"):
            return
        widget.caret_pos = len(widget.content)
        widget.old_caret_pos = widget.caret_pos
        widget.update_text(widget.content, widget.editable)
        renpy.restart_interaction()

    def atb_start():
        store.chat_log = []
        store.used_suggestions = []
        store.pending_request = None
        store.diary_entries = []
        store.diary_count = 0
        store.diary_notice = ""
        store.input_text = store.action_text = ""
        store.input_focus = "dialogue"
        store.input_caret_end = False
        store.teacher_active = False
        store.teacher_handoff = None
        store.scene_handoff = None
        store.teacher_day_transition = False
        store.prop_view = store.prop_scene = None
        store.prop_pending = False
        store.pending_day_break = store.pending_day_presentation = None
        store.pending_scene_opening = ""
        data, err = atb_http("/game/start", {}, timeout=15)
        if err:
            return err
        store.game_id = data["game_id"]
        store.branch_id = "main"
        store.state_version = data["state_version"]
        store.turn_index = (data.get("state") or {}).get("turn", {}).get("index", 0)
        store.ending_data = None
        for line in data.get("narration", []):
            atb_append("narrator", line)
        atb_append("xuzhi", data.get("dialogue", ""))
        atb_set_turn(data.get("narration", []), data.get("dialogue", ""))
        atb_apply_presentation(data["presentation"], initial=True)
        store.suggestions = data.get("suggestions", []) or []
        return None

    def atb_show_teacher_handoff():
        handoff = store.teacher_handoff
        atb_commit_presentation(handoff["presentation"])
        atb_set_turn([], handoff["dialogue"], "teacher")
        store.log_expanded = False

    def atb_show_scene_handoff():
        handoff = store.scene_handoff
        atb_commit_presentation(handoff["presentation"])
        atb_set_turn(handoff["narration"], handoff["dialogue"])
        store.log_expanded = False

    def atb_consume(data):
        store.state_version = data["state_version"]
        store.turn_index = data["turn"]["index"]
        for line in data.get("narration", []):
            atb_append("narrator", line)
        speaker = data.get("speaker", "xuzhi")
        opening = data.get("scene_opening") or ""
        if data.get("dialogue"):
            if opening and store.chat_log and store.chat_log[-1]["text"] == opening:
                store.chat_log.pop()
            atb_append(speaker, data["dialogue"])
            if opening:
                atb_append("narrator", opening)
        store.pending_scene_opening = opening
        atb_set_turn([line for line in data.get("narration", []) if line != opening], data.get("dialogue", ""), speaker)
        store.teacher_handoff = data.get("teacher_handoff")
        store.scene_handoff = data.get("scene_handoff")
        if store.teacher_handoff:
            atb_show_teacher_handoff()
        elif store.scene_handoff:
            atb_show_scene_handoff()
        else:
            atb_apply_presentation(data["presentation"])
        if speaker == "teacher" and store.teacher_active:
            store.input_focus = "dialogue"
        store.prop_pending = bool(store.prop_view)
        store.suggestions = data.get("suggestions", []) or []
        diary = data.get("diary") or {}
        store.diary_count = diary.get("count", store.diary_count)
        store.diary_notice = diary.get("banner", "")
        store.ending_data = data.get("ending")
        renpy.block_rollback()

    def atb_retry():
        pending = store.pending_request
        if not pending:
            return None
        endpoint, payload = pending
        renpy.show_screen("thinking_overlay")
        renpy.pause(0.05, hard=True)
        try:
            data, err = atb_http("/game/%s/%s" % (store.game_id, endpoint), payload, timeout=60)
        finally:
            renpy.hide_screen("thinking_overlay")
        if err:
            if err.startswith(("404:", "409:", "422:")):
                store.pending_request = None
            return err
        store.pending_request = None
        text = payload.get("text")
        if text:
            mode = payload["mode"]
            if mode == "action":
                store.action_text = ""
                atb_append("action", text)
            else:
                atb_mark_suggestion_used(text)
                store.input_text = ""
                atb_append("player", text)
        atb_consume(data)
        if payload.get("intent") == "find_xuzhi":
            store.teacher_day_transition = bool(store.pending_day_break)
            store.input_focus = "dialogue"
            store.input_caret_end = True
            atb_set_turn([], data.get("scene_opening", ""), "narrator")
            store.pending_scene_opening = ""
        elif payload.get("intent") == "continue_scene":
            atb_set_turn([], data.get("arrival", ""), "narrator")
        return None

    def atb_send(text, mode=None):
        text = (text or "").strip()
        if not text:
            return "empty_text"
        if store.pending_request:
            return "请先重试上一项操作。"
        if store.teacher_handoff or store.scene_handoff:
            return "请先点继续。"
        store.pending_request = ("interact", {
            "text": text,
            "mode": mode or ("teacher" if store.teacher_active else "xuzhi"),
            "request_id": atb_new_request_id(),
            "expected_state_version": store.state_version,
        })
        return atb_retry()

    def atb_advance(intent="continue"):
        if store.pending_request:
            return "请先重试上一项操作。"
        store.pending_request = ("advance", {
            "request_id": atb_new_request_id(),
            "expected_state_version": store.state_version,
            "intent": intent,
        })
        return atb_retry()

    def atb_refresh_diary():
        store.diary_entries = []
        data, err = atb_http("/game/%s/diary" % store.game_id, timeout=10)
        if err:
            return err
        if data.get("branch_id") != store.branch_id:
            return "时间线已变化，请同步后再打开便签本。"
        store.diary_entries = data.get("entries", [])
        store.diary_count = data.get("count", len(store.diary_entries))
        store.diary_notice = ""
        return None

    def atb_apply_authority(data):
        store.state_version = data["state_version"]
        store.branch_id = data.get("branch_id", "main")
        state = data.get("state") or {}
        store.turn_index = state.get("turn", {}).get("index", 0)
        store.pending_day_break = store.pending_day_presentation = None
        store.pending_scene_opening = ""
        store.teacher_handoff = data.get("teacher_handoff")
        store.scene_handoff = data.get("scene_handoff")
        store.teacher_day_transition = False
        store.pending_request = None
        store.input_text = store.action_text = ""
        store.input_focus = "dialogue"
        store.input_caret_end = False
        store.suggestions = data.get("suggestions", [])
        store.used_suggestions = []
        store.diary_count = data.get("diary_count", 0)
        store.diary_entries = []
        store.diary_notice = ""
        store.ending_data = data.get("ending")
        history = data.get("history", [])
        store.chat_log = []
        store.log_expanded = False
        for row in history:
            role = row["role"]
            who = "narrator" if role == "narration" else role
            if role == "player" and row.get("mode") == "action":
                who = "action"
            atb_append(who, row["text"])
        latest = store.chat_log[-1] if store.chat_log else None
        if latest and latest["who"] in ("xuzhi", "teacher"):
            atb_set_turn([], latest["text"], latest["who"])
        else:
            atb_set_turn([latest["text"]] if latest else [], "", "narrator")
        if store.teacher_handoff:
            atb_show_teacher_handoff()
        elif store.scene_handoff:
            atb_show_scene_handoff()
        else:
            atb_commit_presentation(data["presentation"])
        store.prop_pending = bool(store.prop_view)
        store.displayed_scene = store.displayed_sprite = None
        renpy.block_rollback()

    def atb_sync(preserve_drafts=False):
        data, err = atb_http("/game/%s/state?include_history=true" % store.game_id, timeout=10)
        if err is None:
            drafts = (store.input_text, store.action_text, store.input_focus)
            same_branch = data.get("branch_id", "main") == store.branch_id
            atb_apply_authority(data)
            if preserve_drafts and same_branch:
                store.input_text, store.action_text, store.input_focus = drafts
        return err

    def atb_log_error(err):
        if err.startswith("409:"):
            sync_error = atb_sync(preserve_drafts=True)
            renpy.notify("时间线已同步，请确认后再操作。" if sync_error is None else "同步失败，请稍后再试。")
        elif err.startswith("404:"):
            renpy.notify("找不到这一局的存档，请重新开始。")
        elif store.pending_request:
            renpy.notify("暂时无法确认结果，请重试上一步。")
        else:
            renpy.notify("操作失败：%s" % err)

    def atb_after_load():
        if not store.game_id:
            return "no_game"
        data, err = atb_http("/game/%s/state?include_history=true" % store.game_id, timeout=10)
        if err:
            store.backend_ok = False
            store.backend_error = err
            return "no_game" if err.startswith("404:") else "offline"
        remote = int(data["state_version"])
        if remote > int(store.state_version):
            data, err = atb_http("/game/%s/restore/%d" % (store.game_id, int(store.state_version)), {}, timeout=20)
            if err:
                store.backend_error = err
                return "no_game" if err.startswith("404:") else "offline"
        atb_apply_authority(data)
        return None

    def atb_selfcheck_layout(case):
        widgets = renpy.get_screen("chat_ui").widgets
        body_height = widgets["chat_body"].height
        atb_screenshot("chat_layout_" + case)
        if case == "short":
            assert 0 < body_height < 45, body_height
            atb_store_draft = store.input_text
            turn = store.turn_index
            renpy.run(widgets["action_input_hint_visit_library"].action)
            assert store.input_focus == "action" and store.action_text == "去图书馆"
            assert store.input_text == atb_store_draft and store.turn_index == turn
        else:
            assert 80 <= body_height <= 116, body_height
            atb_action_draft = store.action_text
            renpy.run(widgets["chat_input_hint_library"].action)
            assert store.input_focus == "dialogue" and "图书馆" in store.input_text
            assert store.action_text == atb_action_draft
        return "layout_ok"

    def atb_selfcheck_click_input(kind):
        widget = renpy.get_screen("chat_ui").widgets[kind + "_input_focus"]
        renpy.run(widget.action)

    def atb_selfcheck_enter():
        widgets = renpy.get_screen("chat_ui").widgets
        chat = widgets.get("chat_input")
        action = widgets.get("action_input")
        if store.teacher_handoff or store.scene_handoff:
            assert chat is None and action is None, "inputs are visible before the handoff"
            if store.current_dialogue and store.panel_mode == "dialogue":
                assert widgets["chat_body"].height == ATB_NARRATION_HEIGHT
            atb_screenshot("teacher_handoff" if store.teacher_handoff else "scene_handoff")
        else:
            active, inactive = (action, chat) if store.input_focus == "action" else (chat, action)
            assert active.editable and not inactive.editable, "only the focused field should accept input"
            if store.input_focus == "dialogue" and not store.selfcheck_dual_input:
                assert chat.caret_pos == len(chat.content), "input caret did not move to the end"
        pygame = renpy.pygame
        pygame.event.post(pygame.event.Event(
            pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, unicode="", repeat=False,
        ))

    def atb_screenshot(name):
        """开发自检用：把当前画面存到 game/ 下，便于核对 UI。"""
        try:
            renpy.screenshot(os.path.join(config.gamedir, "shot_%s.png" % name))
        except Exception:
            pass

    def atb_selfcheck_reset():
        for path in (os.path.join(config.gamedir, "selfcheck.txt"),):
            try:
                if os.path.exists(path):
                    os.remove(path)
            except Exception:
                pass

    def atb_selfcheck_note(line):
        """开发自检用：每步立刻落盘，卡住也能看出走到哪一步。"""
        for path in (os.path.join(config.gamedir, "selfcheck.txt"),):
            try:
                with open(path, "a", encoding="utf-8") as f:
                    f.write(str(line) + "\n")
                return True
            except Exception:
                continue
        print("ATB_SELFCHECK " + str(line))
        return False
