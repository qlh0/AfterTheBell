## 游戏内界面（M3）：
## 女主站在画面正中；底部是角色对白 / 旁白 / 建议回复 / 输入框；
## 右上角「聊天记录」按钮点开后，从右侧滑出一块记录面板，不遮挡女主。

define ATB_NARRATION_HEIGHT = 140

style chat_button is button:
    padding (10, 4)

style chat_button_text is button_text:
    size 17
    color "#dbe4f2"
    hover_color "#ffe0b5"
    insensitive_color "#5a6478"

style chip_button is button:
    background Solid("#192434")
    hover_background Solid("#24344a")
    padding (9, 3)

style chip_button_text is button_text:
    size 14
    color "#a9b8cd"
    hover_color "#ffe0b5"

style action_chip_button is chip_button:
    background Solid("#27312e")
    hover_background Solid("#35423c")

style action_chip_button_text is chip_button_text:
    color "#bcc9c2"

style log_button is button:
    background Solid("#0a0e16d8")
    hover_background Solid("#16202e")
    padding (12, 6)

style log_button_text is button_text:
    size 16
    color "#dbe4f2"
    hover_color "#ffe0b5"


screen chat_entry(item):
    $ who = item["who"]
    $ shown = atb_literal(item["text"])
    if who == "narrator":
        text shown size 19 color "#b3c0d2"
    else:
        $ names = {"xuzhi": "许栀", "teacher": "老师", "action": "你的行动", "player": "你"}
        $ name = names.get(who, "你")
        text ("{color=#f2c9a2}" + name + "{/color}  " + shown) size 19 color "#eaeff8"


