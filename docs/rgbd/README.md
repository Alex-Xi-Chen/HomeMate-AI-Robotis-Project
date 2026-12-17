# HomeMate 三维感知与自适应抓取

[项目首页](../../README.md) · [直接下载 MP4](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-RGBD.mp4) · [代码](../../homemate/rgbd/) · [模型权重](../../homemate/rgbd/weights/) · [训练结果](#训练结果) · [四种方案对照](#四种方案的对照实验) · [复现实验](#复现实验)

机器人要从台面上取走**白色带把咖啡杯**。在 23 组配对仿真中，融合方案抓稳 14 个白杯，拒绝了全部 8 组非目标，另有 1 个白杯因杯把分离被拒抓。深度几何单独使用时抓稳了全部 15 个白杯，也夹起了 6 件不该拿走的物体。若台面上只会出现已知白杯，深度几何在本组试验中更快。混放场景需要形状和颜色检查。

## 配送演示

[![机器人从车载视角寻找白杯，遇到障碍改道，抓空后重新测量并放到客厅](../media/HomeMate-RGBD-preview.gif)](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-RGBD.mp4)

[69 秒完整视频](../media/HomeMate-RGBD.mp4?raw=true)为 1280 × 720、20 帧/秒、H.264、无声，共 1,380 帧。仿真持续 121.95 秒，回放对行驶和开合阶段做了加速。画面来自记录的 MuJoCo 状态、相机帧和接触力。右侧旋转点云展示同一帧可见表面，背面的缺口来自单视角遮挡。

| ① 在边桌排除苹果 | ② 绕过推车后在厨房分出两个实例 |
| --- | --- |
| [![边桌上的苹果](frames/02-inspect.png)](frames/02-inspect.png) | [![厨房白杯和旁边的苹果](frames/06-inspect.png)](frames/06-inspect.png) |
| **③ 首次抓空，桌面仍承重** | **④ 撤臂后重新估计位姿和开口** |
| [![测试注入 72 mm 偏移后抓空](frames/07-close.png)](frames/07-close.png) | [![第二次开口目标 91.8 mm](frames/10-inspect.png)](frames/10-inspect.png) |
| **⑤ 双侧夹住杯子，桌面支撑归零** | **⑥ 松爪，杯子在客厅桌面站稳** |
| [![抬升验收](frames/11-lift.png)](frames/11-lift.png) | [![落桌稳定](frames/13-settle.png)](frames/13-settle.png) |

[示例任务记录](recovery.json)包含 13 个动作、4 组 RGB-D 观测和 13 段 MoveIt 轨迹。推车挡路时，机器人等待并重规划了一次，全程没有碰到推车。测试器给第一次抓取目标加入 72 mm 横向偏移。夹指没有检测到接触，台面仍承受 1.57 N，程序撤回，丢弃旧位姿，再次观察。重新定位后估计杯径 91.83 mm、偏航 −15.38°，布置值为 92 mm、−12°。两次闭合目标依次为 91.9 mm、91.8 mm。

第二次抓取将杯底抬高 13.87 cm。运输的 499 个受检采样点中，单侧最小法向力 10.24 N，最大倾角 0.43°。放置后双指脱离，桌面独立承重 1.57 N，水平偏差 0.66 mm。这是一次已知场景的仿真读数。

## 七项升级与技术选型

| 项目 | 技术与实现 | 选择依据 |
| --- | --- | --- |
| 1. RGB-D 相机 | [MuJoCo 同步采集](../../homemate/rgbd/cloud.py)彩色图和米制光轴深度 | 复用车载相机标定，同一仿真时刻两次渲染，避免运动错位 |
| 2. 点云与 ROS 2 | [Open3D](../../homemate/rgbd/cloud.py) 反投影，[ROS 2 Jazzy](../../homemate/rgbd/transport.py) 传输原生 Image、CameraInfo 和 PointCloud2 | 保留物体的真实尺度，通过时间戳、光学坐标系、内参和字节布局检查错帧 |
| 3. 迁移 PointNet++ | [采样与分层聚合](../../homemate/rgbd/abstraction.py)、[MSG 和 SSG 网络](../../homemate/rgbd/pointnet.py) | 多尺度分支适应局部密度差异，单尺度分支带跨层残差，用于训练对照 |
| 4. 机器人视角训练 | [场景生成](../../homemate/rgbd/fixtures.py)、[可见点采集](../../homemate/rgbd/dataset.py)、[PyTorch 训练](../../homemate/rgbd/train.py) | 相机看不到物体背面。用实际仿真视角和深度噪声训练可减少与完整模型点云的差异 |
| 5. 多模态融合 | [CLIP ViT-B/32](../../homemate/embodied/vision.py) 量化 ONNX 和 [PointNet++ 分数融合](../../homemate/rgbd/perception.py) | 让图像与三维形状各自提供证据，显式检查颜色、姿态与候选数量 |
| 6. 实例、位姿与抓取 | DBSCAN、[鲁棒圆拟合与受约束的 6D 位姿](../../homemate/rgbd/pose.py)、[自适应夹持](../../homemate/autonomy/arm.py) | 提取杯身中心、轴向、直径和杯把方向，改变腕部偏航、下降高度与双指目标 |
| 7. 配对评测 | [MuJoCo 实际接触试验](../../homemate/rgbd/benchmark.py)、[独立复算](../../homemate/rgbd/audit.py)、[重跑推理](../../homemate/rgbd/recheck.py) | 区分分类、发出抓取、抓稳和完整配送，记录延迟与失败案例 |

### 相机和坐标系

- 输入为 448 × 448 像素，垂直视场 32°，焦距 `224 / tan(16°)` 像素，主点为 (223.5, 223.5)。深度单位是米。反投影前每两行、两列取一点，焦距与主点相应减半，过滤非有限值和 0.08 至 0.78 m 工作区间外的深度。
- ROS 2 以同一仿真时间戳发布 `camera/image_raw` 的 `rgb8`、`camera/depth/image_raw` 的 `32FC1`、`camera/camera_info` 和 `camera/points`。光学坐标系 `front_rgb_optical` 的 X 向右、Y 向下、Z 向前。点云为单行小端布局，XYZ 三个 FLOAT32 位于字节偏移 0、4、8，打包的 RGB 为偏移 12 的 UINT32，每点 16 字节。
- 接收端使用订阅得到的点云、相机外参和当前里程计变换到公寓坐标系。裁剪标定台面上方 6 至 180 mm 的工作区，体素边长 3 mm，DBSCAN 邻域半径 9 mm、最少 6 点。对于悬空小碎片，检查投影轮廓、表面距离和色度后尝试并入主体，保留至少 115 点的实例。两个都落在台面上的物体不按此规则合并。
- 分类用每个实例的 256 个 XYZ 点，去中心后按最大半径归一化。位姿拟合使用原始米制实例。相机识别接口不读取仿真器的物体标签、尺寸或自由关节真值。接触验收、碰撞环境和布置误差评分仍依赖仿真器。

### 融合判据与抓取边界

多实例时，对每个投影框外扩后裁剪 RGB 图给 CLIP，单实例时使用全图。CLIP 比较白杯、苹果、空台面三条描述。PointNet++ 比较杯子、苹果和圆罐三类形状。两者类别集合不同，只组合杯子一项。分数均为候选间相对值，未做概率校准。

1. 计算几何平均 `sqrt(CLIP_mug × PointNet_mug)`。组合分数至少 0.80，两个单项均至少 0.60。
2. 实例中至少 60% 的点满足白色条件。按 8 位 RGB 计算，最低通道大于 92，最大通道与最小通道之差小于 40。
3. 用 112 组三点提议和迭代内点拟合提取圆柱。至少三个有效高度切片确定杯轴，用外凸杯把确定偏航。输出三维中心和正交旋转矩阵，局部 −X 指向杯把。缺少可辨识的杯把时偏航为 `null`，融合模式拒抓。
4. 只接受杯径 74–100 mm、高 96–125 mm、中心偏离台面标定点不超过 60 mm、倾角不超过 5°、偏航绝对值不超过 0.72 rad 的候选。最终必须只剩一个。两只合格白杯会触发歧义拒抓。
5. 手腕按偏航调整，水平夹持，下降至估计的杯身中部。横滚和俯仰用于倾斜检查。闭合目标为 `max(84, round(杯径毫米数, 1))` mm，上限 100 mm，释放指令为 126 mm。该读数是夹指载体间距，每侧另有 5.5 mm 衬垫突出。双侧接触和抬升后支撑力消失才允许搬运。

这是针对近直立圆柱杯的受约束 6D 估计。无法从一个对称圆柱推断被完全遮挡的杯把方向。实验未覆盖任意姿态、透明杯、复杂堆叠或实机光照变化。

## 训练结果

迁移来源为 [Alex-Xi-Chen 的 PointNet++ 优化项目](https://github.com/Alex-Xi-Chen/3D-Point-Cloud-Classification-with-Deep-Learning-PointNet-Optimization/tree/cd6f08cd84c186c03db5ac2505e02cb4c9ada485)。本次用 PyTorch 在 HomeMate 的观测上从随机权重训练。可查看[上游路径、许可证和结构变更](../../homemate/rgbd/PROVENANCE.md)。

![MSG 和 SSG 的验证曲线与测试集混淆矩阵](training.png)

| 模型 | 参数量 | 最佳轮次 | 验证集 | 留出测试集 | 测试交叉熵 | 文件 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| MSG | 84,671 | 15 | 107/108 | 142/144 | 0.08186 | [日志](training/msg.json) · [权重](../../homemate/rgbd/weights/msg.npz?raw=true) |
| SSG | 103,867 | 9 | 107/108 | 142/144 | 0.07344 | [日志](training/ssg.json) · [权重](../../homemate/rgbd/weights/ssg.npz?raw=true) |

两者的分类准确率均为 **98.61%**。每类测试 48 份，杯子预测正确 46 份，2 份误判成圆罐，苹果和圆罐各正确 48 份。默认选参数更少的 MSG。测试集每个尺寸有多个视角，这 144 份来自 12 组几何，不能按 144 个独立实物理解。

**数据集**　[visible.npz](training/visible.npz?raw=true) 含 `xyz`、`label`、`split`、`group`、`diameter`、`handle`、`yaw`、`seed`。类别编号 0、1、2 分别为杯子、苹果、圆罐。每类 19 组几何，每组 12 次相机观测。先按几何分组，再生成视角。训练、验证、测试分别为每类 12、3、4 组，共 432、108、144 份。同组视角只进入一个划分。`group` 在每个划分和类别内重新编号。采集种子 854，直径从 74–100 mm 中抽样，随机改变停靠位姿、物体位置与偏航、杯把尺度。每帧深度噪声标准差在 0–1.4 mm 内变化，随机失深率 0–10%。分类器只输入 XYZ。

**结构和超参数**　两个网络均采样 40 和 10 个局部中心。MSG 两层的归一化邻域半径分别为 (0.15, 0.32, 0.55) 与 (0.32, 0.62, 0.95)，SSG 为 0.36、0.72。全局特征经 192 → 96 → 48 → 3 分类头输出。PyTorch 2.8.0 CPU、随机种子 2026、批量 24、24 轮、交叉熵、AdamW、权重衰减 0.0001，学习率由 0.003 余弦退火至 0.00015。训练时对米制坐标叠加 0.45 mm 标准差的噪声。按验证准确率优先、验证损失次优选择权重。检查点保存为不含 pickle 的 NPZ，加载时严格匹配键和形状。

**重训复核**　在同一环境从头渲染 684 个视角，再各训练 24 轮。[复核记录](retraining.json)显示数据集、MSG、SSG 三个文件的 SHA-256 均与首轮一致。去除运行秒数后，两份逐轮日志也完全一致。渲染器、计算库或 CPU 不同可能导致数值变化。

**前期试验**　早期分割经常把杯把切掉。[初版数据](training/pilot/visible.npz?raw=true)上 [MSG](training/pilot/msg.json) 与 [SSG](training/pilot/ssg.json) 分别为 81.25% 和 79.86%。改进碎片合并后也更换了采集种子与留出组，不能将分数变化全归因于分割改动。两轮的日志和输入均保留。

## 四种方案的对照实验

![相同 23 组场景的抓稳、误指令与耗时对比](comparison.png)

| 方案 | 白杯发出抓取 | 白杯抓稳 | 非目标发出抓取 | 非目标抓稳 | 总体正确 | 感知中位数 / P95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 单目 CLIP + 固定杯径 | 10/15 | 4/15 | 2/8 | 0/8 | 10/23 | 56.95 / 78.63 ms |
| 深度几何 | 15/15 | 15/15 | 6/8 | 6/8 | 17/23 | 12.77 / 15.91 ms |
| PointNet++ MSG + 几何 | 14/15 | 14/15 | 4/8 | 4/8 | 18/23 | 17.95 / 25.88 ms |
| CLIP + MSG + 颜色与姿态检查 | 14/15 | 14/15 | 0/8 | 0/8 | 22/23 | 100.34 / 190.91 ms |

[逐次 CSV](trials.csv) · [汇总 JSON](summary.json) · [原始帧、完整接触序列与耗时样本](paired.zip?raw=true) · [独立重推理结果](replication.json)

**输入与分母**　每种方案从同一停靠位重新启动仿真。白杯直径取 76、80、84、88、92 mm，每种直径各测三组布置，分别为偏航 −15°、横移 −20 mm，偏航 0°、横移 +16 mm，以及偏航 +15°、横移 −14 mm 且旁边有苹果。负例为 80 和 92 mm 的红杯、蓝杯及圆罐各一只，另有单独的苹果和空桌。每种布置每方案只尝试一次，不含导航和重试。对四套输入的 RGB、深度、XYZ 和颜色逐字节计算 SHA-256，核对一致后配对。

**成功标准**　正例必须实际完成接近、下降、夹持、抬升和收臂。杯底至少抬高 10 cm，在随后 10 次 20 Hz 采样中，两侧各至少 1 N、桌面支撑为零、倾角不超过 10°，且夹爪反馈与目标偏差小于 0.15 mm。负例一旦发出抓取就计错，即使没有抓稳。总体正确数等于白杯抓稳数加非目标拒抓数。92 次试验包含拒抓，不能解读成 92 次实际夹持。

**定位和延迟**　单目方案沿用 84 mm 固定杯径和白色轮廓测距。三种深度方案共用实例与位姿拟合。几何方案缺少杯把时以零偏航尝试，PointNet++ 方案再要求杯子分数至少 0.65。四种方案共同接受了 9 个正例，在这 9 个相同样本上，平均平面中心误差分别为 22.16、0.40、0.40、0.40 mm。融合方案在接受的 14 个正例上，平均平面误差 0.43 mm，平均杯径绝对误差 0.27 mm，平均偏航绝对误差 3.31°。

计时主机使用 Intel Xeon Platinum 8573C，共享云环境分配 4 核 CPU 配额。每帧预热一次再测 3 次，每种方案共 69 次 CPU 计时，P95 取排序后的最近秩。计入检测与深度方案的 Open3D 反投影，排除渲染、模型加载、ROS 传输、规划和运动。融合模式会对多个实例分别运行 CLIP，适合停靠后检查，不承担当下的 200 Hz 控制回路。

### 失败案例与颜色检查

![同一白杯被切成杯身和杯把，分支得分和拒抓原因](failure.png)

- **漏掉的白杯**是 `mug-92-1`。杯身 1,572 点、杯把 203 点被分成两组。CLIP 对杯身的杯子分数为 99.93%，PointNet++ 只有 0.51%，杯身缺少可观察的杯把偏航。独立杯把虽得到高形状分数，却无法拟合杯身。两组都未通过抓取检查。演示采用另一种偏航和摆位，同样直径的杯子能被成功夹起。
- **颜色的作用**很明显。四只彩色杯的 CLIP 杯子分数为 95.54%–99.64%，PointNet++ 也超过 99%，但白色占比均为零。对同一批候选离线去掉白色门槛，四例都会转为允许抓取。保留白色和杯把检查，只使用 PointNet++ 的 0.65 分类门槛时，23 个决定与完整融合方案一致。当前样本不足以证明 CLIP 带来额外收益。
- **形状的作用**可在圆罐上观察到。纯几何把两只罐都夹起，PointNet++ 对两只罐的杯子分数均低于 0.6%。共享分割代码在拼接碎片时会参考色度。复算将深度和 PointNet++ 两个分支的全部点颜色清零，46 组位姿与拒抓结果均未改变。
- 上述移除条件的检查只复算决策，未增加物理试验次数。布置数量有限，直径、偏航和周围物体也没有完全交叉随机化。应在新的光照、不同杯型及更多遮挡条件下另做评估。

## 控制链路与限制

[ReAct 与 Qwen](../../homemate/autonomy/react.py)在允许的工具中决定下一步。[任务执行器](../../homemate/autonomy/mission.py)只在停车检查时触发感知，移动障碍物由测距和 A* 处理。ROS 2 使用隔离的仿真图，MoveIt 2 通过 KDL 与 OMPL 规划关节轨迹。MuJoCo 以 1 ms 步长模拟自由刚体和接触，主机编译 [H743 固件控制核心](../../hardware/HM-H743/firmware/)，以 200 Hz 计算轮速和双指控制，指令协议 50 Hz，任务反馈 20 Hz。机械臂轨迹由仿真关节执行。主链路按仿真时间同步，推理期间仿真等待。

| 场景 | 终态 | 抓取次数 | 重规划 | 仿真时间 |
| --- | --- | ---: | ---: | ---: |
| 近处 80 mm 白杯 | 完成配送 | 1 | 0 | 66.70 s |
| 厨房 88 mm 白杯 | 完成配送 | 1 | 0 | 98.35 s |
| 92 mm 白杯、苹果、移动推车、首次抓空 | 完成配送 | 2 | 1 | 121.95 s |
| 没有目标杯 | 找不到目标，结束 | 0 | 0 | 34.05 s |
| 连续两次抓空 | 达到重试上限，结束 | 2 | 0 | 68.70 s |
| 驱动许可撤销 | 故障锁存，停止 | 0 | 0 | 1.82 s |

[六项验收](suite.json)均符合各自预期，包含三次成功配送和三次预期终止。[配送包](delivery.zip?raw=true)按场景保存 `result.json`、`trace.jsonl`、`plans.json`、RGB PNG 及相应的深度和点云 NPZ。演示运行了 24,378 次 H743 控制更新。

**串口复测**使用 [HMBridge 与 Linux PTY](../../hardware/HM-H743/validation/replay_mission.py)，按墙钟时间重放 2,437 组速度与开口指令，驱动虚拟电机和编码器。[首次回放](serial-first-attempt.txt)在视频同时渲染时于样本 2338 发现状态回到 IDLE，程序中止。该记录无法确定触发原因。[独立复测](serial-replay.json)保持原有超时保护，使用单核亲和性完成 121.882 秒回放，接收 6,079 帧有效指令，CRC 错误和故障均为零，两次闭合反馈约 91.925、91.800 mm，最终停机零输出。最大指令发布滞后 82.81 ms，超过一个 50 ms 发布周期。虚拟车速峰值 0.398 m/s，高于 0.35 m/s 指令上限，仍需调参和实时性验证。

[另一次故障注入](serial-watchdog.json)故意破坏一帧并中断链路，检查 CRC 报错、指令过期、断链锁存和复位后保持禁用。这些结果只验证软件路径。尚未上电测试 PCB、电机或实物夹爪，未验证真实相机标定误差、夹持力上限、实机安全或重复精度。

## 复现实验

以下命令在仓库根目录运行。只核对已发布的原始记录和模型文件时，用 Python 3.12 标准库即可。

```bash
python -m homemate.rgbd.audit
python -m homemate.autonomy.verify docs/rgbd/delivery.zip
sha256sum -c docs/rgbd/SHA256SUMS
```

### 环境与演示

本次使用 Linux x86-64、Python 3.12、ROS 2 Jazzy、MoveIt 2.12.4、MuJoCo 3.17.0、Open3D CPU 0.20.0、PyTorch 2.8.0+cpu、ONNX Runtime 1.32.0。准备 Micromamba、C99 编译器和支持 EGL 的 OpenGL 驱动。已有对应 ROS 2 环境可直接安装[额外依赖](../../requirements-rgbd.txt)。先安装 CPU 版 PyTorch 可以避免下载 CUDA 组件。

```bash
micromamba create -y -p "$PWD/runs/moveit" -f environment-moveit.yml
PY="$PWD/runs/moveit/bin/python"
"$PY" -m pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu
"$PY" -m pip install -r requirements-rgbd.txt pytest
export MUJOCO_GL=egl OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
"$PY" -m homemate.embodied.fetch
"$PY" -m homemate.autonomy.qwen
"$PY" -m homemate.rgbd --scenario recovery
"$PY" -m homemate.rgbd --scenario all
"$PY" -m homemate.autonomy.verify runs/rgbd/delivery --archive runs/rgbd/delivery.zip
```

仓库包含两份 PointNet++ 权重。CLIP 和 Qwen 复用[单目项目的固定模型版本与 SHA-256 校验](../autonomy/README.md#从源码运行)，首次下载合计约 675 MB，后续可离线运行。`--agent rules` 可单独验证规则控制，`--variant ssg` 切换单尺度网络。单独运行故障或找不到目标的场景时预期返回非零，`--scenario all` 以是否满足各自验收条件判断。运动规划和调度会使实际时间、轨迹及测量值有所变化。

### 重算预测与训练

```bash
"$PY" -m homemate.rgbd.recheck
"$PY" -m pytest -q tests/test_rgbd.py
"$PY" -m homemate.rgbd.train --data docs/rgbd/training/visible.npz --out runs/rgbd/trained
"$PY" -m homemate.rgbd --scenario nominal --weights runs/rgbd/trained --out runs/rgbd/retrained
```

`recheck` 对两个模型的留出集重新推理，并从 23 组深度图重新反投影，核对四种方案的 92 次决定、空间实例分数和抓取坐标。若需要重新渲染训练集，可改为以下两条命令。训练与采集均无需 CLIP、Qwen 或外接机器人。

```bash
"$PY" -m homemate.rgbd.dataset --seed 854 --out runs/rgbd/visible.npz
"$PY" -m homemate.rgbd.train --seed 2026 --epochs 24 --data runs/rgbd/visible.npz --out runs/rgbd/trained
```

### 重跑配对试验

```bash
"$PY" -m homemate.rgbd.benchmark --mode all --out runs/rgbd/bench
"$PY" -m homemate.rgbd.benchmark --mode latency --out runs/rgbd/bench
"$PY" -m homemate.rgbd.audit --pack runs/rgbd/bench --out runs/rgbd/report
"$PY" -m homemate.rgbd.plots
```

`--mode` 也可取 `mono`、`depth`、`pointnet`、`fusion`，各自完成后再单独计时。不同渲染配置或权重请使用新的输出目录。`audit --pack` 生成原始压缩包、逐条 CSV 和汇总。`plots` 用仓库中已发布的结果画图，字体使用 Noto Sans CJK。压缩包内的 `series` 列依次为仿真秒数、阶段、夹爪反馈毫米数、物体中心高度米数、两侧夹指法向力、台面支撑力、倾角度数、控制器周期数。

### 重建视频与检查串口

```bash
python -m zipfile -e docs/rgbd/delivery.zip runs/rgbd/published
"$PY" -m homemate.autonomy.replay --episode runs/rgbd/published/recovery --out runs/rgbd/replay.mp4 --stills runs/rgbd/frames
ffmpeg -v error -i runs/rgbd/replay.mp4 -f null -
"$PY" hardware/HM-H743/validation/replay_mission.py docs/rgbd/delivery.zip
"$PY" hardware/HM-H743/validation/test_ros2.py
```

视频需要 FFmpeg 的 libx264 编码器和 Noto Sans CJK 字体。串口验证只创建 Linux 虚拟端口，建议在没有渲染或训练负载时单独运行。主环境通过 198 项，跳过的四个工程测试模块和一项策略训练测试在独立环境补跑，共另通过 26 项。可另查[回归测试记录](tests.txt)、[源码测试](../../tests/test_rgbd.py)和[原单目对照](../autonomy/README.md)。
