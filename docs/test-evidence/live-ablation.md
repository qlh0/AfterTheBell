# 消融对照（自动生成）

同一批玩家脚本，在三种配置下各跑一遍。

| 模式 | 路线 | 结局 | 回合 | 有效互动 | 触发事件 | LLM 调用 | prompt tokens | 角色均值/P95 (ms) |
|---|---|---|---|---|---|---|---|---|
| 纯 LLM 聊天 | communicate | friends | 18 | 10 | class_talk | 18 | 55443 | 2733.1 / 3204 |
| 纯 LLM 聊天 | control | friends | 18 | 11 | class_talk | 18 | 55385 | 2731.6 / 3358 |
| 纯 LLM 聊天 | avoid | missed | 18 | 0 | — | 18 | 46333 | 2447.5 / 3047 |
| + 条件 Storylet | communicate | romance | 20 | 10 | class_talk、class_choice、late_explanation、walk_home、direct_question、chenyu_hint、school_gate_finale | 22 | 63179 | 2769.4 / 3217 |
| + 条件 Storylet | control | （未收束） | 19 | 11 | class_talk、direct_question、late_explanation、unfinished_conversation、walk_home、chenyu_hint | 19 | 58179 | 2500.1 / 3125 |
| + 条件 Storylet | avoid | missed | 22 | 0 | direct_question、walk_home、school_gate_finale | 22 | 57833 | 3112.6 / 3672 |
| + LLM 导演 | communicate | romance | 20 | 10 | late_explanation、class_talk、walk_home、old_note、school_gate_finale | 28 | 69724 | 2972.8 / 4125 |
| + LLM 导演 | control | （未收束） | 19 | 11 | class_talk、direct_question、late_explanation、unfinished_conversation、walk_home、chenyu_hint | 25 | 64235 | 3997.0 / 10327 |
| + LLM 导演 | avoid | missed | 22 | 0 | direct_question、walk_home、school_gate_finale | 24 | 59144 | 3589.2 / 3984 |