screen chat_ui(selfcheck_enter=False, selfcheck_focus=None, selfcheck_layout=None):
    modal True
    zorder 50

    if store.input_caret_end:
        timer 0.01 action Function(atb_apply_input_caret)

    if selfcheck_layout and store.selfcheck_mode:
        timer 0.25 action Function(atb_selfcheck_layout, selfcheck_layout)
    elif selfcheck_enter and store.selfcheck_mode:
        if selfcheck_focus:
            timer 0.1 action Function(atb_selfcheck_click_input, selfcheck_focus)
        timer 0.3 action Function(atb_selfcheck_enter)
        timer 1.5 action Return(("key_timeout", None))
    elif store.selfcheck_mode:
        timer 0.8 action [Function(atb_screenshot, store.selfcheck_shot_name), Return(("quit", None))]

    if store.log_expanded and not (store.teacher_handoff or store.scene_handoff):
        ## ---------------- 右侧聊天记录抽屉（不遮女主） ----------------
        frame:
            background Solid("#0a0e16f2")
            xalign 1.0
            xoffset -12
            yoffset 58
            xsize 380
            ysize 650
            padding (18, 12)

            vbox:
                spacing 8
                hbox:
                    text "聊天记录" size 18 color "#f2c9a2"
                    text ("共 %d 条" % len(store.chat_log)) size 12 color "#6f7d94" yalign 0.6
                    null width 1
                    textbutton "收起" style "chat_button" action SetVariable("log_expanded", False)

                viewport:
                    ysize 578
                    mousewheel True
                    draggable True
                    yinitial 1.0
                    vbox:
                        spacing 10
                        for item in store.chat_log:
                            use chat_entry(item)

    else:
        frame:
            background Solid("#0a0e16f0")
            xfill True
            yfill False
            yalign 1.0
            padding (24, 14)

            vbox:
                spacing 8

                hbox:
                    spacing 10
                    if store.panel_mode == "narration" or (store.current_dialogue and store.current_speaker == "narrator"):
                        text "旁白" size 20 color "#b3c0d2" bold True
                    elif store.current_dialogue:
                        text ("老师" if store.current_speaker == "teacher" else "许栀") size 20 color "#f2c9a2" bold True
                    else:
                        text "放学后" size 20 color "#b3c0d2" bold True
                    if store.current_event_title:
                        text "- [current_event_title]" size 14 color "#93a1b8" yalign 0.5
                    null width 1
                    text store.day_label size 12 color "#8fa0b8" yalign 0.6
                    text "/" size 12 color "#5f6f86" yalign 0.6
                    text ("序章" if store.turn_index == 0 else "第%d回合" % store.turn_index):
                        size 12
                        color "#6f7d94"
                        yalign 0.6

                if store.panel_mode == "narration":
                    ## 旁白页：只显示旁白，不显示任何对话或输入框
                    viewport:
                        ysize ATB_NARRATION_HEIGHT
                        mousewheel True
                        draggable True
                        vbox:
                            spacing 10
                            for line in store.current_narration:
                                text atb_literal(line) size 21 color "#c7d3e3" xsize 1180

                else:
                    $ awaiting_transition = store.pending_day_break or store.teacher_handoff or store.scene_handoff
                    $ can_input = not (awaiting_transition or store.pending_request)
                    vbox:
                        spacing 12
                        if store.current_dialogue:
                            viewport:
                                id "chat_body"
                                yminimum (ATB_NARRATION_HEIGHT if awaiting_transition else 0)
                                ymaximum (ATB_NARRATION_HEIGHT if awaiting_transition else 116)
                                yfill False
                                mousewheel True
                                draggable True
                                text atb_literal(store.current_dialogue):
                                    size 20
                                    color "#eaeff8"
                                    xsize 1180

                        if can_input:
                            vbox:
                                spacing 14
                                use atb_input_row("dialogue", "对老师" if store.teacher_active else "对许栀", "input_text", "chat_input", "发送", "send", atb_visible_suggestions())
                                use atb_input_row("action", "行动", "action_text", "action_input", "执行", "action", store.action_suggestions)

                ## 底部动作条：推进时间 / 结束本局（或旁白页的继续）
                hbox:
                    spacing 8
                    if store.panel_mode == "narration":
                        textbutton "继续":
                            style "chat_button"
                            action If(store.scene_handoff and not store.current_dialogue,
                                      Return(("continue_scene", None)), SetVariable("panel_mode", "dialogue"))
                        null width 6
                        text "点「继续」进入对话" size 12 color "#6f7d94" yalign 0.6
                    elif store.pending_day_break:
                        textbutton "继续" style "chat_button" action Return(("day_transition", None))
                    elif store.pending_request:
                        textbutton "重试上一步" style "chat_button" action Return(("retry", None))
                        if not (store.teacher_handoff or store.scene_handoff):
                            textbutton "结束本局" style "chat_button" action Return(("quit", None))
                    elif store.teacher_handoff:
                        textbutton "继续" style "chat_button" action Return(("find_xuzhi", None))
                    elif store.scene_handoff:
                        textbutton "继续" style "chat_button" action Return(("continue_scene", None))
                    else:
                        if store.teacher_active:
                            textbutton "去找许栀" style "chat_button" action Return(("find_xuzhi", None))
                        textbutton "推进时间" style "chat_button" action Return(("advance", None))
                        textbutton "结束本局" style "chat_button" action Return(("quit", None))

        if not (store.teacher_handoff or store.scene_handoff):
            hbox:
                xalign 1.0
                xoffset -16
                yoffset 14
                spacing 8
                textbutton (store.diary_notice or ("便签本 (%d)" % store.diary_count)):
                    style "log_button"
                    action Return(("diary", None))
                textbutton ("聊天记录 (%d)" % len(store.chat_log)):
                    style "log_button"
                    action SetVariable("log_expanded", True)

    if not store.log_expanded:
        if store.panel_mode == "narration":
            key "K_RETURN" action If(store.scene_handoff and not store.current_dialogue,
                                       Return(("continue_scene", None)), SetVariable("panel_mode", "dialogue"))
        elif store.pending_day_break:
            key "K_RETURN" action Return(("day_transition", None))
        elif store.teacher_handoff and not store.pending_request:
            key "K_RETURN" action Return(("find_xuzhi", None))
        elif store.scene_handoff and not store.pending_request:
            key "K_RETURN" action Return(("continue_scene", None))
        elif not store.pending_request:
            if store.input_focus == "action":
                key "K_RETURN" action If(store.action_text.strip(), Return(("action", store.action_text)), NullAction())
            else:
                key "K_RETURN" action If(store.input_text.strip(), Return(("send", store.input_text)), NullAction())


