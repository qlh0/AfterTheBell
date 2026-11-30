## 游戏内界面（M3）：
## 女主站在画面正中；底部是角色对白 / 旁白 / 建议回复 / 输入框；
## 右上角「聊天记录」按钮点开后，从右侧滑出一块记录面板，不遮挡女主。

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
    padding (12, 5)

style chip_button_text is button_text:
    size 14
    color "#a9b8cd"
    hover_color "#ffe0b5"

style log_button is button:
    background Solid("#0a0e16d8")
    hover_background Solid("#16202e")
    padding (12, 6)

style log_button_text is button_text:
    size 16
    color "#dbe4f2"
    hover_color "#ffe0b5"


screen chat_entry(item):
    if item["who"] == "narrator":
        text item["text"] size 19 color "#b3c0d2"
    elif item["who"] == "xuzhi":
        text ("{color=#f2c9a2}许栀{/color}  " + item["text"]) size 19 color "#eaeff8"
    elif item["who"] == "teacher":
        text ("{color=#f2c9a2}老师{/color}  " + item["text"]) size 19 color "#eaeff8"
    elif item["who"] == "action":
        text ("{color=#9fbfae}行动{/color}  " + item["text"]) size 19 color "#eaeff8"
    else:
        text ("{color=#7f9dcb}你{/color}  " + item["text"]) size 19 color "#eaeff8"


screen chat_ui():
    modal True
    zorder 50

    if store.selfcheck_mode:
        timer 0.8 action [Function(atb_screenshot, store.selfcheck_shot_name), Return(("quit", None))]

    if store.relationship:
        frame:
            xpos 16
            ypos 14
            background Solid("#0a0e16e8")
            padding (14, 8)
            hbox:
                spacing 18
                $ delta = store.relationship_delta.get("affection", 0)
                text ("心动值 %d%s" % (store.relationship["affection"], "（%+d）" % delta if delta else "")) size 17 color "#f2c9a2"
                text ("本场景剩余 %d/10" % store.scene_remaining) size 17 color "#dbe4f2"

    if store.log_expanded:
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
        ## ---------------- 底部对话面板（固定高度，留白一致） ----------------
        frame:
            background Solid("#0a0e16f0")
            xfill True
            yalign 1.0
            ysize 278
            padding (24, 14)

            fixed:
                xfill True
                ysize 250

                vbox:
                    spacing 6

                    hbox:
                        spacing 10
                        if store.panel_mode == "narration":
                            text "旁白" size 20 color "#b3c0d2" bold True
                        else:
                            text ("老师" if store.current_speaker == "teacher" else "许栀") size 20 color "#f2c9a2" bold True
                        if store.current_event_title:
                            text "- [current_event_title]" size 14 color "#93a1b8" yalign 0.5
                        null width 1
                        text ("序章" if store.turn_index == 0 else "第%d回合" % store.turn_index):
                            size 12
                            color "#6f7d94"
                            yalign 0.6

                    if store.panel_mode == "narration":
                        ## 旁白页：只显示旁白，不显示任何对话或输入框
                        vbox:
                            spacing 10
                            for line in store.current_narration:
                                text line size 21 color "#c7d3e3" xsize 1180

                    else:
                        ## 对话页：只显示她这一句 + 建议回复 + 输入框
                        if store.current_dialogue:
                            text store.current_dialogue:
                                size 20
                                color "#eaeff8"
                                xsize 1180
                        else:
                            text "（她没接话，你可以先开口。）" size 17 color "#6f7d94"

                        $ _visible_suggestions = atb_visible_suggestions()
                        if _visible_suggestions and not store.teacher_active:
                            hbox:
                                spacing 8
                                for sug in _visible_suggestions:
                                    textbutton sug["label"]:
                                        style "chip_button"
                                        action [Function(atb_mark_suggestion_used, sug["text"]),
                                                SetVariable("input_text", sug["text"]), SetVariable("action_focus", False)]

                        hbox:
                            spacing 8
                            textbutton "对话" style "chat_button" action SetVariable("action_focus", False)
                            button:
                                action SetVariable("action_focus", False)
                                background Solid("#151d2b")
                                padding (12, 5)
                                xsize 994
                                input:
                                    value VariableInputValue("input_text", default=not store.action_focus)
                                    length 200
                                    size 19
                                    color "#eef2f8"
                                    caret Solid("#f2c9a2", xsize=2)
                                    xsize 952
                            textbutton "发送":
                                style "chat_button"
                                action If(store.input_text.strip() != "", Return(("send", store.input_text)), NullAction())
                                sensitive store.input_text.strip() != ""

                        hbox:
                            spacing 8
                            textbutton "行动" style "chat_button" action SetVariable("action_focus", True)
                            button:
                                action SetVariable("action_focus", True)
                                background Solid("#15221e")
                                padding (12, 5)
                                xsize 994
                                input:
                                    value VariableInputValue("action_text", default=store.action_focus)
                                    length 200
                                    size 19
                                    xsize 952
                            textbutton "执行":
                                style "chat_button"
                                action Return(("action", store.action_text))
                                sensitive bool(store.action_text.strip())

                ## 底部动作条：推进时间 / 结束本局（或旁白页的继续）
                hbox:
                    yalign 1.0
                    spacing 8
                    if store.panel_mode == "narration":
                        textbutton "继续":
                            style "chat_button"
                            action Return(("view_done", None))
                        null width 6
                        text "点「继续」进入对话" size 12 color "#6f7d94" yalign 0.6
                    elif store.pending_ending is not None or (store.current_speaker == "teacher" and not store.teacher_active):
                        textbutton "继续" style "chat_button" action Return(("leave_teacher", None))
                    else:
                        if store.teacher_active:
                            textbutton "结束与老师对话" style "chat_button" action Return(("leave_teacher", None))
                        textbutton "离开场景" style "chat_button" action Return(("action", "离开当前场景"))
                        textbutton "结束本局" style "chat_button" action Return(("quit", None))
                        null width 6


        ## ---------------- 右上角：展开聊天记录 ----------------
        textbutton ("聊天记录 (%d)" % len(store.chat_log)):
            style "log_button"
            xalign 1.0
            xoffset -16
            yoffset 14
            action SetVariable("log_expanded", True)

    if not store.log_expanded and store.panel_mode == "dialogue":
        if store.action_focus and store.action_text.strip():
            key "K_RETURN" action Return(("action", store.action_text))
        elif store.input_text.strip():
            key "K_RETURN" action Return(("send", store.input_text))


