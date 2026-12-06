## 《那天放学后》主流程
##
## 设计边界：
## - 客户端不判断剧情，只渲染后端返回的白名单 scene_id / sprite_id 与文本；
## - 一次玩家输入 = 一次 HTTP 请求 = 一次角色回复（无流式）；
## - 后端是唯一权威状态，存档只记录 game_id + state_version。

image bg classroom = "images/bg_classroom.png"
image bg school_gate = "images/bg_school_gate.png"
image bg corridor = "images/bg_corridor.png"
image bg library = "images/bg_library.png"
image bg shop = "images/bg_shop.png"
image xuzhi normal = "images/xuzhi_normal.png"
image xuzhi guarded = "images/xuzhi_guarded.png"
image xuzhi smile = "images/xuzhi_smile.png"
image xuzhi shy = "images/xuzhi_shy.png"
image xuzhi surprised = "images/xuzhi_surprised.png"
image xuzhi angry = "images/xuzhi_angry.png"
image xuzhi sad = "images/xuzhi_sad.png"
image teacher_gojo = "images/teacher_gojo.png"

transform sprite_pos:
    xalign 0.5
    yalign 1.0
    fit "scale-down"
    xysize (1280, 720)

# Old saves can point at a removed screen. Recover their server snapshot even
# when the saved Ren'Py statement can no longer be resumed.
define config.load_failed_label = "resume_saved_game"

default persistent.endings_seen = {}

default game_id = None
default branch_id = "main"
default teacher_active = False
default teacher_handoff = None
default scene_handoff = None
default teacher_day_transition = False
default input_focus = "dialogue"
default current_speaker = "xuzhi"
default prop_view = None
default prop_caption = ""
default prop_scene = None
default prop_pending = False
default diary_entries = []
default diary_count = 0
default diary_notice = ""
default pending_request = None
default state_version = 0
default turn_index = 0
default scene_id = "classroom"
default day = 1
default day_label = "第一天"
default sprite_id = "xuzhi_guarded"
default displayed_scene = None
default displayed_sprite = None
default pending_day_break = None
default pending_day_presentation = None
default pending_scene_opening = ""
default selfcheck_ending_id = "romance"
default current_event_title = None
default chat_log = []
default current_narration = []
default current_dialogue = ""
default panel_mode = "dialogue"
default input_text = ""
default action_text = ""
default input_caret_end = False
default suggestions = []
default action_suggestions = []
default used_suggestions = []
default log_expanded = False
default ending_data = None
default backend_ok = False
default backend_error = ""
default selfcheck_mode = False
default selfcheck_dual_input = False
default selfcheck_shot_name = "chat"


label splashscreen:
    if os.environ.get("ATB_SELFCHECK"):
        jump selfcheck
    return


