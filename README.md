# HomeMate

HomeMate is a **simulated home companion robot** developed for MIE1077
(Artificial Intelligence for Robotics III), University of Toronto, 2026.
It combines emotion-aware conversation, tool-using language agents, mobile-robot
planning, and simulated smart-home control in a 2D Pygame apartment.

A typical request is: **“I'm tired. Brew some coffee.”** The robot searches for
the owner, reads an emotion, responds empathetically, navigates to the kitchen,
and starts the simulated coffee maker. Multi-device requests, room scanning,
cleaning coverage, item delivery, and exploration are also exposed as tools.

The project is simulation only: devices, mapping sensors, movement, and physical
interaction are modeled in software. A webcam and microphone can provide real
perception input; deterministic mocks support development without hardware or
LLM API calls.

## Quick start: offline demo

Run commands from the repository root. Use Python 3.10+; Python 3.12 is a
reasonable starting point for the optional vision/audio dependencies.

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-minimal.txt
python -m homemate.main --offline
```

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-minimal.txt
python -m homemate.main --offline
```

`--offline` selects MockLLM, mock emotion, and a stationary owner. No API key or
webcam is required for this demo. Press `Enter`, type a request in English, and
press `Enter` again. Press `1`–`6` to change the injected emotion.

For a reproducible, automatically started example:

```bash
python -m homemate.main --script tired_coffee --auto-run
```

The minimal requirements include Pygame, NumPy, Anthropic's SDK, python-dotenv,
and pytest. They omit OpenAI, camera/DeepFace, speech, vector-database,
LangGraph, and MCP dependencies. The core headless mock paths also work without
installing the GUI or API libraries because optional dependencies are lazy-loaded.

## Architecture and execution flow

```text
Text input / microphone -> agent + memory -> tool selection
                              |                  |
Webcam / mock / speech -> emotion                v
                                       shared tool dispatcher
                                                |
                                planning + robot controller
                                                |
                                   apartment + simulated IoT
                                                |
                                 Pygame / trace / session log
```

| Component | Implementation and responsibility |
| --- | --- |
| World | `world/`: 24 × 16 tile apartment with living room, kitchen, bedroom, bathroom, walls, doors, owner, robot, and IoT state |
| Perception | `perception/emotion.py`: OpenCV + DeepFace or injectable mock; `speech_emotion.py`: optional voice-emotion classifier |
| Cognition | `cognition/`: Claude streaming tool loop, OpenAI agent, optional LangGraph loop, deterministic MockLLM |
| Task planning | `planning/react.py`: deterministic keyword-based decomposition and execution of multi-step requests |
| Navigation | `planning/navigator.py`, `costmap.py`: grid A* and cost-aware planning; `search.py`: room-search policy |
| Robot control | `robot/`: owner belief, coverage scanning/cleaning, occupancy mapping, frontier exploration, route optimization, motion metrics, and dynamic path tracking |
| Actions | `action/skills.py`: skills executed through `cognition/tools.py::dispatch_tool` |
| Memory | `memory/`: persisted episodes, profile summaries, and semantic retrieval with optional Chroma |
| UI / voice | `main.py`, `ui_*.py`, `stt.py`, `tts.py`: Pygame panels, microphone transcription, and spoken replies |
| Sessions | `session/`, `world_snapshot.py`: before/after world snapshots, tool traces, session storage, and turn replay |
| Evaluation | `eval/`: 20 scenarios, rule-based criteria, ablations, JSONL export, optional LLM judge |
| MCP | `mcp/server.py`: the same 17 tools exposed to MCP clients in a separate process |

For the coffee example, the agent finds the owner, reads the detected emotion,
speaks, navigates to the coffee maker, and actuates it. Tool results return to the
agent so it can choose subsequent steps. The UI animates planned paths and
updates device progress; headless execution updates the simulated state directly.

The offline `ReActPlanner` is deliberately deterministic and keyword-based.
It is useful for reproducible demonstrations and ablations; it is not an LLM
reasoning engine. Live agents choose tools through their model-driven loops.

## Live models, camera, and voice

Install the full dependency set when using these integrations:

```bash
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` (`cp .env.example .env` on macOS/Linux,
`Copy-Item .env.example .env` in PowerShell), then fill in the relevant keys.
`.env` is ignored by Git.

### Agent selection

The agent factory selects the backend in this order:

1. MockLLM when `HOMEMATE_USE_MOCK_LLM=1` or the UI's mock/offline flags apply.
2. LangGraph when `HOMEMATE_USE_LANGGRAPH=1` and an Anthropic key is present.
3. OpenAI when `OPENAI_API_KEY` is present and `ANTHROPIC_API_KEY` is empty.
4. The standard Claude agent otherwise.