screen atb_timeline(steps):
    modal True
    frame:
        align (0.5, 0.5)
        xsize 960
        ysize 600
        padding (24, 20)
        vbox:
            spacing 12
            text "上局回放" size 32
            viewport:
                ysize 475
                mousewheel True
                draggable True
                vbox:
                    spacing 8
                    for step in steps:
                        $ label = "第 %d 步　%s　%s" % (step["index"], {"action": "行动", "dialogue": "对话", "teacher": "与老师对话"}.get(step.get("mode"), "开场"), step.get("text", ""))
                        textbutton label:
                            style "chat_button"
                            action Return(step["version"])
            textbutton "返回" action Return(None)
    key "K_ESCAPE" action Return(None)


screen thinking_overlay(message):
    zorder 200
    frame:
        background Solid("#0a0e16dd")
        padding (16, 8)
        xalign 0.5
        yalign 0.04
        hbox:
            spacing 6
            text message size 17 color "#f2c9a2"
            text "···" size 17 color "#f2c9a2"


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
        timer 0.8 action Return(True)

    add Solid("#05070bcc")

    frame:
        background Solid("#0c1119f2")
        xalign 0.5
        yalign 0.5
        xsize 780
        padding (44, 36)

        vbox:
            spacing 16
            text ending["title"] size 42 color "#f2c9a2" xalign 0.5 text_align 0.5
            text ending["subtitle"] size 15 color "#93a1b8" xalign 0.5
            null height 8
            for line in ending["epilogue"]:
                text line size 20 color "#e6ecf6" xalign 0.5 text_align 0.5
            null height 10
            text ending["closing_line"] size 16 color "#93a1b8" italic True xalign 0.5 text_align 0.5
            null height 6
            text "本局对局记录已保存" size 13 color "#6f7d94" xalign 0.5
            null height 12
            textbutton "回到标题" action Return(True) xalign 0.5
