# HomeMate 智能技能调度与三组抓取对照

[返回首页](../../README.md) · [下载 70 秒中文视频](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Dispatch.mp4) · [完整代码](../../homemate/dispatch/) · [技术选型](#技术选型) · [逐次数据](trials.csv) · [汇总](summary.json) · [复现实验](#复现实验)

**Llama 3.2-3B 能按配送要求和现场观测选技能，自动组没有多送达一只杯子。** 12 个布局各执行两种配送要求，三种控制方式共 72 次 MuJoCo 闭环测试。每组都送达 18 次、正确拒抓 4 次、执行前拦截 2 次。三组的任务成功率均为 **91.67%**，按全部白杯任务计算的抓取成功率均为 **90.00%**。

自动选择后生成一次抓取动作的 CPU 中位耗时为 **3.030 秒**，固定 SmolVLA 为 **0.895 秒**，固定 Diffusion Policy 为 **8.59 毫秒**。如果只在这台 CPU 上做当前的白杯配送，固定 Diffusion Policy 延迟最低。自动模式适合研究任务偏好怎样影响抓取选择，仍需验证它对其他物品的实际收益。

[![加急配送在边桌使用 Diffusion Policy，在厨房混放场景使用 SmolVLA](intro.png)](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Dispatch.mp4)

**观看演示**　11 秒起看边桌抓取，18.5 秒起看推车避障，30.9 秒起看厨房取杯、运送与落桌，49.4 秒起看失败复盘和结果。视频采用 H.264 和中文字幕，无音轨。无法在线播放时可[查看动图](../media/HomeMate-Dispatch-preview.gif)或[查看夹持特写](lift.png)。

## 哪些情况会改变选择

| 配送要求 | 选 Diffusion Policy | 选 SmolVLA | 未见白杯，未调用 | 任务成功 |
| --- | ---: | ---: | ---: | ---: |
| 加急配送 | 8 | 2 | 2 | 11/12 |
| 轻拿轻放 | 0 | 10 | 2 | 11/12 |

**只改配送要求。** 在十个白杯布局中，两种要求收到相同的 RGB-D 输入。八个布局改变了获选技能。以边桌单杯为例，加急时 Diffusion Policy 得 21.399 分，SmolVLA 得 19.495 分。轻拿轻放时，前者得 18.968 分，后者得 21.549 分。图中给出两次的实际相机画面和分数。数值是 Llama 的下一词元分数，不代表抓稳概率。

![同一相机画面下两种配送要求改变了获选策略](selector.png)

**只改场景。** 加急请求下，暗光边桌正面检出两个物体，主管选择 Diffusion Policy。厨房画面同样偏暗，第二视角检出三个物体，主管选择 SmolVLA。数量和视角同时改变，无法分离各自的贡献。推车由激光测距与导航模块处理，主管没有收到推车或布局标签。

**交换两个选项的顺序。** [离线检查](../../homemate/dispatch/order.py)把 A 改为 SmolVLA、B 改为 Diffusion Policy，说明文字跟随各自技能移动。20 次选择对应 10 条不同的“任务与场景”提示，每条交换顺序后重新推理一次。[结果](order.json)中有 2/20 次反转，分别是 `market-express` 和 `sunset-express`。两次的原始摘要相同，原顺序下 SmolVLA 仅领先 0.124，交换后 Diffusion Policy 领先 2.220。此时全部加急请求都会选 Diffusion Policy。**本批数据中，场景引发的两次切换都对选项顺序敏感。** 该检查只重算选择，未重新执行机械臂，也没有计入任务结果。

![暗光边桌与厨房混放的两次加急选择及顺序敏感性](market.png)

## 如何计算成功率

| 抓取策略与原始记录 | 任务成功 | 白杯抓稳 | 正确送达 | 实际伸爪后抓稳 | 正确拒抓 | 送达均时（仿真秒） |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Llama 自动调度](auto.zip) | 22/24 | 18/20 | 18/20 | 18/18 | 4/4 | 75.608 |
| [固定 SmolVLA](smolvla.zip) | 22/24 | 18/20 | 18/20 | 18/18 | 4/4 | 75.611 |
| [固定 Diffusion Policy](diffusion.zip) | 22/24 | 18/20 | 18/20 | 18/18 | 4/4 | 75.622 |