If both API keys are set, Claude is selected unless mock or LangGraph selection
applies. An OpenAI key can still be used for speech services. The UI and demo CLI
have mock fallback handling when agent initialization fails; inspect the status
or tool trace to confirm which backend actually ran.

```bash
# Live agent, injected emotion: isolates conversation from camera setup
python -m homemate.main --mock-emotion

# Live agent + webcam (camera index defaults to 0)
python -m homemate.scripts.list_cameras
python -m homemate.main --camera-index 0

# Optional LangGraph loop: set HOMEMATE_USE_LANGGRAPH=1 in your environment
# Requires langgraph and an Anthropic key
python -m homemate.main --mock-emotion

# Small Anthropic connectivity check (makes an API request)
python -m homemate.scripts.live_check
```

The Claude loop streams speech text into the dialogue panel. The OpenAI,
LangGraph, and mock agents return complete turns instead.

### Emotion and speech

Supported application emotion labels are `happy`, `sad`, `angry`, `surprised`,
`neutral`, and `tired`. Press `w` to cycle mock, camera, and speech input modes.
Emotion sensing is tied to the robot finding/being in the same room as the owner.

- **Camera:** OpenCV captures frames and DeepFace classifies facial emotion.
  The first real read may download model weights. The requirements constrain
  OpenCV to `<5` because the code relies on bundled Haar cascade files.
- **Voice input:** press `s` to start recording, then `s` again to stop and
  transcribe using OpenAI Whisper (`whisper-1`). This requires an OpenAI key,
  audio dependencies, microphone access, and network access.
- **Speech emotion:** start with `--speech-emotion` to analyze recorded audio
  with the optional Transformers/PyTorch classifier. It reuses the voice-input
  recording; this is separate from speech transcription.
- **Spoken output:** TTS prefers OpenAI `tts-1` when an OpenAI key is configured,
  with platform speech fallback on macOS/Windows. Without a supported speech
  backend it can remain silent.

`--offline` controls the agent, emotion source, and owner movement. It does not
disable separately configured speech services; an existing OpenAI key can still
be used by TTS.

## Pygame controls and demo options

The blue robot and green owner move within the apartment. The sidebar offers
dialogue, tool trace, memory, device state, and replay views.

| Key | Action outside the text input field |
| --- | --- |
| `Enter` | Open input; press again to submit |
| `1`–`6` | Inject happy, sad, angry, surprised, neutral, tired in mock mode |
| `w` | Cycle emotion source |
| `s` | Start/stop microphone recording |
| `Tab` | Cycle sidebar panels |
| `d` / `a` / `m` / `i` / `v` | Show dialogue / action trace / memory / devices / replay |
| `PageUp` / `PageDown` | Scroll dialogue |
| `p` | Toggle replay mode |
| `[` / `]` | Previous/next replay turn |
| `F5` / `F9` | Save/restore the default world snapshot |
| `F2` | Send the replanning demonstration request |
| `r` | Reset the scenario |
| `c` | Clear persisted long-term memory |
| `Esc` | Quit; while typing, cancel the input field |

Useful launch options:

```bash
python -m homemate.main --help
python -m homemate.main --offline --owner-room bedroom --emotion tired --seed 7
python -m homemate.main --list-scripts
python -m homemate.main --script wind_down --auto-run
python -m homemate.main --replan-demo
python -m homemate.main --fullscreen
```

`--replan-demo` uses mock cognition/emotion but lets the owner wander to exercise
path tracking. `--freeze-owner` keeps the owner stationary independently of
other mock settings.

| Built-in script | Demonstration |
| --- | --- |
| `tired_coffee` | Find the tired owner and brew coffee |
| `sad_talk` | Emotional check-in without device actuation |
| `wind_down` | Dim bedroom lamp, play calm music, close bedroom curtains |
| `multi_comfort` | Set thermostat, brew coffee, dim bedroom lamp |

Scripts pin the seed, owner room, and emotion and force mock cognition/emotion
with a stationary owner. Add `--auto-run` to submit the script's message on startup.

## Devices and robot tools

The default network contains **11 devices of 9 kinds**. The bathroom exists for
navigation/search but has no registered IoT device in the current default world.

| Device ID | Role |
| --- | --- |
| `curtain.living_room`, `curtain.bedroom` | Open/close curtains |
| `lamp.living_room`, `lamp.bedroom` | Switch lighting and adjust brightness |
| `toaster.kitchen` | Simulated toasting cycle |
| `coffee.kitchen` | Simulated brewing cycle and cup count |
| `thermostat.living_room` | Temperature control |
| `tv.living_room` | TV state/channel control |
| `speaker.bedroom` | Audio playback and volume |
| `fan.bedroom` | Fan state/speed |
| `lock.front_door` | Simulated door lock |