label selfcheck:
    $ selfcheck_mode = True
    $ atb_selfcheck_reset()
    $ atb_selfcheck_note("boot=%s" % atb_boot())
    $ atb_selfcheck_note("bg_images=%s" % ",".join(sorted(i for i in renpy.list_images() if i.startswith("bg "))))
    $ _err = atb_start()
    $ atb_selfcheck_note("start_err=%r" % (_err,))
    if _err is None:
        $ atb_selfcheck_note("game_id=%s" % game_id)
        $ atb_render_scene(transition=False)
        $ selfcheck_shot_name = "chat_start"
        $ _res_start = renpy.call_screen("chat_ui")
        $ atb_selfcheck_note("start_screen_ok res=%r" % (_res_start,))
        $ _err = atb_send("你最近是不是在躲我？")
        $ atb_selfcheck_note("send_err=%r turn=%d version=%d" % (_err, turn_index, state_version))
        $ panel_mode = "dialogue"
        $ _sug_before = len(atb_visible_suggestions())
        $ atb_mark_suggestion_used(suggestions[0]["text"]) if suggestions else None
        $ atb_selfcheck_note("suggestions_filtered %d->%d" % (_sug_before, len(atb_visible_suggestions())))
        $ atb_fill_suggestion("测试建议文本，光标应该在最后面。")
        $ atb_render_scene(transition=False)
        $ selfcheck_shot_name = "chat_dialogue"
        $ _res = renpy.call_screen("chat_ui")
        $ atb_selfcheck_note("screen_ok res=%r" % (_res,))
        $ _err = atb_advance()
        $ atb_selfcheck_note("advance_err=%r scene=%s sprite=%s" % (_err, scene_id, sprite_id))
        $ _err = atb_advance()
        $ atb_selfcheck_note("advance2_err=%r pending_day_break=%r" % (_err, pending_day_break))
    $ atb_selfcheck_note("chat_log=%d suggestions=%d" % (len(chat_log), len(suggestions)))
    $ atb_render_scene(transition=False)
    $ selfcheck_shot_name = "chat"
    $ log_expanded = False
    $ _res = renpy.call_screen("chat_ui")
    $ atb_selfcheck_note("screen2_ok res=%r" % (_res,))
    $ selfcheck_shot_name = "chat_log"
    $ log_expanded = True
    $ _res_log = renpy.call_screen("chat_ui")
    $ atb_selfcheck_note("log_screen_ok res=%r" % (_res_log,))
    $ log_expanded = False
    python:
        for _sid in ("corridor", "library", "shop"):
            scene_id = _sid
            day = 1
            day_label = "第一天"
            displayed_scene = None
            atb_render_scene(transition=False)
            selfcheck_shot_name = "scene_" + _sid
            renpy.call_screen("chat_ui")
    $ atb_selfcheck_note("scene_tour_ok")
    $ atb_apply_presentation({"day": 2, "day_label": "第二天", "scene_id": "classroom", "sprite_id": "xuzhi_normal"})
    $ atb_selfcheck_note("day_deferred day=%s scene=%s pending=%r" % (day, scene_id, pending_day_break))
    $ atb_commit_presentation(pending_day_presentation)
    $ pending_day_presentation = None
    $ atb_selfcheck_note("day_committed day=%s scene=%s" % (day, scene_id))
    $ pending_day_break = None
    $ atb_selfcheck_note("day_transition_apply_ok")
    $ atb_render_scene(transition=False)
    $ atb_selfcheck_note("day_opening=%s" % pending_scene_opening)
    $ _res_day = renpy.call_screen("day_break", day_label="第二天")
    $ atb_selfcheck_note("day_break_ok res=%r" % (_res_day,))
    $ atb_selfcheck_note("ending_begin")
    python:
        import json
        with open(os.path.join(config.gamedir, "..", "content", "endings.json"), encoding="utf-8") as _f:
            _all_endings = json.load(_f)["endings"]
        for _eid in ("romance", "friends", "missed"):
            selfcheck_ending_id = _eid
            _ending_res = renpy.call_screen("ending_view", _all_endings[_eid])
            atb_selfcheck_note("ending_%s_ok res=%r" % (_eid, _ending_res))
    call selfcheck_integration
    call selfcheck_inputs
    call selfcheck_suggestion_layout
    call selfcheck_campus_travel
    $ selfcheck_mode = False
    $ atb_selfcheck_note("done")
    $ renpy.quit()