screen atb_input_row(kind, label, variable, widget_id, submit_label, event, hints):
    $ focused = store.input_focus == kind
    $ draft = getattr(store, variable)
    $ fill = ("#374942" if kind == "action" else "#364653") if focused else "#2a2b2d"
    $ hover_fill = ("#43564d" if kind == "action" else "#405361") if focused else "#353638"
    hbox:
        spacing 8
        fixed:
            xsize 90
            ysize 34
            text label size 19 color ("#c2ccd5" if focused else "#929396") yalign 0.5
        vbox:
            spacing 6
            button:
                id (widget_id + "_focus")
                action SetVariable("input_focus", kind)
                background Solid(fill)
                hover_background Solid(hover_fill)
                padding (12, 5)
                xsize 990
                input:
                    id widget_id
                    value VariableInputValue(variable, default=focused)
                    length 200
                    size 19
                    color ("#eef0f2" if focused else "#919294")
                    caret Solid("#e4c9ab", xsize=2)
                    xsize 958
            if hints:
                hbox:
                    spacing 6
                    for hint in hints[:4]:
                        button:
                            id (widget_id + "_hint_" + hint["id"])
                            style ("action_chip_button" if kind == "action" else "chip_button")
                            action Function(atb_fill_suggestion, hint["text"], kind)
                            text hint["label"] style ("action_chip_button_text" if kind == "action" else "chip_button_text")
        textbutton submit_label:
            style "chat_button"
            action Return((event, draft))
            sensitive focused and bool(draft.strip())


style atb_diary_vscrollbar is vscrollbar:
    unscrollable "hide"
    base_bar Solid("#2a252a")
    thumb Solid("#8e7569")
    xsize 8

screen diary_book(entries, error=None):
    modal True
    zorder 260
    add Solid("#05070bcf")
    key "game_menu" action Return()
    if store.selfcheck_mode:
        timer 0.5 action [Function(atb_screenshot, "diary"), Return()]

    frame:
        xalign 0.5
        yalign 0.5
        xsize 860
        ysize 580
        padding (28, 22)
        background Solid("#171619")
        fixed:
            xfill True
            yfill True
            vbox:
                spacing 16
                hbox:
                    xfill True
                    text "许栀的便签本" color "#f2c9a2" size 29
                    null width 16
                    textbutton "合上" style "chat_button" action Return()
                if error:
                    text atb_literal(error) color "#f2c9a2" size 20
                elif not entries:
                    text "本子里还没有便签。" color "#c7d3e3" size 20
                else:
                    viewport:
                        mousewheel True
                        draggable True
                        scrollbars "vertical"
                        style_prefix "atb_diary"
                        ysize 425
                        vbox:
                            spacing 14
                            for entry in reversed(entries):
                                frame:
                                    background Solid("#252226")
                                    padding (14, 12)
                                    xfill True
                                    vbox:
                                        spacing 5
                                        text ("%s / %s / %s" % (entry["day_label"], entry["scene_label"], entry["label"])) color "#c8ab92" size 16
                                        text atb_literal("「%s」" % entry["quote"]) color "#f1e9df" size 22 xmaximum 720
                                        text atb_literal(entry["note"]) color "#b9a9ac" size 18 xmaximum 720
            if not error:
                text ("%d 条便签" % len(entries)) color "#a89a91" size 17 xalign 0.5 yalign 1.0