Device actions and parameters are defined by each class in `world/iot.py`.
`list_devices` reports available state/actions; `set_device` validates and applies
an action through the shared skill layer.

| Tool group | Tools |
| --- | --- |
| Navigation and search | `navigate_to_room`, `navigate_to_device`, `find_owner`, `look_around` |
| Perception and dialogue | `read_emotion`, `speak` |
| Device control | `list_devices`, `set_device` |
| Coverage and exploration | `scan_room`, `clean_room`, `explore_frontier` |
| Robot state and routing | `get_robot_state`, `plan_device_route`, `visit_devices` |
| Task planning and delivery | `make_plan`, `pickup_item`, `deliver_item` |

Coverage and cleaning operate on grid waypoints; delivery models item carrying
in simulation. Occupancy/frontier mapping uses a simplified range-limited sensor
model over the apartment. These features demonstrate planning and control, rather
than physical sensing or manipulation.

## Memory, snapshots, and session replay

Long-term memory stores episodes and a profile summary under `data/memory/`.
Relevant episodes can be retrieved into the agent prompt. When Chroma is
installed it provides a persisted index; otherwise a standard-library hashed
bag-of-words/cosine index is rebuilt from the stored episode log.

Sessions are recorded by default under `data/sessions/`. A turn records the user
message, before/after world states, tool trace, spoken output, and emotion.
Replay steps through recorded turns/world states rather than rerunning LLM calls.

```bash
python -m homemate.main --list-sessions
python -m homemate.main --replay-session SESSION_ID_OR_PATH
python -m homemate.main --offline --session-title "Coffee demo"
python -m homemate.main --offline --no-record
python -m homemate.main --offline --load-snapshot data/scenarios/last_snapshot.json
```

`F5` writes the default snapshot to `data/scenarios/last_snapshot.json`; `F9`
restores it. Runtime data under `data/` is ignored by Git. Use `--no-memory` in
the headless CLI to avoid persistent memory, or `--reset-memory` to clear it
before the run. In the UI, `c` clears memory.

## Headless demos and evaluation

### Single request

```bash
# macOS / Linux; no GUI or camera needed
HOMEMATE_USE_MOCK_LLM=1 python -m homemate.demo_cli sad \
  "Set the thermostat to 24 degrees, brew coffee, and dim the bedroom lamp" \
  --owner-room bedroom --seed 7 --no-memory
```

In PowerShell, set `$env:HOMEMATE_USE_MOCK_LLM="1"` before invoking the same
Python module. The CLI prints tool inputs/results, dialogue, and final robot room.
Its emotion argument is injected through a mock detector even with a live agent.

### Reproducible checks

```bash
python -m homemate.demo_runner
python -m homemate.demo_runner --only tired_coffee --verbose --json out/demos.jsonl
python -m homemate.robot
python -m homemate.eval
python -m pytest tests/ -q
```

The demo runner executes the four built-in scripts headlessly. The robot benchmark
prints coverage costs, planner comparisons, multi-device route ordering, and
owner-belief updates. Tests cover planning, IoT, memory, agents, sessions,
snapshots, MCP, evaluation, and UI helpers.

The evaluation suite contains 20 scenarios spanning individual device requests,
multi-action routines, and emotional check-ins. Rule-based criteria determine
pass/fail; optional judge scores provide an additional qualitative assessment.

```bash
python -m homemate.eval --no-planner
python -m homemate.eval --no-memory
python -m homemate.eval --no-emotion
python -m homemate.eval --only s02_coffee_tired --verbose
python -m homemate.eval --json out/eval_baseline.jsonl

# Live Claude evaluation / qualitative judge: API calls required
python -m homemate.eval --use-llm
python -m homemate.eval --judge
```

`--no-planner` selects MockLLM's legacy keyword path. `--no-memory` disables the
memory store. `--no-emotion` skips scenario emotion injection. `--tag` filters by
scenario tag. The evaluation CLI's `--use-llm` path targets Claude; it does not
follow the UI agent factory's OpenAI selection.

Verified locally on 2026-10-24 with the checked-in code:

| Offline check | Result |
| --- | --- |
| Baseline evaluation | 20/20 scenarios, 109/109 criteria; 5.95 average tool calls |
| Built-in demo batch | 4/4 scripts; 28 total tool calls |
| Robot benchmark | Completed successfully |

These are deterministic mock/simulation results. They do not measure live-model
reliability, real-world navigation, or emotion-recognition accuracy. LLM judge
scores are additive and do not change the rule-based scenario pass/fail result.

## MCP server

With the optional `mcp` dependency installed:

