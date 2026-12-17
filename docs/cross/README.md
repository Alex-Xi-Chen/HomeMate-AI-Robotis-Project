# CLIP 与 PointNet++ 的双向交叉注意力融合

[首页](../../README.md) · [直接下载 MP4](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-CrossAttention.mp4) · [源代码](../../homemate/cross/) · [训练权重](../../homemate/cross/attention.npz?raw=true) · [训练数据](pairs.npz?raw=true) · [逐次结果](trials.csv) · [复现实验](#复现实验)

在 55 组配对场景中，新版抓稳了 30/31 个白杯，原版抓稳了 28/31 个。两版都拒绝了全部 24 个非目标。新版每次感知的中位耗时增加了 1.81 ms。两次不同的决定都出现在白杯紧邻苹果的场景。

**这批试验可以比较两个完整系统，尚不足以证明交叉注意力本身提高了抓取率。** 保持新版投影层和分类头、在推理时绕过交叉注意力块，55 个决定全部保持不变。下文列出原始记录和复算方法。

## 配送演示

[![车载视角下的图像与点云交叉注意力，点击播放或下载](../media/HomeMate-CrossAttention-preview.gif)](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-CrossAttention.mp4)

[完整 MP4](../media/HomeMate-CrossAttention.mp4?raw=true) 为 74.5 秒、1,280 × 720、20 帧/秒、H.264、无声。视频依据本次配送的仿真状态、相机帧、网络输出、轨迹和接触力重建。行驶和开合阶段变速，感知阶段停留展示，片尾给出独立的配对实验结果。无法在线播放时可直接下载文件或查看下方截图。

![从左到右为相机帧、点云查询的图像块权重、图像查询的点群权重](frames/06-inspect.png)

**怎样读这张图**　左侧是原始相机画面和实例框。中间的 7 × 7 方格覆盖送入 CLIP 的杯子裁剪图，颜色来自点云局部特征查询各图像块的平均权重。右侧的 10 个彩色圆点对应 PointNet++ 第二层的采样中心，颜色来自图像块查询各点群的平均权重。每个方向对 4 个头和所有局部查询取平均，完整值含全局特征的权重，保存在 [recovery.json](recovery.json) 的 `perception[].instances[].attention`。图中只画局部项，每幅图按自身最小值和最大值缩放。颜色表示相对权重，不能据此判断某个区域对结论的因果贡献。

| ① 排除苹果 | ② 推车挡路，重新规划 |
| --- | --- |
| [![边桌检测](frames/02-inspect.png)](frames/02-inspect.png) | [![更新路线](frames/05-travel.png)](frames/05-travel.png) |
| **③ 测试注入 72 mm 横向偏移，夹指抓空** | **④ 撤回，丢弃旧位姿并重新测量** |
| [![夹指接触力为零，桌面承重](frames/07-close.png)](frames/07-close.png) | [![重拍后的交叉注意力](frames/10-inspect.png)](frames/10-inspect.png) |
| **⑤ 抬升后检查双侧夹持** | **⑥ 放置白杯并确认桌面独立承重** |
| [![抬升](frames/11-lift.png)](frames/11-lift.png) | [![落桌](frames/13-settle.png)](frames/13-settle.png) |

[示例任务](recovery.json)在 121.85 秒仿真时间内执行 13 个动作、4 次相机观测、13 段 MoveIt 轨迹和 24,358 次 H743 控制更新。两次闭合的目标间距分别为 91.9、91.8 mm。第二次成功将杯底抬高 13.87 cm。497 个运输采样点中单侧最小法向力 10.16 N，最大倾角 0.42°。松爪后落点水平误差 0.60 mm。

[六个场景](suite.json)均通过各自的验收。近处 80 mm、厨房 88 mm 和重试场景 92 mm 三次完成配送。目标缺失、连续两次抓空、驱动许可撤销分别以找不到目标、重试上限和故障锁存终止。[配送记录包](delivery.zip?raw=true)提供真实采集的仿真图像与点云、逐步决策、关节轨迹和接触序列。这里的配送试验允许重试，下方抓取对照每组只允许一次尝试。

## 技术选型与数据流

原版采用 [CLIP 和 PointNet++ 分数融合](../../homemate/rgbd/perception.py)，用 `sqrt(CLIP_mug × PointNet_mug)` 合并两个独立分类结果。新版输入两种网络在做出分类决定之前的特征，学习区分白杯、彩色杯、圆罐和苹果。

```mermaid
flowchart LR
    R["RGB 实例图 224 × 224"] --> V["CLIP ViT-B/32 图像编码器"]
    D["深度图与里程计"] --> S["Open3D 实例点云"]
    S --> P["PointNet++ MSG"]
    V --> I["1 个全局图像特征与 49 个图像块"]
    P --> G["1 个全局形状特征与 10 个局部点群"]
    I -->|查询| A["图像读取点云"]
    G -->|键和值| A
    G -->|查询| B["点云读取图像"]
    I -->|键和值| B
    A --> H["残差、前馈与四分类头"]
    B --> H
    H --> C["白色、姿态、唯一目标与行程检查"]
    S --> C
    C --> M["MoveIt 2 与 H743 软件在环"]
```

| 组件 | 采用的实现 | 选型依据 |
| --- | --- | --- |
| 同步输入 | [MuJoCo、ROS 2 和 Open3D](../../homemate/rgbd/transport.py) | 使用同一时间戳的 RGB、米制深度、相机内参与 PointCloud2，保留旧版标定、分割和夹爪几何 |
| 二维特征 | [CLIP ViT-B/32 量化 ONNX](../../homemate/cross/features.py) | 从第 11 个 Transformer 层读出 49 × 768 局部特征，另取最后的 512 维图像嵌入。保留 CLIP 的图像位置信息，适合 CPU 推理 |
| 三维特征 | [PointNet++ MSG](../../homemate/rgbd/pointnet.py) | 复用从 [PointNet++ 优化项目](../../homemate/rgbd/PROVENANCE.md) 迁移并训练的 MSG。256 个 XYZ 点经过 40、10 个采样中心，输出 192 维全局特征和 10 × 96 描述子，每个描述子拼接 3 维归一化中心坐标 |
| 特征融合 | [PyTorch 双向交叉注意力 Transformer](../../homemate/cross/model.py) | 图像和点群有不同的局部结构与数量。把各组特征标准化后投影到 64 维，由两个独立的 4 头注意力块进行双向查询，每头 16 维 |
| 训练 | [冻结双编码器，训练投影、交叉注意力和分类头](../../homemate/cross/train.py) | 训练参数 193,572 个。用预计算特征减少重复编码成本，归一化统计量只取自训练划分 |
| 执行 | [实例决策](../../homemate/cross/perception.py)、[约束位姿](../../homemate/rgbd/pose.py)、[抓取恢复](../../homemate/autonomy/arm.py) | 把类别预测和接触验收分开。保留 Qwen 与受约束 ReAct、ROS 2、MoveIt 2、H743 以及抓空后的重新观测 |

**注意力如何计算**　图像序列为 50 × 64，点云序列为 11 × 64，第一项均为各自的全局特征。两个方向同时读取更新前的序列。对每个头计算 `softmax(Q Kᵀ / √16) V`。图像查询点云时每头有 50 × 11 个权重，反向为 11 × 50。各方向使用 LayerNorm、残差连接以及 64 → 128 → 64 的 GELU 前馈层。取更新后的两个全局特征及两组局部特征均值，拼成 256 维向量，经 256 → 96 → 4 分类头输出四类分数。

**语义范围**　新版使用预训练 CLIP 的图像编码器。固定任务是寻找白色带把杯，由上层任务逻辑约束。原版对每个候选匹配三条文字提示，新版在运行时无须重新编码这些提示。它是四类闭集分类器，尚不能按任意自然语言指令抓取新类别。两版得分对应不同类别集合和决策过程，数值均未经概率校准。

**共同约束**　两版对同一个实例使用相同的图像裁剪规则、点云分割、杯身拟合和控制器。单实例使用全图，多实例按投影框裁剪。原版要求两个分类器的杯子得分均不低于 0.60，几何平均不低于 0.80。新版直接要求白杯得分不低于 0.80。两版均要求白色占比至少 60%、杯把方向可见、几何有效且只有一个合格实例。高度、直径、倾角、偏航和双指行程限制见[原版抓取约束](../rgbd/README.md#融合判据与抓取边界)。没有合格目标时不会发出机械臂轨迹。

## 训练结果

![24 轮训练曲线和输入遮蔽对照](training.png)

[配对输入](pairs.npz?raw=true) · [逐轮日志与混淆矩阵](training.json) · [模型参数](../../homemate/cross/attention.npz?raw=true) · [重新推理](recheck.json)

[数据生成器](../../homemate/cross/dataset.py)在 MuJoCo 中渲染 24 组尺寸与杯把参数。每组 10 个视角，每个视角分别采集白杯、彩色杯、圆罐、苹果，得到 960 对图像与点云。每对样本由 224 × 224 的 RGB 图和同一帧可见表面的 256 个 XYZ 点组成。按组先划分后取景。同一组的颜色变化与视角变化都落在同一划分内。

| 划分 | 几何组数 | 配对样本 | 每类数量 |
| --- | ---: | ---: | ---: |
| 训练 | 16 | 640 | 160 |
| 验证 | 4 | 160 | 40 |
| 留出测试 | 4 | 160 | 40 |

- **采集**使用种子 3607，直径 74–100 mm，杯把尺度系数 0.73–1.28，偏航约 ±29°，随机改变停车位、相机朝向和物体位置。亮度增益 0.68–1.14，深度噪声标准差 0–1.25 mm，随机失深率 0–8.5%。彩色杯覆盖红、蓝、绿、黄。训练时每张图只有一件物体，完整配送与配对试验另含邻近物体。
- **文件字段**包括 `rgb`、`xyz`、`size`、`group`、`split`、`label`、`diameter`、`handle`、`color`、`view`、`settings` 和 `seed`。`split` 的 0、1、2 对应训练、验证、测试。`label` 的 0–3 对应白杯、彩色杯、圆罐、苹果。布置参数与标签不会传入预测模型。
- **优化**使用种子 377，PyTorch 2.8.0 CPU，24 轮，批量 32，AdamW，权重衰减 0.01，学习率从 0.0008 余弦退火至 0.00002，交叉熵标签平滑 0.03，梯度范数上限 1。按验证集正确数优先、交叉熵次优选择权重。
- **权重选择**第 1 轮验证集即为 160/160，验证交叉熵 0.01221。后续各轮没有同时达到更优的选择条件，发布的是第 1 轮权重。在同一环境复用冻结特征重新训练 24 轮，生成的权重 SHA-256 相同。

| 用同一组权重做推理诊断 | 测试分类正确 | 测试交叉熵 |
| --- | ---: | ---: |
| 完整模型 | 160/160 | 0.01274 |
| 用训练均值替换图像特征 | 120/160 | 0.45584 |
| 用训练均值替换点云特征 | 158/160 | 0.05040 |
| 同时绕过两个交叉注意力块及其前馈层 | 160/160 | 0.02834 |

图像特征被遮蔽后，白杯和彩色杯的同形状样本容易混淆。点云被遮蔽后，两个白杯被判作圆罐。绕过交叉注意力块后测试交叉熵升高，分类正确数不变。保持相同的投影层与分类头再次对 55 组场景复算，抓取与拒抓决定也没有改变。该诊断没有重新训练其他结构，不足以区分交叉注意力和监督分类头各自带来的增益。测试样本来自四组模拟尺寸，100% 分类准确率不能外推到真实家庭环境。

## 抓取与推理速度对照

![55 组配对试验的抓稳数、实际误抓数和延迟中位数](frames/comparison.png)

[逐次 CSV](trials.csv) · [分组统计](summary.json) · [本轮记录和新输入](paired.zip?raw=true) · [复用的原始 23 组输入](../rgbd/paired.zip?raw=true) · [验收代码](../../homemate/cross/audit.py)

### 试验设计

两版各自重置仿真，从同一停靠位置进行一次判定，允许抓取时实际执行 MoveIt 轨迹、双指闭合、抬升、收臂和保持。每组使用相同的 RGB、深度、XYZ 与点颜色。程序按数组字节核对 SHA-256，55 组场景的输入哈希各不相同。110 次试验包括拒抓。每帧只测一次物理操作，重复计时不会增加抓取样本数。

| 组别 | 布置 | 原版分数融合 | 新版特征融合 |
| --- | --- | ---: | ---: |
| 原 23 组的白杯 | 76、80、84、88、92 mm，每种三种摆位 | 14/15 | 14/15 |
| 扩展 32 组的白杯 | 77、82、87、93 mm，每种四种摆位，改变杯把尺寸和邻近物体 | 14/16 | 16/16 |
| 全部白杯抓取成功率 | 白杯抓稳数 / 目标场景数 | 28/31，90.32% | 30/31，96.77% |
| 非目标误发指令率 | 错误发出抓取的场景数 / 非目标场景数 | 0/24 | 0/24 |
| 非目标实际误抓率 | 错误抓稳物体的场景数 / 非目标场景数 | 0/24 | 0/24 |
| 总体正确率 | 白杯抓稳或非目标拒抓 | 52/55，94.55% | 54/55，98.18% |

[新增布置](../../homemate/cross/benchmark.py)的白杯偏航为 −26°、−9°、+9°、+26°，横移依次为 −18、+9、+21、−12 mm，中间两种摆位旁有苹果。杯把尺度系数按直径和摆位轮换取 0.76、0.90、1.08、1.22。全套非目标包括 12 只彩色杯、6 只圆罐、5 组苹果布置和 1 个空桌。`empty-extra` 表示场景中没有杯子，停靠一侧仍有默认的苹果干扰物。

**判定标准**　白杯必须抬升至少 10 cm，随后 10 个连续的 20 Hz 样本必须满足双侧接触力各至少 1 N、台面支撑为零、倾角不超过 10°、夹爪反馈偏差小于 0.15 mm。非目标一旦发出动作就计为错误指令，实际抓稳另记。位姿与颜色约束、运动规划器及物理验收标准相同。未使用仿真物体标签做推理，接触和运动验收依赖 MuJoCo 仿真状态。

**怎样解释变化**　全部目标的成功率上升 6.45 个百分点。只有两组结果发生变化，两组均从拒抓变为抓稳。基于这两对差异的双侧精确检验 p = 0.50。布置数量较少，0/24 也不能保证实际误抓概率为零。这里比较的是固定任务的完整软件版本，不能将差异归因于单个模块。

### 逐例分析

![87 mm 和 93 mm 白杯从拒抓到抓稳，92 mm 白杯仍被拒抓](cases.png)

- **87 mm 白杯**与苹果同框。原版杯身的 CLIP 分数为 0.63986，组合分数 0.799899，略低于 0.80 阈值。新版白杯分数 0.98446，成功抬升 13.90 cm。原版这一例对阈值和数值舍入很敏感。
- **93 mm 白杯**也与苹果同框。原版 CLIP 杯子分数为 0.43953，未达到单项门槛，组合分数 0.66295。新版为 0.98485，成功抬升 13.90 cm。
- **92 mm 白杯**在 `mug-92-1` 被拆成 1,572 点的杯身与 203 点的杯把。新版对杯身给出 0.88863 的白杯分数，但方向无法观测。两个版本均按抓取约束拒抓。视频中的 92 mm 白杯有不同的摆位，杯把正常分割。
- 两版均有白色比例和杯把可见性检查。升级后仍保留这些条件，24 个非目标均拒抓的结果包含这些检查的贡献。

### 速度与计算成本

使用 Intel Xeon Platinum 8573C 云主机，4 核 CPU 配额，ONNX Runtime 使用 2 个推理线程，PyTorch 推理使用 1 个线程。每帧每种配置预热一次，再按三种配置的全部 6 种排列轮换顺序，让每种配置出现在各位置的次数相同。每种配置共 55 × 6 = 330 次，合计 990 条。每轮用同一份实测 Open3D 反投影耗时，分别加上各配置的分割、裁剪、模型推理、位姿估计和决策耗时。未计入渲染、ROS 传输、模型加载、规划和运动。P95 取最近秩。

| 配置 | 检测中位数，不含反投影 | 完整感知中位数 | 完整感知 P95 |
| --- | ---: | ---: | ---: |
| 原版分数融合 | 75.88 ms | 77.53 ms | 142.03 ms |
| 原版缓存三条 CLIP 文本嵌入，仅作计时对照 | 76.51 ms | 78.26 ms | 143.11 ms |
| 新版双向交叉注意力 | 77.73 ms | 79.34 ms | 145.96 ms |

新版的感知中位数增加 1.81 ms，约 2.34%，P95 增加 3.93 ms。缓存提示的原版与原版产生相同的决定，本轮没有观察到明显加速。新旧差异小于许多帧间差异。多实例会触发多次模型推理，时间也受主机调度影响。此前四方案报告采用其他轮次、场景和计时顺序，本文只比较同轮复测。

## 复现实验

### 核对已发布记录

以下命令都在仓库根目录运行。主机只需 Python 3.12 标准库即可检查已发布的文件、候选分数、抓取条件、接触序列、汇总与控制器终态。

```bash
python -m homemate.cross.audit
python -m homemate.autonomy.verify docs/cross/delivery.zip
sha256sum -c docs/cross/SHA256SUMS
```

`paired.zip` 保存 110 条试验记录、32 组新增输入及 `latency.json`。原来的 23 组输入与[原版数据包](../rgbd/paired.zip?raw=true)逐字节相同，因此共用原文件。试验 JSON 的 `series` 依次记录仿真秒数、动作阶段、夹爪间距毫米数、物体中心高度米数、两侧夹指法向力、桌面支撑力、倾角度数、控制器周期数。`delivery.zip` 单独保存六个配送场景。

### 安装与运行

本轮使用 Linux x86-64、Python 3.12、ROS 2 Jazzy、MoveIt 2.12.4、MuJoCo 3.17.0、Open3D CPU 0.20.0、PyTorch 2.8.0+cpu、ONNX 1.19.1 和 ONNX Runtime 1.32.0。安装 Micromamba、C99 编译器和支持 EGL 的 OpenGL 驱动。已有项目的 MoveIt 环境可跳过创建步骤。

```bash
micromamba create -y -p "$PWD/runs/moveit" -f environment-moveit.yml
PY="$PWD/runs/moveit/bin/python"
"$PY" -m pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu
"$PY" -m pip install -r requirements-cross.txt pytest
export MUJOCO_GL=egl OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
"$PY" -m homemate.embodied.fetch
"$PY" -m homemate.autonomy.qwen
"$PY" -m homemate.cross --scenario recovery
"$PY" -m homemate.cross --scenario all
"$PY" -m homemate.autonomy.verify runs/cross/delivery --archive runs/cross/delivery.zip
```

[CLIP](../../homemate/embodied/fetch.py) 和 [Qwen](../../homemate/autonomy/qwen.py) 首次下载约 675 MB，按固定版本和 SHA-256 核验。仓库包含 [MSG 权重](../../homemate/rgbd/weights/msg.npz?raw=true)和[融合网络权重](../../homemate/cross/attention.npz?raw=true)。首次加载时在内存中提取经过校验的 CLIP 视觉子图，原始 ONNX 文件保持不变。`--agent rules` 可跳过 Qwen，`--weights 路径` 可指定训练后的融合头。原版入口保留为 `"$PY" -m homemate.rgbd --scenario all`。

### 重新推理与训练

```bash
"$PY" -m homemate.cross.recheck
"$PY" -m pytest -q tests/test_cross.py
"$PY" -m homemate.cross.features --data docs/cross/pairs.npz
"$PY" -m homemate.cross.train --data docs/cross/pairs.npz --out runs/cross/trained
"$PY" -m homemate.cross --scenario recovery --weights runs/cross/trained/attention.npz --out runs/cross/retrained
```

`recheck` 重新运行留出集分类，从原始深度图重建点云，核对两版的 110 次决定、位置、夹爪目标及 76 个实例的双向注意力摘要。`features` 缓存两侧特征并绑定数据与编码器哈希。要从头渲染，可运行以下命令替代上面的特征和训练步骤。训练过程无需 Qwen。

```bash
"$PY" -m homemate.cross.dataset --seed 3607
"$PY" -m homemate.cross.features
"$PY" -m homemate.cross.train --seed 377 --epochs 24
```

### 重新测量并重建视频

```bash
"$PY" -m homemate.cross.benchmark --mode all
"$PY" -m homemate.cross.benchmark --mode latency
"$PY" -m homemate.cross.audit --pack runs/cross/bench --out runs/cross/report
"$PY" -m homemate.cross.plots
python -m zipfile -e docs/cross/delivery.zip runs/cross/published
"$PY" -m homemate.autonomy.replay --episode runs/cross/published/recovery --comparison docs/cross/summary.json --out runs/cross/demo.mp4 --stills runs/cross/frames
ffmpeg -v error -xerror -i runs/cross/demo.mp4 -f null -
```

使用新环境或新配置时请选新的 `--out` 目录，保证两版共享同一组输入。`--mode fusion` 和 `--mode cross` 可单独运行，计时另行执行。`plots` 由发布数据重画训练与个案图。重建视频需要 FFmpeg 的 libx264 编码器与 Noto Sans CJK 字体。规划器、渲染器和 CPU 的差异会改变时间和部分浮点数值。

[自动化测试记录](tests.txt)包含主环境 203 项通过、5 个依赖相关跳过条目。独立环境另完成 25 项 CAD 与有限元测试和 1 项策略训练测试。

## 验证边界

场景使用已知地图、已标定台面、近直立圆柱杯和单视角模拟深度。两种感知方案均在停车后执行，不承担 200 Hz 的控制周期。ROS 2、MoveIt 2 和 H743 控制核心参与软件在环验证，真实电机、PCB、夹爪和相机尚未联调。本轮没有验证实机力限、反光与透明表面、严重遮挡或任意新类别的抓取。