screen prop_detail(prop_id, scene_id, caption=""):
    modal True
    zorder 250
    if scene_id in ATB_SCENES:
        add ("bg " + scene_id)
    add Solid("#000a")
    if atb_image_valid(prop_id, ATB_PROPS):
        add ("images/%s.png" % prop_id):
            xysize (1120, 630)
            fit "contain"
            xalign 0.5
            yalign 0.5
    if caption:
        frame:
            xalign 0.5
            yalign 0.94
            xmaximum 960
            padding (20, 10)
            background Solid("#10121aee")
            text atb_literal(caption) color "#f1e9df" size 20 text_align 0.5
    textbutton "收起":
        style "log_button"
        action Return()
        xalign 0.92
        yalign 0.09
    key "K_RETURN" action Return()
    key "game_menu" action Return()
    if store.selfcheck_mode:
        timer 0.5 action [Function(atb_screenshot, "prop"), Return()]


transform day_break_line1:
    alpha 0.0
    linear 0.6 alpha 1.0
    pause 1.6
    linear 0.6 alpha 0.0


transform day_break_line2:
    alpha 0.0
    pause 0.8
    linear 1.2 alpha 1.0
    pause 1.2
    linear 0.6 alpha 0.0


transform day_break_line3:
    alpha 0.0
    pause 4.2
    linear 0.8 alpha 1.0


screen day_break(day_label):
    zorder 300
    modal True
    add Solid("#000000")
    vbox:
        xalign 0.5
        yalign 0.46
        spacing 22
        text "Day 01 - END" size 38 color "#f2f2f2" xalign 0.5 at day_break_line1
        text "有些话，今天还没能说出口。\n不过，明天也还能见面。" size 23 color "#c8c8c8" xalign 0.5 text_align 0.5 at day_break_line2
    text "DAY 02 — 放学后" size 42 color "#f2f2f2" xalign 0.5 yalign 0.5 at day_break_line3
    if store.selfcheck_mode:
        timer 1.0 action Function(atb_screenshot, "day_break_1")
        timer 2.8 action Function(atb_screenshot, "day_break_2")
        timer 4.7 action Function(atb_screenshot, "day_break_3")
    timer 6.2 action Return()


screen thinking_overlay():
    zorder 200
    frame:
        background Solid("#0a0e16dd")
        padding (16, 8)
        xalign 0.5
        yalign 0.04
        hbox:
            spacing 6
            text "许栀正在回复" size 17 color "#f2c9a2"


screen backend_down(message):
    modal True
    zorder 300
    add Solid("#0b0f17")

    vbox:
        xalign 0.5
        yalign 0.44
        spacing 18
        text "连不上游戏后端" size 36 color "#f2c9a2" xalign 0.5
        text "请先运行 run_dev.bat（或手动启动 backend 服务），然后点重新连接。" size 19 color "#c8d2e2" xalign 0.5
        text "[message]" size 14 color "#8e9bb0" xalign 0.5 text_align 0.5
        null height 8
        hbox:
            xalign 0.5
            spacing 24
            textbutton "重新连接" action Return("retry")
            textbutton "退出游戏" action Quit(confirm=False)


screen ending_view(ending):
    modal True
    zorder 100

    if store.selfcheck_mode:
        timer 0.6 action Function(atb_screenshot, "ending_" + store.selfcheck_ending_id)
        timer 0.9 action Return(True)

    add Solid("#05070bcc")

    frame:
        background Solid("#0c1119f2")
        xalign 0.5
        yalign 0.5
        xsize 860
        padding (42, 30)

        vbox:
            spacing 10
            text ending["title"] size 38 color "#f2c9a2" xalign 0.5 text_align 0.5
            text ending["subtitle"] size 14 color "#93a1b8" xalign 0.5
            null height 4
            for line in ending["epilogue"]:
                text line size 18 color "#e6ecf6" xalign 0.5 text_align 0.5
            null height 6
            text ending["closing_line"] size 14 color "#93a1b8" italic True xalign 0.5 text_align 0.5
            null height 4
            text "本局对局记录已保存" size 12 color "#6f7d94" xalign 0.5
            null height 8
            textbutton "回到标题" action Return(True) xalign 0.5
