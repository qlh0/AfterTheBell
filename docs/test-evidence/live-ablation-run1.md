# 消融对照（自动生成）

同一批玩家脚本，在三种配置下各跑一遍。

| 模式 | 路线 | 结局 | 回合 | 有效互动 | 触发事件 | LLM 调用 | prompt tokens | 角色均值/P95 (ms) |
|---|---|---|---|---|---|---|---|---|
| 纯 LLM 聊天 | communicate | friends | 18 | 10 | class_talk | 18 | 55485 | 3014.4 / 5391 |
| 纯 LLM 聊天 | control | friends | 18 | 11 | class_talk | 18 | 55166 | 2662.7 / 3000 |
| 纯 LLM 聊天 | avoid | missed | 18 | 0 | — | 18 | 46164 | 2376.4 / 3110 |
| + 条件 Storylet | communicate | romance | 20 | 10 | class_talk、class_choice、late_explanation、walk_home、direct_question、chenyu_hint、school_gate_finale | 21 | 63039 | 2665.6 / 3250 |
| + 条件 Storylet | control | （未收束） | 19 | 11 | class_talk、direct_question、late_explanation、unfinished_conversation、walk_home、chenyu_hint | 19 | 58424 | 2573.9 / 3719 |
| + 条件 Storylet | avoid | missed | 22 | 0 | direct_question、walk_home、school_gate_finale | 22 | 57706 | 2571.0 / 3000 |
| + LLM 导演 | communicate | romance | 20 | 10 | late_explanation、class_talk、walk_home、direct_question、old_note、school_gate_finale | 27 | 69042 | 3095.3 / 4264 |
| + LLM 导演 | control | （未收束） | 19 | 11 | class_choice、class_talk、walk_home、late_explanation、unfinished_conversation、direct_question | 25 | 64963 | 2949.3 / 3858 |
| + LLM 导演 | avoid | missed | 22 | 0 | direct_question、walk_home、school_gate_finale | 24 | 59354 | 4253.2 / 10389 |
