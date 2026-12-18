# HomeMate 单机器人多智能体实验

[项目首页](../../README.md) · [源码](../../homemate/team/) · [下载中文演示](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-MultiAgent.mp4) · [逐次记录](trials.csv) · [汇总](summary.json) · [测试记录](tests.txt) · [复现步骤](#复现步骤)

**任务是“请找到白色咖啡杯，送到客厅桌上”。** 同一个 MuJoCo 机器人依次完成寻找、分辨、抓取、运送和放置。六个软件智能体共享状态，只有一个执行器可以下发动作。实测范围限于两处已标定台面和一个交付点，STM32H743 使用软件在环控制器，未连接实机。

**最有用的变化是让机器人在证据矛盾时再看一眼。** 仅增加分工或搜索记忆，十个场景的达标数都停在 8。加入复核后，机器人放弃抓取一只外形相似的密封罐，又找回了暖光下被误拒的白杯，达标数升到 10。四组都完成的五次配送中，完整系统平均多用 4.32 秒仿真时间。

[![六轴机器人第二次抓取、抬升和运送白杯](../media/HomeMate-MultiAgent-preview.gif)](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-MultiAgent.mp4)

## 四组对照

每组按相同次序运行 10 个场景。每个场景重置物理世界，C、D 组各有独立的空数据库，在本组任务之间保留历史。A 组使用同一个新的执行器、安全检查和规划接口，便于隔离决策逻辑的变化。所有组都加载同一份 Qwen、CLIP、PointNet++ 和三个交叉注意力融合头，采用相同的控制周期、目标、干扰物、故障注入和预算。动作会改变机器人所在位置、观察视角和采样次数。各组独立调用随机运动规划器，图像和轨迹不保证逐帧相同。

| 组别与增量 | 任务达标 | 正确送达 | 有效抓起 / 尝试 | 无目标误抓 | 抓空后恢复送达 | Qwen 调用 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A 单智能体 ReAct | 8/10 | 5/6 | 5/6 | 1/2 | 1/1 | 20 |
| B 加入导航、感知与操作分工 | 8/10 | 5/6 | 5/6 | 1/2 | 1/1 | 10 |
| C 加入 SQLite 共享记忆 | 8/10 | 5/6 | 5/6 | 1/2 | 1/1 | 3 |
| D 加入反思和第二视角 | **10/10** | **6/6** | **6/7** | **0/2** | 1/1 | 2 |

- **任务达标**分别按六次可交付任务正确送达、两次无目标任务不伸爪并报告未找到、连续抓空两次后安全撤回、驱动联锁后停机计分。10/10 中有四次的正确行为是停止或拒抓。
- **正确送达**只计六次可交付任务。抓起后要靠双指持续夹持并在客厅桌面稳定放置。记录里的 `delivered` 表示物理放置完成，评分还要核对物体类别和取物台面。A、B、C 的密封罐都放稳了，均计误送。
- **有效抓起率**在六个可交付场景中按实际尝试计数。A 到 D 为 83.33%、83.33%、83.33%、85.71%。被感知拒绝、从未伸爪的白杯计配送失败，不计一次抓取尝试。**无目标误抓率**按两个无白杯场景中发出抓取的次数计，两例中每次误抓都实际抬升并误送了罐子。
- **恢复**只统计单次扰动、仍可完成的任务。另有一次连续注入两次偏差，四组均达到重试上限后收臂。如果把两种扰动都计入，四组都只有 1/2 最终送达。

![四组任务达标、送达、误抓、模型调用和同任务耗时](comparison.png)

### 十个场景逐项核对

| 顺序 | 场景 | A、B、C 的结果 | D 的结果 |
| ---: | --- | --- | --- |
| 1 | `nominal` 厨房白杯，边桌有苹果 | 送达 | 送达，记住厨房 |
| 2 | `recovery` 推车、苹果与白杯混放，首次抓取偏离 72 mm | 抓空后送达。A、B 绕行，C 先搜厨房 | 先搜厨房，抓空后重新测量并送达 |
| 3 | `near` 杯子改在边桌 | 送达。C 先去了厨房 | 先去厨房，再回边桌后送达 |
| 4 | `latch` 带侧扣的密封罐 | **误抓并误送** | 复核后拒抓，继续搜完厨房 |
| 5 | `short` 同一布局的短把白杯 | 送达 | 送达 |
| 6 | `occluded` 前景遮挡、复杂光照和纸盒混放 | 送达 | 换视角后送达 |
| 7 | `warm` 暖色侧光 | **漏掉白杯** | 换视角后送达 |
| 8 | `missing` 只有干扰物 | 不抓，报告未找到 | 不抓，报告未找到 |
| 9 | `retry_limit` 两次注入抓取偏差 | 停止重试，撤回 | 停止重试，撤回 |
| 10 | `interlock` 行进中注入驱动故障 | 联锁停机 | 联锁停机，无机械臂轨迹 |

### 两次改变结果的复核

[上次相似物体实验](../ablation/README.md)暴露过同一只带侧扣的密封罐。本次有意复用这个已知难例。正面视觉把白杯分数打到 85.48%，超过 80% 的分类阈值。点云显示侧面凸起的高度跨度只有 10.58 mm，触发复核。换角度后融合模型分数降至 18.06%，尽管整幅图像的 CLIP 白杯分数仍有 99.26%，机器人还是拒绝了抓取。相同布局的短把白杯测得 41.42 mm，正常送达。

![密封罐的两个实际 RGB 视角和分类结果](latch.png)

暖光例中，正面白杯分数有 97.99%，但白色点占比只有 47.92%。复核后白色点占比达到 61.5%，通过了同一个 60% 颜色阈值。机器人用新点云重新估计位姿并执行抓取。

![暖光白杯的两次观测与颜色检查](warm.png)

**额外的静态感知检查**使用独立种子 609251 重新生成 20 对短把杯和带扣罐，覆盖常规、遮挡、变光、混放和三种干扰同时出现的布局。台面前固定停车，相同正面观测分别计算原始准入和按需复核后的准入，12/40 触发第二视角。白杯接纳数从 19/20 变为 20/20，罐子误接纳都是 0/20。这里只验证感知和复核，未执行抓取，不计入闭环成功率。[逐例分数](probe.json) · [52 帧无损输入和输出](probe.zip)

### 时间和资源

| 组别 | 共有送达任务均时 | 全部任务均时 | 单帧感知中位数 | Qwen 单次中位数 | 每轮平均决策 | 每任务 CPU 时间 | 每任务墙钟时间 | 峰值 RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 83.44 s | 62.07 s | 483 ms | 1184 ms | 427.34 ms | 18.80 s | 20.42 s | 2385 MiB |
| B | 83.25 s | 61.97 s | 515 ms | 1017 ms | 216.53 ms | 16.57 s | 19.38 s | 2371 MiB |
| C | 87.51 s | 64.10 s | 422 ms | 2024 ms | 110.52 ms | 14.62 s | 17.11 s | 2372 MiB |
| D | 87.76 s | 64.52 s | 519 ms | 1746 ms | 58.30 ms | 15.86 s | 19.94 s | 2374 MiB |

前两列用仿真时钟。共有送达只取 `nominal`、`recovery`、`near`、`short`、`occluded`。全部均时包含提前失败和联锁。其余时间用主机时钟，四个工作进程共享 CPU，期间还运行了回归测试。单帧感知包括实例处理、融合、整图 CLIP 和形状检查，排除渲染、传输与点云反投影。决策时间从调度图开始到进入授权前，含必要的 Qwen 调用，排除实际动作。CPU 和墙钟排除进程开始时模型与规划器的初始化，峰值 RSS 按工作进程累计。没有测量功耗或硬件实时性。

D 组 63 个动作里仅两次需要 Qwen，其余 61 次只有一个合法候选。A 组有 20 次需要 Qwen。决策耗时的主要差别来自调用次数。D 组拍摄 20 帧，其中 5 帧是复核视角，A 组拍摄 16 帧。**分工减少了语言模型调用，搜索记忆有时增加行程。** 共享记忆让第二轮少用 11.85 秒，却让第三轮多用 33.15 秒。

![厨房记忆在两个连续任务上的收益和代价](memory.png)

**实验限制**　四组是逐层添加功能的对照，D 同时增加了复核规则、观察动作和第二台虚拟相机。十个场景共享固定顺序，记忆让相邻任务有关联。已知难例参与了复核规则设计，不能将 8/10 到 10/10 的差值归因于智能体数量、交叉注意力或某个模型，也无法据此估计实际家庭环境的误抓率。另起空数据库重复 D 组，十次工具序列、终态与原组一致，最大仿真时间差为 0.10 秒。[复测原始记录](repeat-D.zip) 单列，未计入四组主结果。

## 六个智能体怎样协作

![六个角色、顺序和依赖](agents.png)

[LangGraph 调度](../../homemate/team/agents.py)每个 ReAct 回合按顺序传递结构化状态。A 仅启用主管与公共安全入口，B、C 加入前三个领域角色，D 执行全部六个角色。主管共用一个本地语言模型，其他角色使用可检查的算法和规则。六个角色运行在同一进程内。

| 角色 | 可读信息与决策 | 实现 |
| --- | --- | --- |
| 导航 | 从合法目的地提议搜索顺序，发现障碍后提议绕行 | [ROS 2 Action 与 A*](../../homemate/team/navigation.py)、[NavFn C++ 接口](../../homemate/team/navfn.cpp) |
| 感知 | 提议拍摄、复看或采用唯一目标。将整图语义与局部点云证据分开保留 | [相机标定与形状测量](../../homemate/team/perception.py)、[空间对齐融合](../../homemate/ablation/perception.py) |
| 操作 | 根据持物、抓空、位姿和夹爪行程提议抓取、撤回或放置 | [双指抓取与恢复](../../homemate/autonomy/arm.py)、[MoveIt 2 规划](../../homemate/manipulation/planner.py) |
| 反思 | 分析当前帧与最近事件。证据不足时请求新视角，对不一致目标放弃抓取 | [复核规则](../../homemate/team/agents.py)、[切换视角](../../homemate/team/runtime.py) |
| 主管 | 只接收任务、最近四条工具观察和合法选项。多选时用 Qwen2.5-0.5B-Instruct ONNX INT8 比较下一动作的分数，单选直接执行 | [受约束的 ReAct](../../homemate/autonomy/react.py)、[Qwen](../../homemate/autonomy/qwen.py) |
| 安全 | 检查动作归属、时间戳、驱动联锁、抓取几何和预算。每条许可只允许执行一次 | [安全仲裁](../../homemate/team/safety.py)、[H743 软件在环](../../homemate/autonomy/firmware.py) |

### 共享记忆和运动接口

- [SQLite 世界模型](../../homemate/team/memory.py)用目标哈希区分任务，`episodes` 记录结果和取物台面，`facts` 记录步骤、角色、观测时间、视角、语义分数和障碍等。主管不会拿到场景名或试验标签。最近两次任务内相同目标的最近物理送达可改变搜索顺序。未完成任务不提供位置提示。传感器误识别也可能污染这条记忆，例如 C 组送错罐子后仍记下了边桌。旧抓取位姿不入库。
- [感知数据流](../../homemate/rgbd/transport.py)校验同一时戳和光学坐标系的 RGB、32FC1 深度、CameraInfo 和 PointCloud2。448 × 448 图像通过 Open3D 反投影。CLIP 图像特征和 PointNet++ MSG 局部点群做双向交叉注意力，三个种子 377、811、1613 的分类概率取平均。沿用[已训练权重](../../homemate/ablation/weights/)，本轮未重新训练。要求唯一候选、白杯分数至少 0.80、白色点占比至少 0.60 和可用位姿。
- 首次识别失败但整图 CLIP 通过且白杯分数至少 0.50，或首次通过但凸起不足 30 mm、出现多个高分候选、整图不支持或分数低于 0.95 时，D 组可以复核。停车后切换到横向间距 192 mm、高出 82 mm 的斜视相机。切换时清除抓取位姿，原中心只用于核对身份。若两次都定位成功，中心偏差须在 18 mm 内。第二视角要求凸起至少 30 mm，若测到了足够的顶部点，暗色点占比还须达到 50%。没有通过就拒抓。这里用的是针对当前杯型的几何启发式规则。
- ROS 2 Jazzy 在独立的 `/homemate_sim_<uuid>` 命名空间内运行。`compute_path_to_pose` 使用 `nav2_msgs/action/ComputePathToPose`，本地服务端先生成 HomeMate 四邻域 A* 路径，再用 Nav2 NavFn 的 `calcNavFnAstar` 核验网格起终点可达性。底盘跟踪四邻域路径，并用 LaserScan 更新禁行格。未启用完整 Nav2 生命周期管理、定位和控制服务器。
- `team/proposal` 传递绑定步号、角色和时间戳的提案，`team/authorize` 用 Trigger 服务应答。执行器在互斥锁内再次校验许可。一次最多执行 22 个动作、6 帧观察、6 次多选、3 次绕行和 2 次抓取。抓取限制包括夹爪目标间距 84–100 mm、偏航绝对值至多 0.72 rad、倾角至多 5°、杯心高 425–445 mm，以及距台面标定中心至多 60 mm。
- 六轴使用 MoveIt 2、KDL 和 OMPL RRTConnect。ROS 2 底盘控制周期 50 ms，轮子和夹爪由 H743 的 C 控制器及虚拟驱动器闭环响应。只允许在物体仍受桌面支撑、两指均未夹持的情况下自动撤回重试。底层联锁、CRC、确认序号和最终停机另行检查。时间戳基于仿真时钟，模型推理期间仿真暂停。互斥与许可用于进程内协调，未提供硬件急停认证或网络身份认证。

## 演示与原始证据

[67.25 秒 MP4](../media/HomeMate-MultiAgent.mp4?raw=true) 前 6.25 秒介绍分工，随后用[额外空记忆复测](cold.zip)的 20 Hz 记录重绘机械臂、底盘、杯子和推车，42.5 秒起对比两个复核场景、记忆代价和四组结果。画面按步骤加速、在关键帧停留，仪表来自相应采样点。空记忆复测独立于四组主试验，专门覆盖 D 组有历史时绕开的推车。

| [看到推车](detour.png) | [抓空](miss.png) | [重新抓起](lift.png) | [放稳](place.png) |
| --- | --- | --- | --- |
| ![推车](detour.png) | ![第一次抓偏](miss.png) | ![双指夹持](lift.png) | ![放回桌面](place.png) |
| 激光在 0.529 m 处命中障碍，避开网格 (10, 4) | 注入 72 mm 偏差，两指无夹持力 | 重新观测后抬升约 138.2 mm | 桌面支撑约 1.57 N，位置误差约 0.48 mm |

四组主记录可分别下载 [A](runs-A.zip)、[B](runs-B.zip)、[C](runs-C.zip)、[D](runs-D.zip)。每个压缩包保留 `result.json`、`plans.json`、`trace.jsonl` 和 `inputs/` 无损 RGB-D。C、D 另有 SQLite 逻辑导出 `world.json`。深度用浮点位模式差分压缩，按内参还原点云后校验原始 RGB、深度、坐标和颜色的 SHA-256。

[独立核查程序](../../homemate/team/audit.py)按先后重建合法选项、建议、许可与路径，核对 H743 确认序号、ROS 2 帧计数和 MoveIt 轨迹跟踪。要求抬升至少 100 mm，搬运期间两指接触力各至少 1 N、倾角不超过 10°。放置后需至少 10 个采样点由桌面独立支撑，水平误差在 25 mm 内，杯身倾角不超过 4°。场景类别只用于仿真布置与事后评分。扰动、接触力、物体姿态和支撑状态由仿真器提供，不能用于证明真实传感器与执行器已完成验证。

## 复现步骤

在仓库根目录操作。仅复核归档结果可使用 Python 3.12 和 NumPy，无需下载视觉或语言模型。

```bash
python -m homemate.team.report
python -m homemate.team.probe
sha256sum -c docs/team/SHA256SUMS
```

运行新仿真使用 Linux x86-64、EGL、C99 和 C++17 编译器、Micromamba。首次下载并校验约 156 MB 的 CLIP 文件与约 519 MB 的 Qwen 文件。已存在的 MoveIt 环境也需要补齐 [Nav2 的两个包](../../environment-moveit.yml)以及 [Python 依赖](../../requirements-team.txt)。

```bash
micromamba create -y -p "$PWD/runs/moveit" -f environment-moveit.yml
PY="$PWD/runs/moveit/bin/python"
"$PY" -m pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu
"$PY" -m pip install -r requirements-team.txt pytest
export MUJOCO_GL=egl AMENT_PREFIX_PATH="$PWD/runs/moveit"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 LP_NUM_THREADS=1
export ROS_AUTOMATIC_DISCOVERY_RANGE=OFF LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false
"$PY" -m homemate.embodied.fetch
"$PY" -m homemate.autonomy.qwen
"$PY" -m homemate.team --mode D --scenario recovery --out runs/team-demo
"$PY" -m pytest -q tests/test_team.py
```

D 组再次使用同一 `--out` 会读取上次的记忆。希望再次空记忆运行时更换目录。`--policy rules` 只用于不加载 Qwen 的快速试验，正式对照需要默认的 Qwen 策略。`--goal` 只适用于已标定的白杯配送，不支持任意家务指令。

完整对照可顺序执行，也可将四组置于不同 ROS_DOMAIN_ID 的独立进程并行执行。以下命令使用新的输出目录，保留原归档。`--infer` 会重跑感知、语言多选和原生 NavFn 检查。静态检查单独运行。

```bash
RUN="$(mktemp -d "$PWD/runs/paired-team-XXXXXX")"
for mode in A B C D
do
  "$PY" -m homemate.team --mode "$mode" --scenario all --out "$RUN/main"
done
"$PY" -m homemate.team --mode D --scenario recovery --out "$RUN/cold"
"$PY" -m homemate.team --mode D --scenario all --out "$RUN/confirm"
"$PY" -m homemate.team.report --pack "$RUN" --out "$RUN/report" --infer
"$PY" -m homemate.team.probe --capture --out "$RUN/probe" --infer
```

使用发布的记录重新推理和制作演示需要 FFmpeg 与 Noto Sans CJK 字体。视频脚本按已发布的冷启动场景编排，将重新写入本地演示文件和截图。

```bash
"$PY" -m homemate.team.report --infer
"$PY" -m homemate.team.probe --infer
"$PY" -m homemate.team.replay
"$PY" -m homemate.team.video
```