label selfcheck_integration:
    python:
        assert atb_start() is None, "integrated start"
        _real_http = atb_http

        def _lose_reply(path, payload=None, timeout=45):
            reply, error = _real_http(path, payload, timeout)
            assert error is None
            return None, "selfcheck lost reply"

        try:
            atb_http = _lose_reply
            assert atb_send("搜一搜教室的抽屉", "action") == "selfcheck lost reply"
            assert pending_request and turn_index == 0
        finally:
            atb_http = _real_http
        assert atb_retry() is None and turn_index == 1 and not pending_request
        assert sum(row["who"] == "action" for row in chat_log) == 1
        atb_selfcheck_note("integration_retry_ok")
        assert atb_send("翻开笔记本", "action") is None
        assert prop_view == "prop_notebook" and prop_scene == "classroom"
        _saved_version = state_version
    call screen prop_detail(prop_view, prop_scene, prop_caption)
    $ prop_pending = False
    $ prop_view = prop_scene = None
    $ atb_selfcheck_note("integration_prop_ok")
    python:
        assert atb_send("找老师", "action") is None
        assert current_speaker == "teacher" and teacher_active and input_focus == "dialogue"
        assert atb_send("数学成绩怎么提高？") is None and current_speaker == "teacher"
        assert diary_count == 0
        atb_render_scene(transition=False)
        panel_mode = "dialogue"
        selfcheck_shot_name = "teacher"
    call screen chat_ui
    $ atb_selfcheck_note("integration_teacher_ok")
    $ _teacher_turn = turn_index
    $ assert atb_advance("find_xuzhi") is None and turn_index == _teacher_turn
    $ assert not teacher_active and input_focus == "dialogue"
    $ atb_fill_suggestion("我答应你周五在梧桐树下等你。")
    $ _key_result = renpy.call_screen("chat_ui", selfcheck_enter=True)
    python:
        assert _key_result == ("send", "我答应你周五在梧桐树下等你。")
        atb_selfcheck_note("integration_enter_ok")
        assert atb_send(_key_result[1]) is None
        assert current_speaker == "xuzhi" and not teacher_active
        atb_render_scene(transition=False)
        assert diary_count == 1 and diary_notice
        assert atb_refresh_diary() is None and "梧桐树" in diary_entries[0]["quote"]
    call screen diary_book(diary_entries)
    python:
        atb_selfcheck_note("integration_diary_ok")
        state_version = _saved_version
        assert atb_after_load() is None and branch_id != "main"
        assert diary_count == 0 and not diary_entries and not diary_notice
        assert not teacher_active and prop_view == "prop_notebook"
        assert all(row["who"] != "teacher" and "梧桐树" not in row["text"] for row in chat_log)
        prop_pending = False
        atb_selfcheck_note("integration_restore_ok")
        assert atb_send("离开教室", "action") is None and scene_id == "school_gate"
        assert atb_send("离开校门口", "action") is None
        assert pending_day_break == "第二天" and pending_scene_opening
    call screen day_break(pending_day_break)
    python:
        atb_commit_presentation(pending_day_presentation)
        pending_day_break = pending_day_presentation = None
        atb_set_turn([pending_scene_opening], "", "narrator")
        pending_scene_opening = ""
        assert day == 2 and scene_id == "classroom"
        atb_selfcheck_note("integration_day_two_ok")
        for _action_turn in range(22):
            if ending_data:
                break
            if scene_handoff:
                assert atb_advance("continue_scene") is None
            assert atb_send("观察四周", "action") is None
        assert ending_data and turn_index == 22 and scene_id == "school_gate"
        selfcheck_ending_id = ending_data["id"]
    call screen ending_view(ending_data)
    $ atb_selfcheck_note("integration_ending_ok id=%s turn=%s" % (ending_data["id"], turn_index))
    python:
        assert atb_start() is None
        assert atb_advance() is None and atb_advance() is None
        atb_commit_presentation(pending_day_presentation)
        pending_day_break = pending_day_presentation = None
        assert day == 2 and scene_id == "classroom"
        for _action_turn in range(16):
            assert atb_send("观察四周", "action") is None
        assert atb_send("找老师", "action") is None and turn_index == 17
        assert atb_send("成绩怎么提高？", "teacher") is None and turn_index == 18
        assert teacher_handoff and scene_id == "classroom" and current_speaker == "teacher"
        assert atb_sync() is None and teacher_handoff and scene_id == "classroom"
        atb_render_scene(transition=False)
    $ _handoff_result = renpy.call_screen("chat_ui", selfcheck_enter=True)
    python:
        assert _handoff_result == ("find_xuzhi", None)
        assert atb_advance("find_xuzhi") is None and turn_index == 18
        assert not teacher_handoff and not current_dialogue
        assert scene_id == "school_gate" and input_focus == "dialogue"
        atb_selfcheck_note("integration_teacher_handoff_ok")
    return


label selfcheck_inputs:
    $ assert atb_start() is None
    $ atb_render_scene(transition=False)
    $ panel_mode = "dialogue"
    $ selfcheck_dual_input = True
    $ input_text = "我只是想和你说说话。"
    $ _empty_result = renpy.call_screen("chat_ui", selfcheck_enter=True, selfcheck_focus="action")
    $ assert _empty_result == ("key_timeout", None)
    $ action_text = "观察四周"
    $ _action_result = renpy.call_screen("chat_ui", selfcheck_enter=True)
    $ assert _action_result == ("action", "观察四周")
    $ assert atb_send(_action_result[1], "action") is None
    $ assert not action_text and input_text == "我只是想和你说说话。"
    $ panel_mode = "dialogue"
    $ action_text = "去图书馆"
    $ _dialogue_result = renpy.call_screen("chat_ui", selfcheck_enter=True, selfcheck_focus="chat")
    $ assert _dialogue_result == ("send", "我只是想和你说说话。")
    $ assert atb_send(_dialogue_result[1]) is None
    $ assert not input_text and action_text == "去图书馆"
    $ selfcheck_dual_input = False
    $ atb_selfcheck_note("integration_dual_inputs_ok")
    return


label selfcheck_suggestion_layout:
    $ assert atb_start() is None
    $ atb_render_scene(transition=False)
    $ atb_set_turn([], "你怎么还在？")
    $ input_text = "没发出去的对白"
    $ _short_layout = renpy.call_screen("chat_ui", selfcheck_layout="short")
    $ assert _short_layout == "layout_ok"
    $ atb_set_turn([], ("等一下，那件事我想了很久。后来每次走到教室门口，我都想问你那天为什么没有跟我说话。" * 5)[:180])
    $ _long_layout = renpy.call_screen("chat_ui", selfcheck_layout="long")
    $ assert _long_layout == "layout_ok"
    $ atb_selfcheck_note("integration_suggestion_layout_ok")
    return