```bash
python -m homemate.mcp.server
```

The server exposes the shared 17 tool schemas through a stdio MCP interface.
Configure a client to launch `python -m homemate.mcp.server` with this repository
as its working directory and the appropriate Python environment. The server
runs its own simulated world in a separate process; it does not control an
already-open Pygame window.

## Configuration reference

| Environment variable | Default / behavior |
| --- | --- |
| `ANTHROPIC_API_KEY` | Claude credential |
| `OPENAI_API_KEY` | OpenAI agent credential; also used for Whisper and OpenAI TTS |
| `HOMEMATE_MODEL` | Claude model, default `claude-sonnet-4-6` |
| `HOMEMATE_OPENAI_MODEL` | OpenAI agent model, default `gpt-4o-mini` |
| `HOMEMATE_TTS_VOICE` | OpenAI TTS voice, default `nova` |
| `HOMEMATE_USE_MOCK_LLM` | `1` forces deterministic MockLLM |
| `HOMEMATE_USE_MOCK_EMOTION` | `1` selects mock emotion |
| `HOMEMATE_USE_LANGGRAPH` | `1` selects the optional graph agent when a Claude key is available |
| `HOMEMATE_MEMORY_DIR` | Override `data/memory/` |
| `HOMEMATE_SESSIONS_DIR` | Override `data/sessions/` |

The default model names above are code defaults, not claims about service
availability. `.env.example` contains the common credential/model settings;
additional flags can be added to `.env` or exported in the shell.

## Repository guide

```text
homemate/
  main.py                 Pygame application and animation loop
  config.py               Grid, colors, environment flags
  ui_options.py           CLI parsing and demo launch options
  ui_devices.py           Device-panel helpers
  ui_trace.py             Tool-trace presentation
  demo_cli.py             Headless single-turn demo
  demo_scripts.py         Four reproducible demo definitions
  demo_runner/            Batch script runner and JSONL output
  cognition/              Claude, OpenAI, LangGraph, mocks, shared tool schemas
  perception/             Facial and speech emotion detection
  planning/               A*, costmaps, search policy, task decomposition
  robot/                  Controller, belief, coverage, mapping, routing, tracking
  action/                 Robot skills
  world/                  Apartment, entities, simulated IoT
  memory/                 Episodes, profile, semantic retrieval
  session/                Session persistence and replay controller
  world_snapshot.py       World-state serialization/restoration
  stt.py / tts.py          Speech input/output
  eval/                   Scenarios, criteria, runner, optional LLM judge
  mcp/                    Standalone MCP tool server
  scripts/                Camera listing, API check, screenshot/GIF generation
 tests/                    Automated regression tests
 requirements-minimal.txt Lightweight GUI/mock development dependencies
 requirements.txt         Full integrations and test dependencies
 .env.example             Credential/configuration template
```

### Extending the project

- **Add a tool:** implement a method in `action/skills.py`, register its schema
  and dispatch branch in `cognition/tools.py`, and add relevant tests. MCP reads
  the shared schemas/dispatcher automatically.
- **Add a device:** subclass `IoTDevice` in `world/iot.py`, implement actions,
  register it in `IoTNetwork.default()`, and add UI rendering if needed.
- **Add a mock task:** extend keyword routing/decomposition in `planning/react.py`
  and the executor's step dispatch. Keep this path deterministic.
- **Add an evaluation case:** update `eval/scenarios.py` and compose criteria
  from `eval/criteria.py`; adjust the scenario-count assertion intentionally.
- **Change memory:** preserve backward-compatible record loading and update the
  searchable episode text if new fields should participate in retrieval.

### Demo assets and troubleshooting

Screenshot/GIF assets are generated locally rather than included in this checkout:

```bash
python -m homemate.scripts.snapshot
python -m homemate.scripts.gif_demo
```

The scripts write under `docs/images/`; GIF generation also needs Pillow
(`python -m pip install Pillow`). These are scripted illustrations, while the
built-in demo runner is the headless check for agent-driven scenarios.

- **No webcam emotion:** check camera permissions and enumerate cameras; use
  `--camera-index` to choose the built-in camera instead of a Continuity Camera.
  Use `--mock-emotion` to develop independently of DeepFace/model downloads.
- **Dependency installation fails:** start with the minimal requirements and a
  Python version supported by your platform's binary wheels. On Windows,
  deeply nested TensorFlow files may require OS long-path support.
- **No voice input:** check `OPENAI_API_KEY`, audio dependencies, and microphone
  permission. The minimal install does not include voice dependencies.
- **Unexpected mock behavior:** offline/script flags force MockLLM. Check the
  actual backend/status, credentials, and initialization errors before evaluating
  a live model.
