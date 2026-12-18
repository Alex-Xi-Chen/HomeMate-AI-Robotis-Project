# 配送过程与验证结果

[项目首页](../../README.md) · [系统架构](../architecture.md) · [复现机械臂实验](../manipulation/README.md) · [底盘对照](#底盘对照) · [机械设计](../cad/revb/README.md) · [六轴闭环控制](../matlab/README.md)

下面的画面与数据来自软件仿真。希望先看抓取效果时，可以直接看动图或逐帧截图。下表的十二个 MP4 文件都采用 H.264 编码，分辨率为 1280 × 720。若 GitHub 只显示文件名，点击 **Download raw file** 保存后用本地播放器打开。

| 视频 | 时长 | 主要内容 |
| --- | --- | --- |
| [Llama 双问校准与并发推理](../media/HomeMate-Calibrated.mp4?raw=true) | 66 秒 | [换问法、数据拟合、窄道后沿与混放取杯、六请求时间线和三组端到端测速](../calibrated/README.md) |
| [调度优化与台面后沿抓取](../media/HomeMate-Adaptive.mp4?raw=true) | 66 秒 | [相同输入测速、调换顺序、停靠复核、夹爪路径和后沿取杯全程](../adaptive/README.md) |
| [智能技能调度](../media/HomeMate-Dispatch.mp4?raw=true) | 70 秒 | [加急和轻拿轻放、同一任务换场景、推车绕行、后沿停机与三组对照](../dispatch/README.md) |
| [主管与抓取策略](../media/HomeMate-Imitation.mp4?raw=true) | 60 秒 | [Llama 与 Qwen 选点，SmolVLA、Diffusion Policy 和 MoveIt 2 同步抓取、运送及放置](../imitation/README.md) |
| [多智能体协作](../media/HomeMate-MultiAgent.mp4?raw=true) | 67.25 秒 | [推车绕行、抓空恢复、换视角复核与四组对照](../team/README.md) |
| [交叉注意力消融](../media/HomeMate-Ablation.mp4?raw=true) | 66.8 秒 | [遮挡、复杂光照、混放抓取，独立规划和受控复测，以及相似密封罐误抓](../ablation/README.md) |
| [双向交叉注意力](../media/HomeMate-CrossAttention.mp4?raw=true) | 74.5 秒 | [图像与局部点群权重、抓取恢复、55 组场景配对复测](../cross/README.md) |
| [RGB-D 与自适应抓取](../media/HomeMate-RGBD.mp4?raw=true) | 69 秒 | [分离苹果和白杯、估计杯径及杯把方向、调整开口和重试](../rgbd/README.md) |
| [自主找物与重规划](../media/HomeMate-autonomy.mp4?raw=true) | 66.05 秒 | [排除苹果、绕过推车、抓空后重新定位和抓取、放置白杯](../autonomy/README.md) |
| [六轴机械臂配送](../media/HomeMate-arm.mp4?raw=true) | 35.9 秒 | 驶向厨房、确认杯子、夹紧、抬升、返回、落桌和撤臂 |
| [轻量版具身实验](../media/HomeMate-embodied.mp4?raw=true) | 32.7 秒 | PPO 导航、相机输入、CLIP 判断与库存交接 |
| [三维底盘控制](../media/HomeMate-3D-control.mp4?raw=true) | 18.7 秒 | 差速底盘行驶和反馈控制 |

[双问校准对照](../calibrated/README.md)在 18 个新布局重跑 36 对任务，两版均抓稳并送达 30 次，正确拒抓 6 次。三进程同时接收 6 个请求时，端到端推理中位耗时从 6.132 秒降到 3.428 秒。主要收益来自预先计算 72 种合法摘要的原始分数。[逐次计时](../calibrated/timing.csv)包括排队、传输和感知，不含物理运动。

[调度优化前后对照](../adaptive/README.md)重跑 24 对任务，后沿的两次拦截都变为正确送达。单线程预热后同输入选技能中位耗时下降 44.6%，交换注册顺序后 0/20 次改变选择。另有 8 次后沿配送和 4 次路径诊断。[逐次数据](../adaptive/trials.csv) · [后挡板间隙](../adaptive/paths.png) · [计时样本](../adaptive/profile.json)

[上一版智能调度实验](../dispatch/README.md)记录了 72 次仿真。三组各送达 18 次并正确拒抓 4 次，另外 2 次在伸臂前被拦截。自动组按任务和场景选择不同技能，未观察到成功率提高。[逐次结果](../dispatch/trials.csv) · [单线程推理耗时](../dispatch/profile.json) · [失败复盘](../dispatch/safety.png)

[模仿学习实验](../imitation/README.md)使用 61 条训练示教和 15 条验证示教。六组均完成 10 次送达、2 次拒抓。CPU 上 Diffusion Policy 预测动作最快，Qwen 选点最快，先搜边桌的 Llama 在这批布局里平均行程更短。[72 次原始统计](../imitation/trials.csv) · [独立计时](../imitation/profile.json)

[多智能体实验](../team/README.md)对照了四种决策策略。加入反思和第二视角后，在十个指定场景中避免了一次误送，补回了一次漏检。另附[冷启动轨迹](../team/cold.zip)、[十场景复测](../team/repeat-D.zip)与[额外静态感知结果](../team/probe.json)。

[交叉注意力消融](../ablation/README.md)使用等参数、三种子重训对照，共核对 560 条试验记录。控制规划轨迹后两种模型均抓稳 71/80。额外 20 个带侧扣的密封罐中，二者均误抓 1 个。

[首版交叉注意力复测](../cross/README.md#抓取与推理速度对照)包含 110 次仿真判定与执行记录，目标抓稳数从 28/31 增至 30/31。两版均拒绝了 24 个非目标。

[四种方案配对试验](../rgbd/README.md#四种方案的对照实验)提供 92 条记录，含点云、视觉决定、夹指力与桌面支撑力。[训练结果](../rgbd/README.md#训练结果)和[六场景配送验收](../rgbd/suite.json)分别衡量点云分类与任务完成情况。

![抓取与放置的精简动图](../media/HomeMate-arm-preview.gif)

## 从厨房到客厅

以下画面来自同一轮 MuJoCo 轨迹回放。播放速度经过调整，数据表使用仿真时钟。点击单张图可以查看大图。

| ① 驶向咖啡机 | ② 用相机确认台面物体 |
| --- | --- |
| [![底盘驶向厨房](../manipulation/navigate_to_device.png)](../manipulation/navigate_to_device.png) | [![视觉检查](../manipulation/inspect_cup.png)](../manipulation/inspect_cup.png) |
| **③ 张开双指接近杯口** | **④ 夹住杯壁并抬离台面** |
| [![六轴轨迹接近杯子](../manipulation/approach.png)](../manipulation/approach.png) | [![夹指独立承重](../manipulation/lift.jpg)](../manipulation/lift.jpg) |
| **⑤ 收臂随底盘返回客厅** | **⑥ 放到圆标上再松开夹指** |
| [![运输中持续监测接触](../manipulation/deliver_item.png)](../manipulation/deliver_item.png) | [![桌面接手支撑](../manipulation/release.jpg)](../manipulation/release.jpg) |

![机械臂撤回，杯子独立留在客厅桌面上](../manipulation/settle.png)

## 杯子是否真正离开了台面

![双指中较小的法向力、杯底离台面高度和台面支撑力随时间变化](contact.png)

双指夹紧后，杯底上升，桌面支撑力降为零。运输期间的浅色区间内，两侧夹指持续受力。落桌并松爪后，夹持力降至零，桌面支撑力回到约 1.57 N，与 0.160 kg 杯子的重力相符。法向力表示夹指向内挤压杯壁的力，竖向承重依靠摩擦。

| 指标 | [视频对应记录](../manipulation/delivery.json) | [独立复测](../manipulation/results/repeat-mug.json) |
| --- | --- | --- |
| 仿真时长 | 72.55 s | 72.50 s |
| 六轴轨迹与夹爪指令 | 9 + 2 | 9 + 2 |
| 杯底抬升高度 | 13.92 cm | 13.92 cm |
| 运输监测采样数 | 482 | 481 |
| 运输时每侧法向力的最小值 | 12.36 N | 12.35 N |
| 运输时最大倾角 | 0.54° | 0.47° |
| 最终水平误差 | 0.128 mm | 0.127 mm |
| 最终支撑力 | 1.570 N | 1.570 N |

两轮都通过了撤臂后的 10 次连续落桌检查。OMPL 的路径采样与物理接触计算会造成微小差异。这两次观察不能推算实机精度或长期成功率。可直接查看[每段轨迹和终点误差](../manipulation/plans.json)与[验收代码](../../homemate/manipulation/servo.py)。

## 异常场景

每行的两组分数分别来自机械臂版和轻量版的 ROS 2 原始图像，表示“杯子”在三条候选文本中的归一化得分。得分未经概率校准。通过条件为排名第一且得分至少 80%。

| 场景 | 机械臂版得分 | 轻量版得分 | 实际行为与记录 |
| --- | --- | --- | --- |
| 咖啡杯 | 99.72% | 99.75% | [抓取后放到桌面](../manipulation/delivery.json) · [轻量版模拟交接](../embodied/results/mug.json) |
| 苹果 | 0.006% | 0.01% | [拒绝抓取](../manipulation/results/apple.json) · [轻量版停止](../embodied/results/apple.json) |
| 空台面 | 6.09% | 6.92% | [拒绝抓取](../manipulation/results/empty.json) · [轻量版停止](../embodied/results/empty.json) |
| 厨房门被挡 | 未拍照 | 未拍照 | [11.10 秒时停车](../manipulation/results/blocked.json) · [轻量版停车](../embodied/results/blocked.json) |

机械臂版在三个异常场景中均未发送关节轨迹。轻量版正常任务的仿真时间为 48.20 秒，省略了机械臂操作。发布前以机械臂版原生 ROS 2 和轻量版直接调用 MuJoCo 两种方式复测，每种均有 4 个场景符合预期。其中一项成功配送，三项按预期停止。

- [机械臂版四场景原始记录 ZIP](../manipulation/episodes.zip?raw=true) 包含逐帧 `trace.jsonl`、规划 `plans.json`、结果 `result.json` 以及到达厨房后的 `camera.png`。
- [轻量版四场景原始记录 ZIP](../embodied/episodes.zip?raw=true) 提供对应底盘轨迹、相机帧和结果。两个压缩包的受阻场景都在拍照前终止。
- 将机械臂记录解压至 `runs/recorded`，安装[回放依赖](../manipulation/README.md#ros-2-接口和回放)后，执行 `python -m homemate.manipulation.replay --episode runs/recorded/mug --out runs/replay.mp4` 可从记录重新生成视频。

## 底盘对照

![24 个相同初始状态中，比例控制与 PPO 的停靠误差逐一配对](parking.png)

使用种子 `2026`，四条路线各测试六个初始朝向。每条竖线连接一次配对测试。两种策略复用同一 A* 路径、MuJoCo 底盘、速度上限与 35 mm 到达阈值。误差为最终位置到目标点的水平距离，均值仅统计成功到达的试验。

| 策略 | 到达 | 平均误差 | 平均仿真用时 |
| --- | --- | --- | --- |
| 比例控制 | 24 / 24 | 24.46 mm | 24.84 s |
| PPO | 24 / 24 | 5.86 mm | 23.85 s |

本次已按相同配置复跑，[48 条原始记录和汇总](../embodied/comparison.json)与复跑结果一致。两种策略减速方式不同，结果受仿真惯性、地图和停车条件影响。对照只衡量底盘跟踪，未测试未知房间或真实障碍物。

```bash
python -m pip install -r requirements-embodied.txt
python -m homemate.embodied.evaluate --trials 24 --seed 2026 --out runs/comparison.json
```

[训练步骤](../embodied/README.md#训练和评测) · [65,536 步训练日志](../embodied/training.txt) · [推理权重](../../homemate/embodied/waypoint.npz) · [配对试验源码](../../homemate/embodied/evaluate.py)

## 二维交互与自动化测试

| 检查 | 结果 | 复现命令 |
| --- | --- | --- |
| [离线评测](eval.txt) | 20/20 场景，109/109 条判据，平均 5.95 次工具调用 | `python -m homemate.eval` |
| [内置脚本](demo.txt) | 4/4 通过，共 28 次工具调用 | `python -m homemate.demo_runner` |
| [覆盖、路线与找人](robot.txt) | 四个房间的覆盖、路线与位置概率更新示例，起始位置随机 | `python -m homemate.robot` |
| [机械装配与工程图](../cad/revb/validation.txt) | 65 个主模型，持杯装配 248 个实体，6 张图共 41 个标注尺寸回读一致 | [生成与检查](../cad/revb/README.md#从源码生成) |

[结构有限元报告](../fea/README.md)另提供 23 套网格的 86 次基础求解、肩座约束对照和 7 个工况的 CalculiX 复算。[肩座优化与非线性接触对比](../shoulder/README.md)提供两版肩座的装配预紧、法兰压力和疲劳结果。

[MATLAB 与 Simulink 控制实验](../matlab/README.md)单独比较了固定与匹配前馈下的 18 组结果，含[逐通道差异](../matlab/simulink.csv)、[五页曲线](../matlab/HomeMate-MATLAB.pdf)和[带载机械臂回放](../matlab/HomeMate-MPC.mp4?raw=true)。在仓库根目录执行 `python docs/matlab/verify.py` 即可离线复算末端误差并检查 ROS 2 序列。

在三个独立环境中共通过 **191 项测试**。主环境的两项警告来自 Lark 使用已弃用的 Python 正则模块。主环境跳过两个 CAD 测试文件、两个有限元测试文件和一项训练测试，均已在相应依赖环境补跑。

| 环境 | 通过 | 在该环境中执行的命令 |
| --- | --- | --- |
| [ROS 2 与 MoveIt](../manipulation/README.md#运行)，另安装二维依赖和测试依赖 | 165 | `python -m pytest -q -rs` |
| [CadQuery](../cad/revb/README.md#从源码生成) | 12 | `python -m pytest -q tests/test_cad.py tests/test_cad_revb.py` |
| [结构有限元环境](../fea/README.md#打开结果与复现计算)，使用 CAD 环境加装有限元依赖 | 13 | `python -m pytest -q tests/test_fea.py tests/test_shoulder.py` |
| [PyTorch 与 Stable-Baselines3](../embodied/README.md#训练和评测) | 1 | `python -m pytest -q tests/test_embodied.py::test_training_environment_and_export` |

离线评测使用 MockLLM。测试结果不衡量在线模型、面部情绪分类或实机工作可靠性。缺少可选依赖、CLIP 权重或 ROS 2 时，部分集成测试会跳过。运行时请检查跳过原因。

## 复核数据和重新制图

在仓库根目录执行以下命令。第一条命令仅需 Python 标准库，检查两个场景压缩包、机械臂接触统计和配对试验的均值。后两条使用 Matplotlib 从仓库数据重新生成图表。默认字体为 Linux 的 Noto Sans CJK，其他平台可通过 `--font` 指定本机中文字体路径。

```bash
python docs/results/verify.py
python -m pip install matplotlib
python docs/results/plots.py
```

[数据核对脚本](verify.py) · [绘图脚本](plots.py) · [CAD 效果图制作](../cad/revb/README.md#复现产品效果图)