label selfcheck_campus_travel:
    python:
        assert atb_start() is None
        assert atb_send("去走廊", "action") is None and scene_id == "corridor"
        assert atb_send("去图书馆", "action") is None and scene_id == "library"
        assert atb_send("回教室", "action") is None and scene_id == "classroom"
        assert atb_send("观察四周", "action") is None and scene_id == "classroom"
        assert atb_send("作业写完了吗？", "xuzhi") is None
        if not scene_handoff:
            # A storylet can hold the classroom briefly before the time advance.
            for _campus_turn in range(4):
                assert atb_send("观察四周", "action") is None
                if scene_handoff:
                    break
        assert scene_handoff and scene_id == "classroom"
        _before_scene_ack = turn_index
        assert atb_sync() is None and scene_handoff and scene_id == "classroom"
        panel_mode = "dialogue"
        atb_render_scene(transition=False)
    $ _scene_ack = renpy.call_screen("chat_ui", selfcheck_enter=True)
    $ assert _scene_ack == ("continue_scene", None)
    $ assert atb_advance("continue_scene") is None
    $ assert not scene_handoff and scene_id == "school_gate" and turn_index == _before_scene_ack
    $ atb_selfcheck_note("integration_campus_travel_ok")
    return


label start:
    $ quick_menu = False
    $ chat_log = []
    $ input_text = action_text = ""
    $ suggestions = []
    $ log_expanded = False
    $ ending_data = None
    $ pending_day_break = None
    $ pending_day_presentation = None
    $ pending_scene_opening = ""
    $ displayed_scene = None
    $ displayed_sprite = None
    $ game_id = None
    $ state_version = 0
    $ turn_index = 0
    $ current_event_title = None

    call boot_backend

    $ _err = atb_start()
    if _err is not None:
        call screen backend_down(_err)
        $ _err = atb_start()
        if _err is not None:
            return

    jump chat_loop


label boot_backend:
    while not atb_boot():
        call screen backend_down(backend_error)
    return


label chat_loop:
    if teacher_day_transition:
        $ teacher_day_transition = False
        call screen day_break(pending_day_break)
        $ atb_commit_presentation(pending_day_presentation)
        $ pending_day_break = pending_day_presentation = None
        $ atb_render_scene(transition=False)
    $ atb_render_scene()
    if prop_pending and prop_view:
        call screen prop_detail(prop_view, prop_scene, prop_caption)
        $ prop_pending = False
        $ prop_view = prop_scene = None
    $ _res = renpy.call_screen("chat_ui")

    if _res is None:
        return

    if _res[0] == "quit":
        if renpy.confirm("结束本局并回到标题？"):
            $ quick_menu = True
            return
        jump chat_loop

    if _res[0] == "diary":
        $ _diary_err = atb_refresh_diary()
        call screen diary_book(diary_entries, _diary_err)
        jump chat_loop

    # 上一轮的告别留在原背景，继续阅读才播放跨天过场。
    if _res[0] == "day_transition" and pending_day_break:
        $ _day_break_label = pending_day_break
        $ pending_day_break = None
        call screen day_break(_day_break_label)
        $ atb_commit_presentation(pending_day_presentation)
        $ pending_day_presentation = None
        $ atb_render_scene(transition=False)

    if _res[0] == "day_transition":
        if pending_scene_opening:
            $ atb_set_turn([pending_scene_opening], "")
            $ pending_scene_opening = ""
        jump chat_loop

    if _res[0] == "advance":
        $ _err = atb_advance()
    elif _res[0] == "action":
        $ _err = atb_send(_res[1], "action")
    elif _res[0] in ("find_xuzhi", "continue_scene"):
        $ _err = atb_advance(_res[0])
    elif _res[0] == "retry":
        $ _err = atb_retry()
    else:
        $ _err = atb_send(_res[1])

    if _err is not None:
        $ atb_log_error(_err)

    if ending_data is not None:
        jump ending_scene

    jump chat_loop


label ending_scene:
    $ renpy.hide_screen("chat_ui")
    $ _ending = ending_data

    scene bg school_gate with fade
    show xuzhi smile at sprite_pos with dissolve

    call screen ending_view(_ending)

    $ persistent.endings_seen = dict(persistent.endings_seen or {})
    $ persistent.endings_seen[_ending["id"]] = True
    $ quick_menu = True
    return


label after_load:
    jump resume_saved_game


label resume_saved_game:
    $ _load_status = atb_after_load()
    if _load_status == "offline":
        call screen backend_down("读取存档需要后端在线才能继续。")
        $ renpy.full_restart()
    elif _load_status == "no_game":
        $ renpy.notify("这个存档里没有可用的对局，请重新开始。")
        $ renpy.full_restart()
    # Re-enter at a stable label even if the saved interaction belonged to an older screen.
    $ renpy.set_return_stack([])
    if ending_data is not None:
        jump ending_scene
    jump chat_loop