- **任务成功率为 91.67%**。20 项白杯配送里完成 18 项，4 项无目标任务均返回未找到，未调用抓取模型。成功标准在两种偏好下相同。加急没有强制时限，轻拿轻放没有设置额外的力阈值。
- **以全部白杯任务为分母，抓取成功率为 90.00%**。本次每个正例都生成了一次抓取预测，18 项首次抓稳，2 项被拦截。用上轮实际伸爪次数作分母则为 100%，会略去拦截失败。报告同时列出两个口径。与[上轮较简单布局](../imitation/README.md#六组闭环对照)的成功率不能直接比较。
- **抓稳和放置分开验收**。抬升至少 100 mm，抬升结束和搬运阶段双指各至少 1 N，杯身倾角不超过 10°。撤爪后至少连续十个采样由桌面提供支撑，夹指无接触，杯心距指定点不超过 25 mm、倾角不超过 4°。[验收代码](../../homemate/team/audit.py)还核对 ROS 消息、驱动许可、控制器反馈和停机。
- **三组逐项结果完全相同**。每组加急和轻拿轻放分别完成 11/12 项，均有 10 次视角切换和 8 次重规划，未记录推车接触或无目标误抓。成功率差为 0 个百分点。任务重复且布局少，无法推断三种方法在新家庭、新物品或实机上等效。

![三组按相同分母统计的抓取、送达与拒抓结果](results.png)

### 轻拿轻放有改变实际动作吗

只看自动组里两种要求都送达的 9 对布局。对每一趟配送，在闭合、抬升、收臂和搬运时记录两指中较大的单指法向接触力峰值，另取搬运期间杯身倾角的最大值。下面是每次取最大值后再按布局算出的平均数。

| 自动组的要求 | 成功送达 | 单指峰值均值 | 搬运最大倾角均值 | 平均落点误差 |
| --- | ---: | ---: | ---: | ---: |
| 加急配送 | 9 | 9.446 N | 0.514° | 0.568 mm |
| 轻拿轻放 | 9 | 9.279 N | 0.415° | 0.598 mm |

**平均值下降主要来自一处布局。** 前沿双立板场景从 8.385 N 降到 6.978 N，倾角从 1.284° 降到 0.436°。9 对中有 5 对的峰值力降低、2 对升高、2 对相同。按布局配对，峰值力之差的中位数仅 −0.013 N，最大倾角之差的中位数为 0°。20 Hz 记录可能漏掉短时冲击。模型没有针对脆弱物体训练，不能据此承诺防损效果。

## 后沿取杯为什么失败

[原始自动组](before/auto.zip) · [原始 SmolVLA](before/smolvla.zip) · [原始 Diffusion Policy](before/diffusion.zip) · [修复前后逐条配对](summary.json) · [MuJoCo 复核代码](../../homemate/dispatch/clearance.py)

第一次运行暴露出一项碰撞检查遗漏。我们保留了第一轮全部 6 个后沿失败样本，再让三组都使用修复后的检查重新跑完 72 项。总表只统计第二轮。前后两轮的相机摘要和模型输出已经逐条比对。

| 获选技能 | 首轮 3 次后沿预测 | 修复后 3 次同输入预测 |
| --- | --- | --- |
| Diffusion Policy | 最大末端位置偏差 16.696 mm，超出 12 mm 容差，未伸臂 | 原有检查仍然拦截，没有下发轨迹 |
| SmolVLA | 最大偏差 11.819 mm，位置检查通过。执行接近段时前臂接触夹指，最大关节跟踪误差 0.114 rad，超过 0.015 rad 而停机 | 首段预计最小间隙 −4.151 mm，发送前拦截，没有下发轨迹 |

[简化 SRDF](../../homemate/manipulation/model.py)把前臂与手部当作相邻连杆，跳过这对碰撞检查。新逻辑在独立 MuJoCo 状态中复现当前夹指开度，逐段检查五次插值产生的每个 25 ms 轨迹点。用 `mj_geomDistance` 计算前臂胶囊体到两块指垫的带符号距离，要求至少留出 1 mm。负数表示名义轨迹的几何重叠深度，不能当作实际接触时的穿透深度。

重新计算了 **219 段间隙**，包括 54 次送达的 216 段学习轨迹和 3 段被拦截的接近轨迹。通过检查的最小间隙为 2.753 mm。对首轮 3 次跟踪失败的最终关节状态进行回放，均复现了前臂与 `pad_b` 接触。这项修复将停机提前到了伸臂前，尚未让机器人拿到后沿杯。检查只覆盖指定部件和采样点，不能保证所有部件连续运动安全。

![厨房后沿原图和两类停止原因](safety.png)

## 推理速度

[独立计时脚本](../../homemate/dispatch/profile.py) · [60 个样本和三份输入摘要](profile.json)

| 单次抓取计算 | 选择技能中位数 | 动作预测中位数 | 总耗时中位数 | 总耗时均值 | 总耗时 P95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Llama 自动调度 | 2,184.12 ms | 923.69 ms | **3,029.89 ms** | 2,826.87 ms | 3,330.08 ms |
| 固定 SmolVLA | 跳过 | 894.69 ms | **894.69 ms** | 943.08 ms | 1,109.29 ms |
| 固定 Diffusion Policy | 跳过 | 8.59 ms | **8.59 ms** | 10.60 ms | 22.85 ms |

- Xeon Platinum 8573C 云 CPU，四核配额，无 GPU。闭环仿真结束后在单个进程里串行复测，每个模型一个推理线程，预热一次。取自动组的 20 个有目标输入，包括 2 次执行前拦截。每组都接收同一张图、同一份感知和关节状态，按样本轮换三组先后顺序。核对获选技能、原始分数和动作输出。
- 选技能计入提取观测摘要、构造提示、模型前向和二选一。预热后只复用固定提示前缀，每个样本都重算请求和场景。**首次调用**在前缀尚未缓存时耗时 7.811 秒，只有一次观察，不含装载。实际并行闭环的 20 次自动选择中有 12 次复用了前缀，导航模型切换上下文会使其失效。
- 总耗时为每个样本的选技能时间加动作模型预处理及预测时间，然后再取中位数或 P95。不能把两列中位数直接相加。固定模式跳过选技能。公共视觉处理、搜索选点、额外运动检查、插值、规划、通信与物理运动均不计入。单批次 CPU 计时受缓存及共享主机负载影响。
- **调度本身是主要耗时。** 自动组加急与轻拿轻放的总耗时中位数分别为 2.234 秒和 3.187 秒。选择较快技能节省了部分计算，仍未抵消 Llama 调度开销。三组送达仿真时间都在 75.6 秒左右，因为模型计算期间物理时钟暂停。仿真时间不能表示真实等待时间。

![三种方法的单线程推理时间与总耗时分位数](speed.png)

## 技术选型

| 环节 | 实现与选择依据 |
| --- | --- |
| [主管](../../homemate/dispatch/manager.py) | 本地 Llama 3.2-3B-Instruct，GGUF Q4_K_M，llama-cpp-python 0.3.38。现有模型可同时承担搜索决策与技能选择，输出限制为两个候选词元。 |
| [任务执行](../../homemate/dispatch/__main__.py) | 复用 [LangGraph 的六个角色](../team/README.md)和 SQLite 事件记录。主管选定搜索地点，导航、感知、反思、操作与安全角色共同约束可执行工具。底盘停稳、目标复核通过并取得抓取许可后才选技能。 |
| [感知](../../homemate/team/perception.py) | 448 × 448 RGB-D、Open3D、CLIP、PointNet++ MSG、双向交叉注意力。通过图像和点云得到候选物体、杯心、朝向和夹爪开度。必要时换相机复核。 |
| [Diffusion Policy](../../homemate/imitation/learning.py) | 轻量图像编码器与时序 U-Net，10 步 DDIM 生成动作。上一次实验里 CPU 推理更快。 |
| [SmolVLA](../../homemate/imitation/smol.py) | LeRobot 预训练视觉语言骨干和动作专家，5 步流积分，使用 HomeMate 训练的动作头。上一次实验的图像错配对关节误差影响较小。 |
| [动作检查](../../homemate/imitation/motion.py) | 两种策略都只预测抓取。检查关节、开度、收臂姿态、末端误差、前臂与夹指间隙、MoveIt 2 规划场景碰撞。任一检查失败就停止，不切换策略或补写专家动作。 |
| [闭环执行](../../homemate/autonomy/mission.py) | ROS 2 Jazzy、MuJoCo、MoveIt 2、STM32H743 C 固件软件在环。底盘结合激光测距和路径重规划，双指根据反馈夹持。运送与放置由公共流程执行。 |

沿用[上一轮示教、训练和验证](../imitation/README.md#示教数据与训练)得到的[两个检查点](../imitation/weights/)。61 条训练示教、15 条验证示教，另有 4 个布局在感知阶段退出。此次固定 Llama、感知与动作策略的权重，未新增训练。分析脚本核对权重、训练集与验证集的摘要，检查测试图像与示教输入是否完全重复。像素级去重无法排除相似构图或物体。

### 主管读到什么

1. 导航选点读取任务、近期观测、合法工具。每次独立任务重置世界和 SQLite。进程内仅当目标、上下文和候选动作及其顺序完全相同时才复用选点结果，并在 `navigation_hits` 标记。
2. 调度器接受两种受控英文偏好。`express` 表示尽快送达，`delicate` 表示轻拿轻放。共同目标是找到白色咖啡杯并送到客厅桌上。主管接收经过验证的视觉摘要，无法读取场景名、仿真物体真值、结果标签、两条候选轨迹或其误差。
3. 从 RGB 每四行、四列取样，先对通道求均值。若亮度均值小于 105 就标为暗光，否则标准差大于 65 标为光照不均，其余标为日光。另提供检测实例数、正面或复核视角、杯心相对底盘横向偏移是否超过 18 mm。这里的阈值用于形成文本，没有直接指定技能。
4. [完整提示词](../../homemate/dispatch/manager.py)说明 A 为较快的 Diffusion Policy，B 为较慢的 SmolVLA，在复杂画面或轻拿轻放时建议优先考虑 B。这个偏好由人写入。依据是[上一轮的速度和图像错配试验](../imitation/README.md#推理速度)，并无证据保证 B 的夹持力更小或更适合易碎品。感知摘要、选项描述和顺序都会影响结果。
5. 在下一词元的原始分数中取较高者。分数相同、非有限或输入无效时停止。模型在每次抓取前重新计算动态部分，可复用相同指令前缀的 KV 缓存。未缓存抓取选择。只调用获选动作模型，固定策略组跳过这一步选型。
6. 策略输入含当前 RGB、从深度估计的杯子几何量和实测关节状态。SmolVLA 还接收固定英文取杯指令。每次预测返回接近、下探、抬升、收臂四个关键姿态，每个姿态包括六轴角度和双指开度。低层执行与反馈依旧闭环。配送要求不直接改变限速、夹持力或姿态阈值。

## 十二个 MuJoCo 布局

[场景定义与复现参数](../../homemate/dispatch/scenes.py)包含桌面几何、杯径、横纵位移、姿态、遮挡和光照。加急与轻拿轻放各跑一次。每种任务用自动选择、固定 SmolVLA、固定 Diffusion Policy 独立执行，循环调整三组的先后顺序。每个组合都从同一初始状态启动。采用四个隔离的 ROS 域并行分配布局，独立测速另行运行。

| 布局 | 主要变化 | 加急时选用 | 轻拿轻放时选用 | 三组共同结果 |
| --- | --- | --- | --- | --- |
| `clear` | 边桌，83 mm 单杯 | Diffusion Policy | SmolVLA | 送达 |
| `traffic` | 厨房，推车横穿通道 | Diffusion Policy | SmolVLA | 绕行后送达 |
| `bins` | 边桌，杯子左右各有一块立板 | Diffusion Policy | SmolVLA | 送达 |
| `market` | 厨房，推车、遮挡、暗光、混放 | SmolVLA | SmolVLA | 绕行并复核后送达 |
| `shadow` | 边桌，暗光，苹果和白杯 | Diffusion Policy | SmolVLA | 送达 |
| `sunset` | 边桌，暖光、遮挡、混放、短杯把 | SmolVLA | SmolVLA | 复核后送达 |
| `angle` | 厨房，双立板，杯子旋转 27° | Diffusion Policy | SmolVLA | 送达 |
| `front` | 边桌，双立板，杯子向前移 47 mm | Diffusion Policy | SmolVLA | 送达 |
| `back` | 厨房，推车，96 mm 杯子向后移 49 mm | Diffusion Policy | SmolVLA | 伸臂前拦截 |
| `narrow` | 边桌，76 mm 窄杯，前景遮挡 | Diffusion Policy | SmolVLA | 送达 |
| `latch` | 边桌，带侧扣密封罐 | 未调用 | 未调用 | 正确拒抓 |
| `wrong` | 厨房，蓝色杯子、混放、推车 | 未调用 | 未调用 | 正确拒抓 |

表中的几何参数只用于搭建环境和事后评估。相机输入和开局搜索选择逐组核对。机器人执行传感器驱动的导航和抓取，运送时由双指摩擦支撑杯子，放置后必须离爪并连续站稳。每组只有 10 个不同白杯布局和 2 个不同无目标布局，重复调用同一组模型，72 次运行不能当作 72 个独立环境。

![厨房绕行，显示前向距离、速度和路径状态](detour.png)

## 复现实验

### 只复核发布数据

从完整仓库根目录运行。需要 Python 3.12 和 NumPy，无需 ROS、网络或下载基础模型。验证脚本重新计算任务、控制、几何与计时统计，并与 CSV 和 JSON 逐项对照。仅核对日志无法重新生成神经网络分数或测量当时的耗时。

```bash
sha256sum -c docs/dispatch/SHA256SUMS
python -m homemate.dispatch.report
```

[每次记录](trials.csv)的 `scenario` 是布局和偏好，`selected` 为空表示没有调用抓取技能，`score_difference` 为 SmolVLA 分数减去 Diffusion Policy 分数。`selection_ms` 是导航选点耗时，`route_ms` 是抓取调度耗时，`generate_ms` 是动作预测耗时。`guard_ms` 缺失表示无动作或在计时写入前已被末端检查拦截。`observation_sha256` 按顺序记录整轮 RGB-D 和反投影摘要。

三份主归档按 `布局-偏好` 存储 `result.json`、`trace.jsonl`、`plans.json` 和 `world.json`，分别对应任务结果与决策、逐帧状态、轨迹和 SQLite 事件。`inputs/` 下的 NPZ 保留无损 RGB、深度差分和里程计。解码使用 [decode](../../homemate/ablation/archive.py)。[复算程序](../../homemate/dispatch/report.py)还会比较自动组与对应固定组的输入关节和预测，使用[独立正向运动学](../../homemate/dispatch/kinematics.py)检查末端位置。

### 运行机器人与复测模型

使用 Linux x86-64、Python 3.12、ROS 2 Jazzy 和 EGL。先完成[环境和基础权重准备](../imitation/README.md#安装环境和基础权重)，保留其中的环境变量。依赖见 [environment-moveit.yml](../../environment-moveit.yml) 和 [requirements-imitation.txt](../../requirements-imitation.txt)。请使用新的输出目录，避免继承已有数据库。

```bash
PY="$PWD/runs/moveit/bin/python"
"$PY" -m homemate.dispatch --layout clear --request all --mode auto --out runs/clear-demo
"$PY" -m homemate.dispatch --layout market --request express --mode all --out runs/kitchen-demo
"$PY" -m homemate.dispatch --layout back --request delicate --mode smolvla --out runs/rear-demo
"$PY" -m homemate.dispatch.recheck
"$PY" -m homemate.dispatch.clearance
"$PY" -m pytest -q tests/test_dispatch.py
```

`recheck` 读取发布归档，复核导航代价、感知、选点、技能分数和动作预测。只有无损输入与输出记录除延迟外完全相同时才复用感知检查。`clearance` 用 MuJoCo 重建间隙与原始接触。两者都不改变发布数据。

### 从头运行三组并制作演示

建议在单独的工作副本执行。以下命令会更新三份归档、汇总、测速、顺序检查、图片和视频。`before/` 是首次发现问题时的历史证据，保留原文件以便重新配对，不提供关闭安全检查的入口。不同机器上的计时、规划轨迹和归档摘要可能变化，重新生成后请用新结果核对报告和校验清单。

```bash
"$PY" -m homemate.dispatch --mode all --layout all --request all
"$PY" -m homemate.dispatch.archive
"$PY" -m homemate.dispatch.report --write
"$PY" -m homemate.dispatch.order
"$PY" -m homemate.dispatch.profile
"$PY" -m homemate.dispatch.report
"$PY" -m homemate.dispatch.replay
"$PY" -m homemate.dispatch.video
```

默认串行。发布批次将第一行拆为四个进程，依次传 `--shards 4 --shard 0` 至 `--shards 4 --shard 3`，对应 `ROS_DOMAIN_ID` 81–84。全部结束后再执行归档。视频制作需要 FFmpeg、libx264 和 Noto Sans CJK 字体。画面来自 `clear-express` 和 `market-express` 的实测仿真关节状态与障碍位置，分阶段加速。编码前校验两段轨迹和结果文件的摘要。

[测试与复核记录](tests.txt) · [校验清单](SHA256SUMS) · [上一版固定策略与 MoveIt 2 对照](../imitation/README.md)

**Built with Llama** · [上游模型与许可](../imitation/README.md#来源与许可) · [Llama 3.2 Community License](https://www.llama.com/llama3_2/license/)

仓库包含 HomeMate 的动作头和扩散策略权重。Llama、SmolVLA 等基础权重通过[固定版本下载器](../../homemate/imitation/assets.py)另行获取，使用时遵循各自许可。实验限于仿真和控制器软件在环，未验证相机标定误差、真实接触力、推理期间的环境变化或实机急停。
