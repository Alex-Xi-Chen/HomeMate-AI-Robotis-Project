# HomeMate 主管决策与机械臂模仿学习

[项目首页](../../README.md) · [60 秒演示 MP4](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Imitation.mp4) · [源码](../../homemate/imitation/) · [示教数据](expert.zip) · [训练权重](weights/) · [逐次结果](trials.csv) · [复现实验](#复现实验)

**任务是找到白色咖啡杯，送到客厅桌上。** 机器人要自己选择先搜哪张桌子，识别干扰物，夹起杯子，运到客厅并放稳。每位主管分别搭配三种抓取方法，构成六组闭环实验。新入口默认使用 Llama 3.2-3B-Instruct 和 SmolVLA。原 Qwen 和 MoveIt 2 均保留，两个选项可以独立切换。

**这批场景中六组都完成了全部任务。** 差异主要体现在搜索顺序和计算成本。Llama 先去边桌，Qwen 先去厨房。10 个可交付场景中有 6 个白杯在边桌，先搜边桌使平均配送仿真时间缩短约 15 秒。CPU 上 Qwen 选点更快，Diffusion Policy 生成抓取动作最快。两种主管都只对同一个英文开局做二选一，不能据此评价通用推理能力。

[![三种方法抓取同一厨房白杯，显示双指接触力与 H743 间距反馈](../media/HomeMate-Imitation-preview.gif)](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Imitation.mp4)

## 技术选型

![主管选择地点、感知确认目标、操作执行动作](architecture.png)

| 决策位置 | 选用的实现 | 在本实验中的作用 |
| --- | --- | --- |
| 主管 | [Llama 3.2-3B-Instruct](../../homemate/imitation/supervisor.py)，GGUF Q4_K_M，llama.cpp | 量化后约 2.02 GB，可在 CPU 本地运行。给合法工具逐个绑定字母，读取下一词元分数，选最高者。输入上限 512 个词元。 |
| 原主管 | [Qwen2.5-0.5B-Instruct](../../homemate/autonomy/qwen.py)，ONNX INT8 | 保留轻量基线。两个模型使用相同英文任务、系统规则和候选描述，各自采用原生对话模板。 |
| 协作和感知 | [LangGraph 六个角色](../team/README.md)、SQLite、CLIP、PointNet++ MSG、双向交叉注意力 | 沿用 D 组换视角复核，在每次任务开始前新建数据库。448 × 448 RGB-D 经 Open3D 反投影，估计杯心、把手朝向及夹爪开度。固定感知权重。 |
| 示教和规划基线 | [MoveIt 2、KDL、OMPL RRTConnect](../../homemate/manipulation/planner.py) | 生成可复用示教。对照组在线执行三次逆解与四段规划，学习组独立生成抓取姿态。 |
| 预训练动作策略 | [LeRobot SmolVLA](../../homemate/imitation/smol.py) 和[新动作头](../../homemate/imitation/learning.py) | 复用预训练视觉语言模型与动作专家，单幅 RGB、固定取杯指令和低维状态共同预测四个关键姿态。 |
| 轻量动作策略 | [Diffusion Policy](../../homemate/imitation/learning.py) | 从头训练小型图像编码器和时序 U-Net，在同一批示教上比较不依赖视觉语言预训练的策略。 |
| 执行 | ROS 2 Jazzy、[MuJoCo](../../homemate/autonomy/scene.py)、[STM32H743 C 固件软件在环](../../homemate/autonomy/firmware.py) | 六轴跟踪关节轨迹，轮子和夹爪由虚拟驱动闭环反馈。保留激光制动、四邻域 A* 和 Nav2 NavFn 可达性检查。 |

主管只接收目标、最近的工具观察和合法选项。只有一种合法动作时由守卫直接执行。主实验 459 个动作中有 72 次调用语言模型，每次都发生在第一步。两个候选分别是距起点 4 步的边桌和 10 步的厨房。后续决策由传感器、角色提议和安全规则约束。主管没有关节写权限。两位主管均使用现成权重，本次训练集中在抓取策略。

### 抓取模型实际控制什么

[策略输入](../../homemate/imitation/protocol.py)包含当前 RGB、以里程计为参考的杯心三维坐标、相对偏航、视觉估计夹爪开度、六轴实测角度、双指间距，共 12 个低维量和一张图。深度经过公共感知模块转换成几何量。SmolVLA 另接收固定指令 `Pick up the white coffee mug and retract the arm.`。策略看不到仿真物体真值、测试标签或专家逆解。

两种学习策略每次抓取推理一次，输出 `4 × 7` 数组，按接近、下探、抬升、收臂排列。每行含六个关节角（rad）和开度（mm）。接近时保持 126 mm，下探后对后三行开度取均值，限制到 84–100 mm。抓取期间不滚动更新整段预测。底层按关节反馈和接触力执行，夹爪闭合后先检查双指夹持，再抬升。

[动作检查](../../homemate/imitation/motion.py)拒绝非有限值、越限关节、收臂偏差超过 0.04 rad、开度与测量偏差超过 1.5 mm 的预测。前三个末端位置用独立 MuJoCo 状态做正向运动学校验，容差 12 mm，竖直方向偏差不超过 6°。每段从当前实测角度开始，以五次多项式插值，按 1.4 rad/s 和 1.85 rad/s² 约束时间。MoveIt 规划场景逐个检查 25 ms 轨迹点，末端关节跟踪误差须在 0.015 rad 内。发现异常会停止，禁止悄悄改用专家轨迹。离散碰撞检查无法提供连续碰撞或硬件安全保证。

**学习范围限于停车后的抓取。** 三组共用送货导航、放置规划、接触验收和故障处理。位置、姿态、力和电机反馈由仿真或软件在环提供，未接实机，未标定真实相机、抓取摩擦系数或控制器实时性能。

## 示教数据与训练

![四个真实相机输入样例及筛选结果](teaching.png)

[采集器](../../homemate/imitation/collect.py)使用停靠在边桌前的同一台机器人。用不同种子生成训练和验证布局，重置时改变杯径（79–95 mm）、横向偏移（±29 mm）、朝向（±19°）、杯把尺寸、停车误差、照明和干扰物，交替使用正面与斜上方相机。只有抬升至少 100 mm、收臂后连续 10 个 50 ms 采样保持双指各至少 1 N、无桌面支撑且杯身倾角不超过 10° 的轨迹才用于训练或选模。另核对 H743 零故障、关节跟踪和开度反馈。

| 用途 | 随机种子 | 布局 | 通过 | 感知拒绝 |
| --- | ---: | ---: | ---: | ---: |
| 参数训练 | 40312 | 64 | 61 | 3 |
| 选取权重 | 40313 | 16 | 15 | 1 |

[expert.zip](expert.zip) 保留 80 次原始观测与结果，每次包含一帧动作前 RGB-D、相机标识、位姿和控制日志。`series` 每行依次为仿真秒、阶段、实测开度（mm）、杯心高度（m）、两侧夹指及桌面法向力（N）、倾角（°）、控制器时钟和完整 `qpos`。`plans` 提供逐段时间与指令，标签取各段最后一个规划点与开度目标。RGB-D 用[无损编码](../../homemate/ablation/archive.py)保存，可还原 float32 深度和投影点云。所有示教和测试输入均经过摘要去重检查，训练与验证归一化只用 61 条训练示教估计均值和尺度。

### 两种策略如何训练

- **SmolVLA** 严格加载 `lerobot/smolvla_base`，冻结 450,046,176 个参数，使用 LeRobot 0.4.4 的视觉语言层与动作专家。图像缩放到 256 × 256，使用单相机、4 步动作、32 维填充和适配本体的状态排列。为每条训练示教分层抽取 12 个噪声时间，共 732 个带噪样本。缓存冻结特征、原始速度和专家隐层。新动作头结合专家特征、原预测终点、阶段、时间和状态分支，以时间加权流匹配误差训练前 7 维。推理时重新编码观测并做 5 步 Euler 积分。该实现只更新输出头。
- **Diffusion Policy** 使用 48 × 48 RGB、两层卷积编码器、FiLM 条件时序 U-Net 和独立训练的状态分支。对四个姿态做 100 步余弦加噪，回归干净动作，推理时用 10 步 DDIM 采样。此处按本体动作空间自行实现，未使用外部训练权重。
- **共同设置** 训练种子 48271，AdamW，学习率从 0.003 余弦退火到 0.00008，权重衰减 0.0001，梯度范数上限 1.0，EMA 衰减 0.97。SmolVLA 和 Diffusion Policy 的批量分别为 48、24。每 150 步评估一次，以验证集归一化均方误差最低选模。推理噪声种子 72177，每次取固定初始噪声。每种策略只训练一个种子。

| 训练结果 | SmolVLA 动作头 | Diffusion Policy |
| --- | ---: | ---: |
| 可训练参数 | 44,191 | 54,439 |
| 最佳步数 | 1,800 | 1,800 |
| 末 150 步平均训练损失 | 0.00006720 | 0.00006657 |
| 验证集归一化 MSE | 0.00013594 | 0.00013317 |
| 六轴角度 MAE | 0.539 mrad | 0.535 mrad |
| 六轴绝对误差 P95 | 2.591 mrad | 2.329 mrad |
| 闭合开度 MAE | 0.0310 mm | 0.0277 mm |
| 优化与验证用时 | 20.97 s | 26.08 s |
| 训练日志和逐条预测 | [smolvla.json](smolvla.json) | [diffusion.json](diffusion.json) |
| 本轮训练权重 | [动作头](weights/smolvla.safetensors) | [完整策略](weights/diffusion.safetensors) |

用时不含模型加载和数据读取。SmolVLA 另用约 32.72 秒生成冻结特征。固定示教包在独立目录重新训练后，两组训练曲线、验证预测和权重张量均与发布版本一致。每组角度误差取 15 × 4 × 6 个值，开度只计闭合阶段的 15 × 3 个值。这些指标度量对专家的拟合程度。

![验证集关节角 MAE 与训练步数](validation.png)

**模型有多依赖图像？** 保留每条验证轨迹的几何测量与关节状态，仅将输入图像循环错开一张。SmolVLA 的关节角 MAE 从 0.539 升到 0.608 mrad，Diffusion Policy 从 0.535 升到 0.945 mrad。两者都对图像有反应，后者在这次错配中变化更大。低维量已经包含 RGB-D 测得的几何信息。这项[离线敏感性检查](sensitivity.json)没有重新训练或执行抓取，无法单独证明预训练骨干或语言指令的贡献。

## 六组闭环对照

[逐次 CSV](trials.csv) · [汇总 JSON](summary.json) · [12 个布局定义](../../homemate/imitation/protocol.py) · [独立核查实现](../../homemate/imitation/report.py)

| 主管 | 抓取方法与原始记录 | 任务成功 | 正确送达 | 抓稳 / 尝试 | 无目标误抓 | 配送均时（仿真秒） | 落点平均误差 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | [MoveIt 2](qwen-moveit.zip) | 12/12 | 10/10 | 10/10 | 0/2 | 93.370 | 0.362 mm |
| Qwen | [SmolVLA](qwen-smolvla.zip) | 12/12 | 10/10 | 10/10 | 0/2 | 92.365 | 0.477 mm |
| Qwen | [Diffusion Policy](qwen-diffusion.zip) | 12/12 | 10/10 | 10/10 | 0/2 | 92.375 | 0.436 mm |
| Llama | [MoveIt 2](llama-moveit.zip) | 12/12 | 10/10 | 10/10 | 0/2 | 78.495 | 0.387 mm |
| Llama | [SmolVLA](llama-smolvla.zip) | 12/12 | 10/10 | 10/10 | 0/2 | 77.520 | 0.421 mm |
| Llama | [Diffusion Policy](llama-diffusion.zip) | 12/12 | 10/10 | 10/10 | 0/2 | 77.510 | 0.397 mm |

- **任务成功率**每组 100%，计 10 次正确送达和 2 次无目标时不伸爪、报告未找到。正确送达要求取物台和目标正确，运送时持续双侧夹持，松爪后由桌面支撑，杯心距目标不超过 25 mm、倾角不超过 4°，连续 10 个采样保持稳定。配送均时、落点误差只计算 10 次正确送达。
- **抓取成功率**每组 100%，按有目标场景中实际抬升且夹稳的次数除以尝试次数。60 次抓取全部首次成功。测试集没有因模型预测触发安全拒绝，60 次送达和 12 次拒抓都保留了原始记录。每个 ZIP 中包含 `result.json`、`plans.json`、`trace.jsonl`、`world.json` 和无损 RGB-D。统计包含 540 段机械臂轨迹、111,756 个 H743 反馈采样、零推车接触。
- **场景与配对**。边桌有普通杯、小杯、暖光、遮挡、短把和多干扰叠加 6 个场景，厨房有普通杯、混放、推车和靠边 4 个场景。另有带侧扣密封罐、没有白杯 2 个拒抓场景。每次重置物理状态与记忆。同一主管下三种抓取方案的全部观测摘要相同。不同主管走的路线会改变拍摄位置与观测次数。
- **样本限制**。六组复用了同一批 12 个布局，不能当作 72 个独立环境。每个组合只有 10 个可交付样例、一次固定噪声设置，测试集未覆盖陌生杯型、真实相机漂移或不规则物体。本轮抓取成功率相对 Qwen + MoveIt 2 的差值为 **0 个百分点**。没有证据表明三种策略在复杂家庭环境中等效。

![六组成功率和时间](results.png)

### 搜索顺序的代价

同用 MoveIt 2，边桌场景中 Llama 用 66.70 秒送达，Qwen 绕行厨房后用 99.75 秒。厨房场景中 Llama 用 97.55 秒，Qwen 用 84.95 秒。在推车场景里，Llama 组发现障碍后各绕行一次，Qwen 组的路线没有触发绕行。**改变杯子分布会改变胜负。** 两组都采用相同的安全与导航逻辑。

![相同主管在两处取杯的耗时](routes.png)

另外用[原多智能体入口](../../homemate/team/__main__.py)运行了一次独立的[恢复实验](recovery.zip)。保留原中文任务、Llama 主管、MoveIt 2 抓取。机器人检测推车并绕行，换视角复核后首次抓取人为偏移 72 mm，抓空后收臂重新定位，第二次抬升成功并稳定放置。共 15 个动作、120.75 秒仿真时间。该试验单列，未计入六组或作为学习策略恢复能力的证据。

## 推理速度

在 4 核配额的 Xeon Platinum 8573C 云环境上，无 GPU。结束训练与批量仿真后，使用[独立计时脚本](../../homemate/imitation/profile.py)逐一测量，各模型推理线程设为 1，先预热一次。数据来自 [profile.json](profile.json)，含每次原始耗时、调用顺序、提示和参考归档摘要。

| 计时项 | 输入和输出 | 次数 | 中位数 | P95 |
| --- | --- | ---: | ---: | ---: |
| Qwen2.5-0.5B | 固定英文开局，二选一 | 10 | 506.31 ms | 537.13 ms |
| Llama 3.2-3B | 相同开局与选项 | 10 | 5,434.80 ms | 5,676.36 ms |
| MoveIt 2 | 3 次 KDL 逆解与 4 次轨迹规划 | 20 | 29.30 ms | 52.79 ms |
| SmolVLA | 图像与状态编码、5 步流积分，输出 4 个关键姿态 | 20 | 816.57 ms | 955.73 ms |
| Diffusion Policy | 图像与状态编码、10 步 DDIM，输出 4 个关键姿态 | 20 | 4.85 ms | 5.38 ms |

主管计时包含提示编码、模型前向与选择，排除装载。Llama 的中位耗时约为 Qwen 的 10.7 倍，模型大小、量化类型和执行后端都不同。抓取计时取 Llama + MoveIt 2 的 10 个正例，正序、逆序各一轮。学习策略接收相同取杯观测和实测关节。MoveIt 2 从各段起点恢复原场景，计入求解器内置碰撞检查和轨迹生成，不计场景重建。学习策略只计到原始预测返回，额外的末端检查、五次插值、规划场景检查和轨迹发送均未计入。三者都不计公共感知和物理运动。

**解释差异时应区分模型预测、可执行路径和实际配送。** Diffusion Policy 的预测延迟最低，它仍需生成并检查整条轨迹。并行仿真中，Llama 组 SmolVLA 和 Diffusion Policy 的额外轨迹检查与插值中位时间分别为 38.55 和 16.76 ms，主机负载不同，不能直接加到上表。原始逐次记录中的 `selection_ms`、`generate_ms`、`guard_ms` 和 `wall_s` 受多进程负载影响。`sim_s` 只统计仿真时钟，推理时仿真暂停。学习组配送快约一秒也受轨迹插值和时间参数化的影响。

**选择建议**　想研究语言与动作预训练时可用 Llama + SmolVLA。若只在这台 CPU 上执行固定英文取杯任务，优先试 Qwen + Diffusion Policy，并保留 MoveIt 2 基线和轨迹检查。面向实机，还需补充延迟期间的状态更新、相机标定、运动限位与独立硬件急停验证。

![两个主管和三种抓取方法的预热后中位耗时](speed.png)

## 复现实验

从仓库根目录操作。已有归档使用 Python 3.12 和 NumPy 即可检查，不需要基础模型或 ROS。脚本重建许可、记忆、传感器输入、动作序列和日志统计，将结果与仓库中的 JSON、CSV 逐项比对。

```bash
python -m homemate.imitation.data
python -m homemate.imitation.report
sha256sum -c docs/imitation/SHA256SUMS
```

### 安装环境和基础权重

完整实验使用 Linux x86-64、Python 3.12、EGL、C99 与 C++17 编译器、Micromamba。生成视频还需 FFmpeg、libx264 及 Noto Sans CJK 字体。已有 [MoveIt 环境](../../environment-moveit.yml)的用户可跳过第一条创建命令。LeRobot 只加载固定版本的 SmolVLA 专家模块，单独用 `--no-deps` 安装，避免拉入硬件驱动和其他策略的依赖。依赖见 [requirements-imitation.txt](../../requirements-imitation.txt)。

```bash
micromamba create -y -p "$PWD/runs/moveit" -f environment-moveit.yml
PY="$PWD/runs/moveit/bin/python"
"$PY" -m pip install torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cpu
"$PY" -m pip install --only-binary=:all: llama-cpp-python==0.3.38 --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
"$PY" -m pip install -r requirements-imitation.txt pytest
"$PY" -m pip install --no-deps lerobot==0.4.4

export MUJOCO_GL=egl AMENT_PREFIX_PATH="$PWD/runs/moveit"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 LP_NUM_THREADS=1
export ROS_AUTOMATIC_DISCOVERY_RANGE=OFF LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false
export TOKENIZERS_PARALLELISM=false
"$PY" -m homemate.embodied.fetch
"$PY" -m homemate.autonomy.qwen
"$PY" -m homemate.imitation.assets
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
```

首次下载 CLIP、Qwen、Llama、SmolVLA 和分词器等约 3.6 GB。模型放在本地 `runs/`，基础权重不随仓库分发。[下载器](../../homemate/imitation/assets.py)固定上游提交并校验 SHA-256，缺文件或摘要不符会报错。若只需要其中一组新增权重，可用 `--group llama` 或 `--group smolvla`。Diffusion Policy 使用仓库内的训练权重，无需 SmolVLA 基础模型。

### 跑一次和复核已有结果

```bash
"$PY" -m homemate.imitation --scenario kitchen --out runs/demo-llama
"$PY" -m homemate.imitation --head llama --arm diffusion --scenario mixed --out runs/demo-diff
"$PY" -m homemate.imitation --head qwen --arm moveit --scenario cart --out runs/demo-ref
"$PY" -m homemate.imitation.recheck
"$PY" -m pytest -q tests/test_imitation.py
```

同一输出目录的同名任务已有记忆时会拒绝重复写入。`recheck` 从 80 个示教布局和 138 帧测试观测重算视觉，复算 177 次 NavFn 路径可达性和 40 次学习策略动作。72 次主管选择按模型及完全相同的输入去重后重算分数。`report` 另行检查每次调用和物理轨迹。完整结果见[测试记录](tests.txt)。

### 重训、运行六组和重新制图

以下命令会改写本地同名训练及实验产物，建议在独立工作副本运行。直接使用发布的 `expert.zip` 时跳过前两行。重新采集时可按 `--shards N --shard i` 分配布局，并行进程使用不同 `ROS_DOMAIN_ID`。重新规划含随机性，轨迹与时间可能变化。

```bash
"$PY" -m homemate.imitation.collect
"$PY" -m homemate.imitation.data --pack
"$PY" -m homemate.imitation.smol
"$PY" -m homemate.imitation.train smolvla
"$PY" -m homemate.imitation.train diffusion
"$PY" -m homemate.imitation.probe
for head in qwen llama; do
  for arm in moveit smolvla diffusion; do
    "$PY" -m homemate.imitation --head "$head" --arm "$arm" --scenario all
  done
done
"$PY" -m homemate.imitation.archive
"$PY" -m homemate.imitation.report --write
"$PY" -m homemate.imitation.profile
"$PY" -m homemate.imitation.replay
"$PY" -m homemate.imitation.video
```

额外恢复试验使用原多智能体入口，可单独重跑。`team` 入口仍将 Qwen 作为历史基线的默认主管。若重新生成 `recovery.zip`，请在 `report` 前运行下列命令。

```bash
"$PY" -m homemate.team --mode D --policy llama --scenario recovery --out runs/imitation/legacy-smoke
"$PY" -m homemate.imitation.archive --recovery
```

[60 秒中文无声视频](../media/HomeMate-Imitation.mp4?raw=true)前 24.1 秒介绍控制接口、示教、验证曲线和路线。24.1–47.0 秒按三个 Llama 组的 `kitchen` 日志重绘 MuJoCo 状态，按阶段归一化播放速度，保留原始仿真时间、指距和双侧法向力。最后 13 秒给出六组结果和单独测速。三幅画面独立取自各自的 `qpos`，可用[抬升截图](lift.png)对照。

## 来源与许可

**Built with Llama**。Llama 3.2 is licensed under the [Llama 3.2 Community License](https://www.llama.com/llama3_2/license/), Copyright © Meta Platforms, Inc. All Rights Reserved. 使用前请阅读 [Acceptable Use Policy](https://www.llama.com/llama3_2/use-policy/)。项目使用 [Meta 原始模型](https://huggingface.co/meta-llama/Llama-3.2-3B-Instruct)的 [bartowski GGUF 量化版本](https://huggingface.co/bartowski/Llama-3.2-3B-Instruct-GGUF)，未经本项目再训练。原主管为 [Qwen ONNX INT8](https://huggingface.co/onnx-community/Qwen2.5-0.5B-Instruct)。

SmolVLA 参考[论文](https://arxiv.org/abs/2506.01844)、[LeRobot 代码](https://github.com/huggingface/lerobot/tree/v0.4.4/src/lerobot/policies/smolvla)、[基础权重](https://huggingface.co/lerobot/smolvla_base)和 [SmolVLM2 的分词器与配置](https://huggingface.co/HuggingFaceTB/SmolVLM2-500M-Video-Instruct)。Diffusion Policy 参考 [Chi 等的原论文与项目](https://diffusion-policy.cs.columbia.edu/)。各上游代码与模型适用各自许可。
