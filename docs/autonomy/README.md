# HomeMate 自主找杯、避障与抓取恢复

[返回首页](../../README.md) · [直接下载视频](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-autonomy.mp4) · [完整源代码](../../homemate/autonomy/) · [六场景数据包](episodes.zip?raw=true) · [验收结果](suite.json) · [复现实验](#复现实验)

本页记录固定杯径的单目基线。新版本见 [RGB-D、PointNet++ 与自适应抓取](../rgbd/README.md)。

给机器人一个目标，让它在已知公寓内判断杯子在哪里、路是否能走、刚才是否真的抓住了杯子。演示场景同时加入苹果、移动推车和一次偏离杯身的抓取。最终杯子在客厅桌面上独立站稳。

[![自主找杯、避障、抓取重试及落桌的加速回放](../media/HomeMate-autonomy-preview.gif)](../media/HomeMate-autonomy.mp4?raw=true)

MP4 为 H.264、1280 × 720、20 帧/秒、无声，时长 66.05 秒。完整仿真时间为 129.20 秒。行驶和丝杠运动做了加速，视觉与验收时刻有停帧。左侧三维画面由当次运行记录的关节和自由刚体状态重建，小窗显示实际发给 CLIP 的相机帧。右上角为仿真时钟，右侧小图叠加当时的规划路线、车位与推车位置（推车位置仅用于回放）。回放仅用于展示。

## 演示中的关键时刻

| ① 边桌是苹果，换台面 | ② 激光发现移动推车 |
| --- | --- |
| ![车载相机看到苹果](frames/02-inspect.png) | ![推车阻挡原路线](frames/03-brake.png) |
| **③ 更新地图并绕行** | **④ 从图像定位白杯** |
| ![底盘沿新路线绕过推车](frames/05-travel.png) | ![车载 RGB 白杯与分类得分](frames/06-inspect.png) |
| **⑤ 抓空，杯子仍由桌面支撑** | **⑥ 重试成功，双指抬升** |
| ![夹指合拢但未碰到杯子](frames/07-close.png) | ![抬升后双指接触且支撑消失](frames/11-lift.png) |
| **⑦ 保持双侧接触运回客厅** | **⑧ 释放、撤臂并验收** |
| ![夹持搬运](frames/12-carry.png) | ![目标落点及桌面支撑力](frames/13-settle.png) |

## 技术选型与决策过程

| 层次 | 采用的技术 | 选择依据与实现 |
| --- | --- | --- |
| 任务决策 | [受约束的 ReAct](../../homemate/autonomy/react.py)、[Qwen2.5-0.5B-Instruct INT8](../../homemate/autonomy/qwen.py) | CPU 本地运行。把目标、最近四次工具观察和当前合法动作送入模型。取候选字母的下一词元分数，记录原始 logit，按最高分选择一个工具。单一合法动作由程序执行。 |
| 视觉语言模型 | [CLIP ViT-B/32](../../homemate/embodied/vision.py) 与 ONNX Runtime | 用 448 × 448 车载 RGB 图像生成 224 × 224 输入，匹配白杯、红苹果、空台面三条英文描述。白杯排名第一且相对得分至少 0.80 才尝试定位。该分数未经概率校准。 |
| 抓取定位 | [标定相机和圆柱轮廓](../../homemate/autonomy/perception.py) | 利用杯身白色区间两侧的切线、已知直径 84 mm、相机外参和里程计恢复平面坐标。轮廓截断、宽度超限或偏离台面中心超过 60 mm 时拒绝抓取。 |
| 底盘导航 | [四邻域 A*、比例跟踪和激光重投影](../../homemate/autonomy/navigation.py) | 保留路径拐点，允许用新占用格重算路线。前进速度指令上限 0.35 m/s，原地转速上限 1.4 rad/s。 |
| 六轴规划 | [MoveIt 2、KDL、OMPL RRTConnect](../../homemate/manipulation/planner.py) | 停稳后将台面、挡板及场景中的推车包围盒变换到底盘坐标系。从实测关节角求解和规划，检查起终点、碰撞、命名、时序与跟踪误差。切换场景时移除失效的碰撞体。 |
| 物理与控制 | [MuJoCo](../../homemate/autonomy/scene.py)、[接触验收](../../homemate/autonomy/arm.py)、[H743 固件适配](../../homemate/autonomy/firmware.py) | 自由杯质量 160 g，夹指靠摩擦承重。物理步长 1 ms，C 控制周期 5 ms。轮轴与夹指使用电机模型，六轴执行时间参数化的关节轨迹。 |

### 任务如何改变计划

[演示记录](results/recovery.json)包含 13 步工具调用。每一步都保留当时的候选动作、选择来源、起止时间与返回值。模型参与其中 4 次选择，其余 9 步由约束确定。模型看不到场景编号、杯子真值坐标或下一步成功标记。`--goal` 仅支持以白杯配送为目标的提示，目的地固定为客厅桌面。

| 仿真时间 | 观察与处理 |
| --- | --- |
| 0.10–11.05 s | Qwen 先选边桌。白杯相对得分 0.011%，最高类别为苹果。把已查台面移出候选集，改去厨房。 |
| 11.05–15.15 s | 推车以 0.55 m/s 进入通道。首次激光读数 0.529 m，超过硬停车距离但已进入预警区。模型选择短暂等待。复测为 0.475 m，禁止继续等待。 |
| 15.15–34.40 s | 把测得的占用格 `(10, 4)` 加入本轮障碍集合。从 `(9, 4)` 经 `(9, 3) → (10, 3) → (11, 3)` 绕行。厨房相机白杯相对得分 99.81%。 |
| 34.40–48.70 s | 模型选择抓取。测试器给首次末端目标增加 72 mm 横向偏差。夹指合拢后双侧接触为零，厨房台面仍承重 1.57 N，判为抓空。 |
| 48.70–63.10 s | 松开双指，向上撤离后收臂，清除旧坐标并重拍。模型又选择复看一次。再次抓取使用新图像和当前关节角重新规划。 |
| 63.10–81.80 s | 双指接触成立，抬升后杯底高出台面 13.89 cm。杯子没有绑定到机械臂。 |
| 81.80–129.20 s | 持杯返回客厅，放下、松爪、撤离、回收。在最后 10 个采样点确认落桌，水平误差 1.22 mm，桌面承重 1.57 N。 |

**恢复条件**只允许无负载、杯体倾角不超过 4°、台面支撑至少 1 N 且每侧夹指力不超过 0.05 N 的抓空进入撤回流程。整个任务最多 22 步、一次等待、三次绕行、两次抓取。持杯后丢失接触、关节跟踪超限、驱动许可丢失或反馈异常都会终止任务。驱动许可丢失会锁存控制器故障。

## 控制链路

[任务入口](../../homemate/autonomy/__main__.py)创建私有 ROS 2 命名空间，关闭对外自动发现。各阶段按仿真时钟同步推进，模型推理和求解不计入物理时钟。模型只选工具，速度和轨迹由控制程序生成。

| 接口 | 消息 | 用途 |
| --- | --- | --- |
| `cmd_vel`、`odom`、`scan` | Twist、Odometry、LaserScan | 20 Hz 同步控制和反馈。仿真里程计来自底盘位姿。前向激光 13 束，覆盖 ±30°。 |
| `camera/image_raw` | Image，RGB8 | 停车拍照，核对时间戳。只把图像交给视觉模型。 |
| `arm/joint_trajectory`、`joint_states` | JointTrajectory、JointState | 每段六轴轨迹经 ROS 2 收发。仿真器插值执行，核对执行前后关节角。 |
| `gripper/gap_mm`、`gripper/measured_mm` | Float32 | 命令丝杠开度 84–126 mm，反馈两侧编码器估计的载体间距。每侧有 5.5 mm 的模拟衬垫伸出量，开度读数与接触面净间隙有差别。 |
| `h743/status` | UInt32MultiArray | 模式、响应序号、控制周期、故障位、输入标志、CRC 错误数。每次反馈校验许可、序号和时基。 |

**自主运行采用软件在环。** 在 Linux 上用 C99 编译器将 [control.c](../../hardware/HM-H743/firmware/control.c)、[wire.c](../../hardware/HM-H743/firmware/wire.c) 与 [测试接口](../../hardware/HM-H743/validation/simulator.c) 编成共享库。主机每 20 ms 打包指令并送入真实协议解析器。每 5 ms 将 MuJoCo 车轮转角增量换算成编码器计数，双指计数和限位来自虚拟丝杠。四路占空比通过一阶电机模型驱动轮速与夹爪目标。夹指接触力、杯子姿态和桌面支撑由仿真器计算。演示共有 25,828 次控制更新、6,458 帧命令、2,583 组同步反馈，结束时已确认零输出。

**导航和机械臂分别处理障碍。** 底盘把前方 0.54 m 内的有效激光点投影到剩余路径，只对占用在途格的点触发重规划。底层仍保留 0.30 m 硬停车判据。推车按脚本横移 0.60 m 后停住，导航器不读取推车真值。机械臂在停靠时使用仿真几何更新碰撞场景。未验证追踪行人、预测运动、移动底盘同时伸臂或真实传感器噪声。

## 验证与边界

[演示批次](suite.json)和[重复实验](results/repeat.json)都满足以下六项预期。下表为视频所在批次。成功标准随场景变化，六项通过包含三次正确停止。

| 场景与记录 | 仿真时间 | 抓取次数 | 六轴轨迹 | 验收结果 |
| --- | ---: | ---: | ---: | --- |
| [近处白杯](results/near.json) | 66.75 s | 1 | 9 | 边桌偏心 +26 mm，直接送达，落点误差 0.64 mm |
| [远处白杯](results/nominal.json) | 100.20 s | 1 | 9 | 排除边桌苹果，厨房找到白杯并送达，误差 1.25 mm |
| [移动障碍和抓空](results/recovery.json) | 129.20 s | 2 | 13 | 白杯偏心 −14 mm，绕行一次，重新抓取后送达，误差 1.22 mm |
| [目标缺失](results/missing.json) | 34.05 s | 0 | 0 | 苹果和空台面均被排除，返回 `not_found` |
| [连续抓空](results/retry_limit.json) | 68.80 s | 2 | 8 | 两次施加 72 mm 偏差，撤回后返回 `retry_limit` |
| [许可撤销](results/interlock.json) | 1.82 s | 0 | 0 | 注入驱动许可丢失，故障位为 2，返回 `h743_interlock` |

[验证器](../../homemate/autonomy/verify.py)从逐帧数据复查相邻时间戳、固件响应、动作约束、移动障碍、杯子连续运动和接触。运输要求每侧法向力至少 1 N、倾角不超过 10°。本次 498 个运输采样中，最小单侧力 9.95 N，最大倾角 0.43°。最终放置要求误差不超过 25 mm、倾角不超过 4°、速度不超过 0.01 m/s、支撑力至少 1 N 且双指脱离。六场景全部通过也不能估计开放环境的成功率。

### 与固定规则对照

相同推车和偏差场景下，保留 CLIP、运动控制、保护条件和重试上限，只把模型选择改为每次取第一个合法动作。两者均成功完成任务。单次对照展示模型对决策的影响，没有显示模型在速度上的优势。

| 策略 | 工具调用 | 拍照 | 首次遇阻 | 仿真时间 |
| --- | ---: | ---: | --- | ---: |
| [Qwen 受约束选择](results/recovery.json) | 13 | 4 | 等待后绕行，重试前额外复看 | 129.20 s |
| [固定规则](results/rules.json) | 11 | 3 | 直接绕行，按要求重拍一次 | 128.20 s |


### STM32 和自动化测试

- [完整任务串口回放](results/serial-replay.json)使用真实的 [HMBridge](../../hardware/HM-H743/ros2/bridge.py)、两个 rclpy 节点、Linux 虚拟串口与原 C 控制器。按 20 Hz 回放 2,582 条速度命令，根据闭合、释放阶段恢复并续发夹爪目标。4 次目标依次为 84、126、84、126 mm，编码器读数为 84.024、126.000、84.002、126.000 mm。6,458 帧被接收，CRC 错误与驱动故障均为 0，最终回到空闲且输出归零。此项单独检验传输与电机模型，不用回放结果修正演示中的路线。
- 本轮回放的发布最大延迟为 49.384 ms。速度命令上限 0.35 m/s，虚拟电机反馈峰值 0.398 m/s，存在约 13.8% 的超调。连接真实底盘前应复核车轮负载、速度环整定、调度延迟及停车距离。
- [故障注入](results/uart.json)另行验证串口桥面对坏帧、话题过期和断链时的行为。识别 1 个刻意损坏的反馈帧，失联后保持故障锁存，复位后输出保持禁用。主机自测和 Cortex-M7 交叉编译均通过，ELF、BIN 与[已发布文件](../../hardware/HM-H743/firmware/release/)逐字节一致。
- [回归测试记录](results/tests.txt)包含 ROS 2 与 MoveIt 环境 187 项通过、5 个跳过条目。缺少的 CAD、有限元和训练依赖在各自环境中补测，25 项工程测试和 1 项策略测试均通过。[新增测试](../../tests/test_autonomy.py)覆盖越权动作、异常输入、定位、重试次数、失去硬件许可、篡改落桌记录和本地模型全链路运行。
- 三块 PCB 还没有打样、上电或连接实机。H743 接口负责两轮与双指，六轴由 MuJoCo 伺服模型执行。仿真器提供理想位姿、接触检测和几何信息，电机不含完整功率级、力矩饱和或热模型。当前目标限于已知尺寸的白杯与两个已标定的台面，尚未验证任意物品抓取、未知户型或实际急停性能。

## 复现实验

### 只看数据和视频

在仓库根目录运行以下命令。数据检查只需要 Python 3.12 标准库，直接读取压缩包，无需联网、解压或安装 ROS 2。可选的第二条命令在 Linux 上核对媒体与数据文件校验和。

```bash
python -m homemate.autonomy.verify docs/autonomy/episodes.zip
sha256sum -c docs/autonomy/SHA256SUMS
```

[数据包](episodes.zip?raw=true)中每个场景都有 `result.json`、`trace.jsonl`、`plans.json` 和实际采集的 `view-*.png`。未拍照的故障场景没有图片。`result.json` 给出动作候选、分数、工具结果、控制器状态、故障注入与验收指标。`trace.jsonl` 逐帧记录底盘、控制输出、自由刚体、接触、关节与命令。`plans.json` 保存 MoveIt 六轴关节名、时刻、角度和各段终点的最大关节跟踪误差。

### 从源码运行

本轮使用 Linux x86-64、Python 3.12、ROS 2 Jazzy、MoveIt 2.12.4、MuJoCo 3.17.0、ONNX Runtime 1.32.0。主机需有 Micromamba、C99 编译器、Make、支持 EGL 的 OpenGL 驱动。录制另需 FFmpeg（libx264）和 Noto Sans CJK 字体。首次获取两组模型共约 675 MB，之后可离线推理。下载脚本指定模型修订并核对 SHA-256，权重未放进 Git。

```bash
micromamba create -y -p "$PWD/runs/moveit" -f environment-moveit.yml
micromamba run -p "$PWD/runs/moveit" python -m pip install -r requirements-embodied.txt pytest pyserial==3.5
export MUJOCO_GL=egl
PY="$PWD/runs/moveit/bin/python"
"$PY" -m homemate.embodied.fetch
"$PY" -m homemate.autonomy.qwen
"$PY" -m homemate.autonomy --scenario all
"$PY" -m homemate.autonomy.verify runs/autonomy --archive runs/verified.zip
"$PY" -m pytest -q tests/test_autonomy.py
```

模型来源为 [Qwen2.5-0.5B-Instruct 的 ONNX 导出](https://huggingface.co/onnx-community/Qwen2.5-0.5B-Instruct/tree/22942cb7d7ba4cc81bb4673549ca4d4614469b5e)与 [CLIP ViT-B/32 的 ONNX 导出](https://huggingface.co/Xenova/clip-vit-base-patch32/tree/6b7c523703ae26e39be4b03774966f8571c7f523)。缺少模型或校验失败时停止加载。只需复现视频中的实验或固定规则对照时，可分别执行以下命令。

```bash
"$PY" -m homemate.autonomy --scenario recovery --goal "请找到白色咖啡杯，送到客厅桌上。"
"$PY" -m homemate.autonomy --scenario recovery --agent rules --out runs/autonomy-rules
```

单场景仅在配送完成且验收通过时返回 0。`missing`、`retry_limit`、`interlock` 单独运行时预期退出码为 1。`--scenario all` 在六项均符合各自预期时返回 0。OMPL 采样、数值误差和调度可能改变轨迹时长及末位读数。若需重建演示中的精确时刻，使用发布的原始数据包。

### 重建视频与复测串口

```bash
python -m zipfile -e docs/autonomy/episodes.zip runs/published
"$PY" -m homemate.autonomy.replay --episode runs/published/recovery --out runs/HomeMate-autonomy.mp4 --stills runs/frames
ffmpeg -v error -i runs/HomeMate-autonomy.mp4 -f null -
make -C hardware/HM-H743/firmware check
"$PY" hardware/HM-H743/validation/test_ros2.py
"$PY" hardware/HM-H743/validation/replay_mission.py docs/autonomy/episodes.zip
```

回放器同时支持 `--stills-only --stills runs/frames`。最后两个脚本在进程内分配 Linux 虚拟串口，第二个约需 129 秒。交叉编译步骤与独立硬件联调条件见 [H743 手册](../../hardware/HM-H743/README.md)及[验证说明](../../hardware/HM-H743/validation/README.md)。
