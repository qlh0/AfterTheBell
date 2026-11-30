## 《那天放学后》主流程
##
## 设计边界：
## - 客户端不判断剧情，只渲染后端返回的白名单 scene_id / sprite_id 与文本；
## - 一次玩家输入 = 一次 HTTP 请求 = 一次角色回复（无流式）；
## - 后端是唯一权威状态，存档只记录 game_id + state_version。

image bg classroom = "images/bg_classroom.png"
image bg school_gate = "images/bg_school_gate.png"
image xuzhi normal = "images/xuzhi_normal.png"
image xuzhi guarded = "images/xuzhi_guarded.png"
image xuzhi smile = "images/xuzhi_smile.png"
image xuzhi sad = "images/xuzhi_sad.png"
image xuzhi angry = "images/xuzhi_angry.png"
image teacher gojo = "images/teacher_gojo.png"
image bg prop_notebook = "images/prop_notebook.png"
image bg prop_class_form = "images/prop_class_form.png"

transform sprite_pos:
    xalign 0.5
    yalign 1.0

default persistent.endings_seen = {}

default game_id = None
default state_version = 0
default turn_index = 0
default scene_id = "classroom"
default sprite_id = "xuzhi_guarded"
default displayed_scene = None
default displayed_sprite = None
default current_event_title = None
default chat_log = []
default current_narration = []
default current_dialogue = ""
default panel_mode = "dialogue"
default input_text = ""
default action_text = ""
default action_focus = False
default prop_view = None
default teacher_active = False
default current_speaker = "xuzhi"
default prop_scene = None
default branch_id = "main"
default relationship = {}
default relationship_delta = {}
default scene_remaining = 10
default current_emotion = "guarded"
default persistent.last_atb_game = None
default pending_ending = None
default suggestions = []
default used_suggestions = []
default log_expanded = False
default ending_data = None
default backend_ok = False
default backend_error = ""
default selfcheck_mode = False
default selfcheck_shot_name = "chat"


label splashscreen:
    if os.environ.get("ATB_SELFCHECK"):
        jump selfcheck
    return


label selfcheck:
    $ selfcheck_mode = True
    $ atb_selfcheck_reset()
    $ atb_selfcheck_note("boot=%s" % atb_boot())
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
        $ atb_render_scene(transition=False)
        $ selfcheck_shot_name = "chat_dialogue"
        $ _res = renpy.call_screen("chat_ui")
        $ atb_selfcheck_note("screen_ok res=%r" % (_res,))
        $ _err = atb_send("找老师问问许栀的分班", "action")
        $ atb_selfcheck_note("teacher_err=%r prop=%s remaining=%d" % (_err, prop_view, scene_remaining))
        $ atb_render_scene(transition=False)
        $ selfcheck_shot_name = "teacher_classroom"
        $ _teacher_check = renpy.call_screen("chat_ui")
        $ _err = atb_send("翻开笔记本", "action")
        $ atb_selfcheck_note("notebook_err=%r prop=%s remaining=%d" % (_err, prop_view, scene_remaining))
        $ atb_render_scene(transition=False)
        $ selfcheck_shot_name = "notebook"
        $ _notebook_check = renpy.call_screen("chat_ui")
        $ _err = atb_advance()
        $ atb_selfcheck_note("advance_err=%r scene=%s sprite=%s" % (_err, scene_id, sprite_id))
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
    $ _demo_ending = {"id": "romance", "title": "测试结局", "subtitle": "SELF CHECK",
                      "epilogue": ["第一行测试文本。", "第二行测试文本。"], "closing_line": "——测试用结尾。"}
    $ atb_selfcheck_note("ending_begin")
    $ _ending_res = renpy.call_screen("ending_view", _demo_ending)
    $ atb_selfcheck_note("ending_screen_ok res=%r" % (_ending_res,))
    $ selfcheck_mode = False
    $ atb_selfcheck_note("done")
    $ renpy.quit()


label start:
    $ quick_menu = False
    $ chat_log = []
    $ input_text = ""
    $ action_text = ""
    $ action_focus = False
    $ suggestions = []
    $ log_expanded = False
    $ ending_data = None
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
    $ atb_render_scene()
    if pending_ending is not None and panel_mode != "narration" and current_speaker != "teacher":
        $ ending_data = pending_ending
        $ pending_ending = None
        jump ending_scene
    $ _res = renpy.call_screen("chat_ui")

    if _res is None:
        return

    if _res[0] == "quit":
        if renpy.confirm("结束本局并回到标题？"):
            $ quick_menu = True
            return
        jump chat_loop

    if _res[0] == "leave_teacher":
        $ teacher_active = False
        $ prop_view = None
        $ current_speaker = "xuzhi"
        $ current_dialogue = ""
        jump chat_loop

    if _res[0] == "view_done":
        $ panel_mode = "dialogue"
        $ prop_view = None
        jump chat_loop

    if _res[0] == "action":
        $ _err = atb_send(_res[1], "action")
        if _err is None:
            $ action_text = ""
    elif _res[0] == "advance":
        $ _err = atb_advance()
    else:
        $ _err = atb_send(_res[1])
        if _err is None:
            $ input_text = ""

    if _err is not None:
        $ atb_log_error(_err)

    if ending_data is not None:
        jump ending_scene

    jump chat_loop


label last_atb_timeline:
    $ _last = persistent.last_atb_game
    if not _last:
        $ renpy.notify("还没有可回放的对局。")
        return
    call boot_backend
    $ _timeline, _err = atb_http("/game/%s/timeline?branch_id=%s" % (_last[0], _last[1]), timeout=15)
    if _err:
        $ renpy.notify(_err)
        return
    call screen atb_timeline(_timeline["steps"])
    if _return is None:
        return
    $ game_id = _last[0]
    $ _err = atb_restore_version(_return)
    if _err:
        $ renpy.notify(_err)
        return
    jump chat_loop


label ending_scene:
    $ renpy.hide_screen("chat_ui")
    $ _ending = ending_data

    scene bg school_gate with fade
    if _ending["id"] == "romance":
        show xuzhi smile at sprite_pos with dissolve
    elif _ending["id"] == "friends":
        show xuzhi normal at sprite_pos with dissolve
    else:
        show xuzhi sad at sprite_pos with dissolve

    call screen ending_view(_ending)

    $ persistent.endings_seen = dict(persistent.endings_seen or {})
    $ persistent.endings_seen[_ending["id"]] = True
    $ quick_menu = True
    return


label after_load:
    $ _load_status = atb_after_load()

    if _load_status == "offline":
        call screen backend_down("读取存档需要后端在线才能继续。")
    elif _load_status == "no_game":
        $ renpy.notify("这个存档里没有对局信息，请重新开始。")
    elif _load_status:
        $ renpy.notify("存档与服务器状态已对齐。")

    return
