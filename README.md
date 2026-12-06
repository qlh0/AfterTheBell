# 那天放学后

[![tests](https://github.com/qlh0/AfterTheBell/actions/workflows/tests.yml/badge.svg)](https://github.com/qlh0/AfterTheBell/actions/workflows/tests.yml)

以校园放学后的两天为舞台的 AI 互动视觉小说，采用 **Ren'Py 客户端、FastAPI 后端和 SQLite 存储**。

## 1. 游戏概览

《那天放学后》是一部可用自然语言互动的校园视觉小说。故事发生在两天的放学后，围绕许栀的疏远、走廊里被误解的一句话，以及分班后两人打算怎样相处展开。

- **自由对话与探索。** 同一界面可以给许栀或老师发消息，也可以输入行动，调查教室里的线索或前往校园其他地点。
- **剧情会随互动变化。** 教室、校门口是两天主线的节点。走廊、图书馆和小卖部有可探索的插曲，开放条件随剧情和地点变化。
- **三维关系与三种结局。** 好感、信任和对自主性的尊重会随互动改变。服务端结合关系、剧情事实和双方意愿判定恋爱、朋友或错过结局。
- **便签与时间线。** 许栀会记录值得保留的原话，之后可以问她是否还记得。恢复较早的存档会创建新的时间线，存档点之后的事件和记忆留在原分支。

具体操作见[怎么玩](#8-怎么玩)，安装方法见[Windows 快速开始](#4-快速开始windows)和[macOS 快速开始](#5-快速开始macos)。

## 2. 技术栈与架构

| 层 | 实现 |
|---|---|
| 客户端 | Ren'Py 8.6、Python 脚本和 Screen Language。负责对话、场景、立绘、输入、存档入口与状态同步 |
| API 与规则 | Python 3.12、FastAPI、Pydantic 2、uvicorn。负责校验请求，编排回合、场景、关系、事实和结局 |
| 叙事模块 | 条件事件（Storylet）根据前置条件和互动证据推进。确定性规则或 LLM 导演可从合法候选中安排事件 |
| 模型 | 默认 DeepSeek `deepseek-chat`，通过 OpenAI 兼容接口生成角色对白，并可协助分类部分行动、安排事件和选择立绘 |
| 存储 | SQLite 保存状态快照、回合、事件、按角色和时间线区分的记忆，以及模型调用和对局记录 |
| 测试 | pytest、GitHub Actions、Ren'Py 客户端自检与真实模型对照脚本 |

```text
Ren'Py ── HTTP/JSON ──▶ FastAPI ──▶ 回合引擎与规则
                                        ├─▶ 角色模型、事件调度
                                        └─▶ SQLite 状态、快照和记录
```

后端掌握游戏状态。模型生成台词和候选建议，规则确认哪些结果能写入状态。客户端用请求 ID 和状态版本提交互动，重复提交同一请求可复用已有结果。对白、场景和结局各有独立的写作规范。

---

## 3. 环境要求

| 依赖 | 版本 / 说明 | 必须 |
|---|---|---|
| **Ren'Py SDK** | **8.6.x**，提供 `renpy.exe` / `renpy.sh` | ✅ 运行客户端 |
| **Python** | **3.12+**（后端，不能复用 Ren'Py 自带 Python） | ✅ |
| **DeepSeek API Key** | 在 <https://platform.deepseek.com/> 创建 | ✅ 正式游玩 |
| 操作系统 | Windows 10/11、macOS（Linux 也可，用 `renpy.sh`） | — |
| Git | 拉取仓库 | 建议 |

> `mock` 模式只用于自动化测试/离线开发，**不是正式游玩方式**；没有 Key 时后端会拒绝启动。

---

## 4. 快速开始（Windows）

### 4.1 安装 Ren'Py 8.6 SDK

1. 打开 <https://www.renpy.org/latest.html>，下载 **Ren'Py 8.6** 的 SDK；
2. 解压到一个固定目录，例如 `C:\renpy-8.6.0-sdk`；
3. 可选：设置环境变量 `RENPY_HOME` 指向该目录（推荐，启动器会优先使用）：

```bat
setx RENPY_HOME "C:\renpy-8.6.0-sdk"
```

> 启动器也会自动搜索 `Downloads`、用户目录、`C:`、`D:` 下的 `renpy-*` 目录；找不到时再手动设置 `RENPY_HOME`。

### 4.2 安装 Python 3.12

从 <https://www.python.org/downloads/> 安装 Python 3.12，安装时勾选 **Add python.exe to PATH**。

### 4.3 拉取并初始化

```bat
git clone https://github.com/qlh0/AfterTheBell.git
cd AfterTheBell
setup.bat
```

`setup.bat` 会创建 `.venv` 并安装 `backend/requirements.txt`。

### 4.4 配置 API Key（必填）

```bat
copy .env.example .env
notepad .env
```

把 `LLM_API_KEY=` 后面填成你的 DeepSeek Key：

```ini
ATB_LLM_MODE=llm
LLM_API_KEY=sk-你的真实Key
```

> `.env` 已被 `.gitignore` 忽略，不会提交；不要把它发给别人。

### 4.5 启动

```bat
run_dev.bat
```

它会：
1. 检查 `.env` / Key；
2. 启动 FastAPI（`http://127.0.0.1:8756`）；
3. 等待 `/health` 就绪；
4. 打开 Ren'Py 客户端；
5. 游戏退出后关闭由它启动的后端。

---

## 5. 快速开始（macOS）

### 5.1 安装 Ren'Py 8.6 SDK

从 <https://www.renpy.org/latest.html> 下载 macOS 版 SDK，解压/安装到例如 `~/renpy-8.6.0-sdk`，然后：

```bash
export RENPY_HOME="$HOME/renpy-8.6.0-sdk"
```

建议写入 `~/.zshrc` 持久化。

### 5.2 安装 Python 3.12

```bash
brew install python@3.12
# 或者从 https://www.python.org/downloads/ 安装
```

### 5.3 拉取并初始化

```bash
git clone https://github.com/qlh0/AfterTheBell.git
cd AfterTheBell
chmod +x setup.command run_dev.command run_backend.command
./setup.command
```

### 5.4 配置 Key

```bash
cp .env.example .env
${EDITOR:-nano} .env    # 填 LLM_API_KEY
```

### 5.5 启动

```bash
./run_dev.command
```

或在 Finder 里双击 `run_dev.command`（首次可能需要在“系统设置 → 隐私与安全性”里允许）。

> 如果提示 “cannot be opened because the developer cannot be verified”，右键 → 打开；仍不行时执行 `xattr -dr com.apple.quarantine .`。

---

## 6. 手动启动（不用一键脚本）

### Windows

```bat
:: 终端 A：后端
.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8756

:: 终端 B：客户端
"%RENPY_HOME%\renpy.exe" .
```

### macOS / Linux

```bash
# 终端 A：后端
.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8756

# 终端 B：客户端
"$RENPY_HOME/renpy.sh" .
```

游戏默认连接 `http://127.0.0.1:8756`；如果改端口，需要同时改 `ATB_PORT` 和客户端设置。

---

## 7. 配置项（`.env`）

| 变量 | 默认 | 说明 |
|---|---|---|
| `ATB_LLM_MODE` | `llm` | `llm` 正式游玩；`mock` 仅测试 |
| `LLM_API_KEY` | 空 | **必填**，DeepSeek API Key |
| `LLM_BASE_URL` | `https://api.deepseek.com/v1` | OpenAI 兼容接口地址 |
| `LLM_MODEL` | `deepseek-chat` | 模型名 |
| `ATB_PORT` | `8756` | 后端端口 |
| `ATB_TURN_BUDGET` | `12`（配置模板填 `14`） | 内容文件未指定互动预算时的后备值，当前剧情采用内容文件中的 `19` |
| `ATB_STORYLETS` | `1` | 是否开启条件剧情事件 |
| `ATB_DIRECTOR` | `1` | 是否让 LLM 在关键节点选事件 |
| `ATB_VISUAL_DIRECTOR` | `1` | 在特定事件节点为许栀的特殊情绪选择现有立绘 |
| `ATB_ALLOW_MOCK` | `0` | 仅测试：允许 `mock` 模式 |

没有 `LLM_API_KEY` 时：

- `run_dev` 会直接报错并提示怎么填；
- 直接启动后端会抛出 `RuntimeError: 未配置 LLM_API_KEY...`，不会静默降级成 mock。

---

## 8. 怎么玩

1. **说话。** 在对话框输入内容，点击「发送」或按 `Enter`。可以关心许栀、澄清误会，或者聊聊分班的打算。
2. **行动。** 点击同一面板中的行动框，输入「调查抽屉」「翻开笔记本」「查看分班表」等动作。每个输入框下方最多有四条建议，点击可填入并修改。按 `Enter` 提交当前输入框。
3. **前往其他地点。** 教室、走廊和图书馆之间可以用「去走廊」「去图书馆」「回教室」往返。在校门口可以尝试「去小卖部」。事件尚未结束时，游戏会按当前情节提示先完成相应事项。
4. **找老师。** 在放学后的教室或校门口输入「找老师」。聊完可以点「去找许栀」，这一步不消耗回合。若剧情自动交接，先读完老师的最后一句，再点「继续」切换。
5. **查阅记录。** 右上角可打开「便签本」或「聊天记录」。可询问许栀记下了什么，也可以按 `Esc` 打开菜单存档。
6. **推进剧情。** 「推进时间」沿主线经过第一天教室、第一天校门口、第二天教室、第二天校门口。关键节点也可自动推进。默认剧情配置在第 22 回合内收束，「结束本局」可提前返回标题。

---

## 9. 项目结构

```text
AfterTheBell/
├─ game/                    Ren'Py 客户端
│  ├─ script.rpy            入口、主循环、存档
│  ├─ chat_screen.rpy       对话/旁白面板、聊天记录、结局卡
│  ├─ ai_client.rpy         HTTP 客户端、状态同步
│  └─ images/ gui/ fonts/   美术与字体
├─ backend/
│  ├─ app/
│  │  ├─ main.py            FastAPI 入口
│  │  ├─ engine.py          单回合编排
│  │  ├─ db.py              SQLite 访问与迁移
│  │  ├─ records.py         对局记录
│  │  ├─ agents/            角色 Agent、prompt、mock/LLM
│  │  ├─ memory/            角色记忆检索和知识边界
│  │  ├─ narrative/         storylet、调度、导演
│  │  └─ rules/             语义、动作、事实、结局、线索
│  ├─ data/                 运行时数据库/记录（gitignored）
│  └─ requirements.txt
├─ content/                 storylets、goals、endings、角色设定
├─ tests/                   pytest
├─ tools/                   dev.py / setup_env.py / play.py / ablation.py
├─ docs/                    设计、验收、测试报告与实验数据
├─ setup.bat / setup.command
└─ run_dev.bat / run_dev.command
```

---

## 10. 测试

```bat
:: Windows
.venv\Scripts\python.exe -m pytest -q

:: macOS / Linux
.venv/bin/python -m pytest -q
```

pytest 使用 mock 模式，不消耗模型 Token。它覆盖两天主线、校内探索、三种结局、角色知识边界、事件证据、便签召回、按版本读档，以及事务和并发重试。

真实模型可以通过 `tools/play.py --route communicate` 运行固定路线，另有 `control` 和 `avoid` 两条路线。实验使用本地配置的模型 API Key。

[测试方法与结果](docs/test-evidence/AfterTheBell_测试方法与结果.md)记录了 225 项自动化回归、客户端自检和真实模型实验。实验目录含运行脚本、合成输入、公开的逐次回答及汇总数据。真实模型对照的输入由脚本提供。

### 客户端自检（可选）

```powershell
$env:ATB_SELFCHECK = "1"
# 启动后端后运行 Ren'Py
renpy.exe .
Get-Content game\selfcheck.txt
```

自检会检查启动、对话、场景、行动重试、老师、道具、便签、历史恢复、跨天和实际结局，并截图保存到 `game/shot_*.png`。

---

## 11. 内容怎么改

| 文件 | 内容 |
|---|---|
| `content/storylets.json` | 事件、前置条件、可能的走向、背景旁白 |
| `content/narrative_goals.json` | 叙事目标与 `progress_if` / `done_if` 谓词 |
| `content/endings.json` | 三种结局的门槛与文本 |
| `content/characters.json` | 角色人设、说话方式、秘密 |
| `content/prompts/` | 角色 system prompt |

改完先跑 `pytest`，再用 `tools/play.py` 跑三条路线。

---

## 12. API 与对局记录

常用接口：

```text
POST /game/start
POST /game/{id}/interact
POST /game/{id}/advance
GET  /game/{id}/state
GET  /game/{id}/diary
GET  /game/{id}/events
GET  /game/{id}/metrics
GET  /game/{id}/record
GET  /records
POST /game/{id}/restore/{version}
```

旧客户端继续发送 `text`、`request_id` 和可选的 `expected_state_version`。默认发言对象是许栀。`mode` 可选 `dialogue`、`xuzhi`、`action` 或 `teacher`，最后一项用于已经开始的师生对话。交互响应包括说话者、道具和便签更新。状态接口可带 `include_history=true` 获取当前时间线的最近历史。详见 [交互、记忆与存档](docs/INTERACTION_AND_SAVES.md)。

结局后记录会写到：

- SQLite `game_records` 表；
- `backend/data/records/<game>_<branch>.json`
- `backend/data/records/<game>_<branch>.md`（含完整对话，适合复盘）

---

## 13. 常见问题

**Q：启动时提示“未配置 LLM_API_KEY”**
复制 `.env.example` 为 `.env`，填入 DeepSeek Key；确认没有多余引号/空格。

**Q：提示“没有找到 Ren'Py SDK”**
安装 Ren'Py 8.6，设置 `RENPY_HOME` 指向 SDK 根目录（里面有 `renpy.exe` / `renpy.sh`）。

**Q：macOS 双击 `.command` 没反应**
先 `chmod +x setup.command run_dev.command`；再右键 → 打开。仍不行看“隐私与安全性”。

**Q：端口 8756 被占用**
在 `.env` 里改 `ATB_PORT`，并确认没有另一个后端在跑。

**Q：游戏显示“连不上后端”**
看启动器所在终端；常见是 Key 未填、依赖未装、端口冲突。

**Q：API 报 401/429**
Key 无效或额度不足；到 DeepSeek 控制台检查。API 失败时角色会走兜底台词，但体验不完整。

**Q：能不用 Key 玩吗？**
不能。`mock` 仅供测试；正式游玩必须配置 Key。

**Q：Windows 终端中文乱码？**
用 `run_dev.bat`（内部已 `chcp 65001`）；手动运行时先执行 `chcp 65001`。

---

## 14. 已知限制

- 本版覆盖两天剧情，许栀与老师可以对话，结局有恋爱、朋友和错过三种。
- 行动首先匹配本地规则，模糊输入可由模型分类。语义和认知规则是启发式，长复句或反讽可能漏判；
- 上下文窗口较短（最近若干条流水 + 记忆），长局靠 facts/记忆延续；
- 模型同步调用，关键回合的等待时间取决于服务响应及当轮调用次数。
- 没有流式输出、语音、移动端/Web；
- 真实模型输出有随机性。历史便签可补充旧约定，也可能召回与当前问题相似的另一条约定。

## 15. 许可

仓库暂未附带 LICENSE 文件。如果你希望以 MIT / Apache-2.0 等方式开源，请补充 `LICENSE` 并在 GitHub 的 About 里选择对应许可。

## 16. 致谢

- [Ren'Py](https://www.renpy.org/)：视觉小说引擎
- [FastAPI](https://fastapi.tiangolo.com/) / [Pydantic](https://docs.pydantic.dev/)
- [DeepSeek](https://www.deepseek.com/)：对白与导演模型
- 字体：Source Han Sans（SIL OFL）
