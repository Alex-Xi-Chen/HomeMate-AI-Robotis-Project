# 二维家庭交互指南

[项目首页](../README.md) · [系统架构](architecture.md) · [离线评测结果](results/README.md) · [三维抓取实验](manipulation/README.md)

先试着让机器人找到疲惫的主人、说一句安慰的话，再去厨房煮咖啡。二维模式适合观察任务拆分、设备状态和对话。界面中的取放使用物品栏，三维接触验证需单独启动机械臂实验。

![示例对话、家庭地图和设备面板，使用脚本设置状态后截取](images/pygame_demo.png)

## 安装与首次运行

在仓库根目录打开终端。推荐 Python 3.12。在 macOS 或 Linux 上运行以下命令。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-minimal.txt
python -m homemate.main --offline
```

Windows PowerShell 下使用下列命令。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-minimal.txt
python -m homemate.main --offline
```

按 `6` 将情绪设为疲惫，按 `Enter` 输入 `Please make me a coffee`，再按 `Enter` 提交。按 `a` 查看工具调用，按 `i` 查看厨房设备。离线模式使用英文关键词规则、模拟情绪和静止主人，无需摄像头或 API 密钥。若已配置 OpenAI 密钥，语音服务仍可能联网。需要全程离线时请勿配置密钥或使用在线语音服务。

## 键盘和演示脚本

以下快捷键在文本框关闭时生效。

| 按键 | 操作 |
| --- | --- |
| `Enter`、`Esc` | 打开或提交文本框。Esc 取消输入，在文本框外退出 |
| `1` 至 `6` | 依次模拟开心、难过、生气、惊讶、平静、疲惫 |
| `w`、`s` | 循环切换模拟、摄像头与语音情绪源。按 s 开始或停止录音 |
| `Tab` | 轮换侧边栏 |
| `d`、`a`、`m`、`i`、`v` | 分别查看对话、动作、记忆、设备、回放 |
| `PageUp`、`PageDown` | 上下滚动对话 |
| `p`、`[`、`]` | 切换回放模式、上一轮、下一轮 |
| `F5`、`F9` | 保存或恢复世界快照 |
| `F2`、`r` | 发出重新规划演示请求、重置场景 |
| `c` | 清除已持久化的长期记忆 |

```bash
python -m homemate.main --list-scripts
python -m homemate.main --script tired_coffee --auto-run
python -m homemate.main --offline --owner-room bedroom --emotion tired --seed 7
python -m homemate.main --replan-demo --fullscreen
```

四个脚本固定种子、主人房间和情绪，使用模拟对话与静止主人。`--auto-run` 在启动时自动发送脚本请求。

| 脚本 | 观察重点 |
| --- | --- |
| `tired_coffee` | 找主人、确认疲惫、冲咖啡 |
| `sad_talk` | 安慰难过的主人，保持设备状态 |
| `wind_down` | 调暗卧室灯、播放舒缓音乐、关闭窗帘 |
| `multi_comfort` | 调温、煮咖啡、调暗卧室灯 |

`--replan-demo` 让主人走动以测试路径更新。单独指定 `--freeze-owner` 可固定主人位置。其余选项见 `python -m homemate.main --help`。

## 模型、相机和语音

需要接入在线服务或外设时，安装完整依赖 `python -m pip install -r requirements.txt`。把 [配置示例](../.env.example) 复制为 `.env`，只填写所需字段。密钥应保留在本机。在线模型和语音服务会向供应商发送请求内容，可能产生费用。

| 环境变量 | 用途或代码默认值 |
| --- | --- |
| `ANTHROPIC_API_KEY`、`OPENAI_API_KEY` | 对话服务密钥。OpenAI 密钥也用于转写和语音合成 |
| `HOMEMATE_MODEL`、`HOMEMATE_OPENAI_MODEL` | `claude-sonnet-4-6`、`gpt-4o-mini`，可按账户可用模型修改 |
| `HOMEMATE_TTS_VOICE` | OpenAI 语音，默认 `nova` |
| `HOMEMATE_USE_MOCK_LLM`、`HOMEMATE_USE_MOCK_EMOTION` | 分别设为 `1` 强制模拟对话或情绪 |
| `HOMEMATE_USE_LANGGRAPH` | 设为 `1` 且有 Anthropic 密钥时启用图式工具循环 |
| `HOMEMATE_MEMORY_DIR`、`HOMEMATE_SESSIONS_DIR` | 默认存放在 `data/memory/` 与 `data/sessions/` |

对话后端优先使用显式启用的 MockLLM，其次是符合配置的 LangGraph。只配置 OpenAI 密钥时选择 OpenAI，其余情况走 Claude。Claude 支持流式对话。初始化失败时界面或演示命令可能回退到模拟代理，请检查状态和工具记录。

```bash
python -m homemate.main --mock-emotion
python -m homemate.scripts.list_cameras
python -m homemate.main --camera-index 0
python -m homemate.main --speech-emotion
```

- 机器人与主人同室后才读取情绪。摄像头模式使用 OpenCV 和 DeepFace，首次读取可能下载模型。依赖限制为 OpenCV 5 以下，以保留 Haar 检测文件。无法取帧时检查摄像头索引与系统权限。
- 按 `s` 录音后再按一次，通过 Whisper `whisper-1` 转写。`--speech-emotion` 使用 Transformers 和 PyTorch 复用录音判断情绪。转写需要网络、麦克风权限及 OpenAI 密钥。
- 语音合成优先使用 `tts-1`。macOS 和 Windows 可回退到系统语音。没有可用语音后端时仍可阅读文本。
- `python -m homemate.scripts.live_check` 会向 Anthropic 发出一次真实请求。只测离线功能时无需运行。

## 模拟设备与 MCP

默认有 9 类共 11 台[设备](../homemate/world/iot.py)。浴室参与寻路和搜索，未配置设备。`list_devices` 列出状态与可用操作，`set_device` 检查参数并执行。

| 位置 | 设备 ID |
| --- | --- |
| 客厅 | `curtain.living_room`、`lamp.living_room`、`thermostat.living_room`、`tv.living_room` |
| 厨房 | `toaster.kitchen`、`coffee.kitchen` |
| 卧室 | `curtain.bedroom`、`lamp.bedroom`、`speaker.bedroom`、`fan.bedroom` |
| 入户门 | `lock.front_door` |

安装 `mcp` 后，将客户端工作目录设为仓库根目录，以当前 Python 环境执行 `python -m homemate.mcp.server`。[MCP 服务](../homemate/mcp/server.py) 经标准输入输出提供 17 个共享工具，在独立进程维护自己的模拟公寓，已打开的 Pygame 窗口不会同步。

| 用途 | 工具 |
| --- | --- |
| 导航与找人 | `navigate_to_room`、`navigate_to_device`、`find_owner`、`look_around` |
| 感知与对话 | `read_emotion`、`speak` |
| 设备控制 | `list_devices`、`set_device` |
| 网格覆盖与探索 | `scan_room`、`clean_room`、`explore_frontier` |
| 状态与多点路线 | `get_robot_state`、`plan_device_route`、`visit_devices` |
| 计划与配送 | `make_plan`、`pickup_item`、`deliver_item` |

## 记忆、快照与会话回放

长期记忆保存经历和偏好摘要。安装 Chroma 时使用持久化索引，否则从记录重建词袋向量并计算余弦相似度。回放会还原每轮前后的世界状态、输入、工具调用、回复与情绪，无需重新请求模型。

```bash
python -m homemate.main --offline --session-title "Coffee demo"
python -m homemate.main --list-sessions
python -m homemate.main --replay-session SESSION_ID_OR_PATH
python -m homemate.main --offline --no-record
python -m homemate.main --offline --load-snapshot data/scenarios/last_snapshot.json
```

将 `SESSION_ID_OR_PATH` 换成列表中的会话编号或文件路径。先按 `F5` 再加载默认快照。`--no-record` 关闭会话记录，无界面命令另有 `--no-memory` 和 `--reset-memory`。本地 `data/` 目录由 Git 忽略，分享回放前请检查是否含个人对话。

## 无图形界面的评测

在 macOS 或 Linux 上可直接测试一条指令。PowerShell 先设置 `$env:HOMEMATE_USE_MOCK_LLM="1"`，再执行从 `python` 开始的部分。

```bash
HOMEMATE_USE_MOCK_LLM=1 python -m homemate.demo_cli sad "Set the thermostat to 24 degrees, brew coffee, and dim the bedroom lamp" --owner-room bedroom --seed 7 --no-memory
python -m homemate.demo_runner --only tired_coffee --verbose --json out/demos.jsonl
python -m homemate.robot
python -m homemate.eval --only s02_coffee_tired --verbose
python -m homemate.eval --json out/eval_baseline.jsonl
```

评测支持 `--tag` 过滤场景。分别添加 `--no-planner`、`--no-memory`、`--no-emotion` 可比较关闭规划、记忆或情绪注入后的变化。`--use-llm` 会调用 Claude，`--judge` 会请求额外的定性评分。评分独立于规则验收。参见[本次离线记录](results/README.md#二维交互与自动化测试)。

运行 `python -m homemate.scripts.snapshot` 可重新生成本文的二维示例截图。安装 Pillow 后，`python -m homemate.scripts.gif_demo` 可生成二维演示动图。两个脚本向 `docs/images/` 写入文件，使用预设场景。无界面任务的通过情况请以评测记录为准。
