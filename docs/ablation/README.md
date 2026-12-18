# 交叉注意力对抓取成功率的贡献

[返回首页](../../README.md) · [下载高清 MP4](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Ablation.mp4) · [完整源码](../../homemate/ablation/) · [六份权重](../../homemate/ablation/weights/) · [训练记录](training.json) · [独立规划明细](trials.csv) · [受控复测明细](locked-trials.csv) · [复现步骤](#复现步骤)

**结论**　在 80 个含白杯的仿真布局上，重新训练的自注意力和交叉注意力模型使用相同运动轨迹时，都抓稳了 **71 只白杯，成功率 88.75%**。40 个无白杯布局均未误抓。交叉注意力带来的抓稳率差值为 **0.00 个百分点**，保守 95% 区间为 **−5.33 到 +5.33 个百分点**。在本次任务、训练规模和安全检查下，未检出独立增益。这个样本量仍然允许几个百分点的真实差异。

[![两组仿真抓取的加速预览](../media/HomeMate-Ablation-preview.gif)](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Ablation.mp4)

66.8 秒的 1280 × 720 H.264 无声视频从每次独立规划记录的 20 Hz 关节位置回放，动作段按 3 倍速播放。若浏览器无法播放，请直接下载 MP4，或查看[遮挡抓取](mug-occlusion-00.png)、[三重干扰](mug-combined-00.png)、[收臂滑脱](mug-clean-11.png)和[最终结果](conclusion.png)。仿真中未连接实物 PCB 或机械臂。

**视频定位**　00:00 五类布局，00:05 融合与训练，00:16 遮挡抓取，00:24 暖色侧光拒抓，00:29 三重干扰，00:37 滑脱复盘，00:46 主试验汇总，00:53 相似物体误抓，01:00 受控结论。

## 为什么做两轮抓取

[上一次实验](../cross/README.md)比较分数融合与新网络，相关变化还包括分类器、训练数据和特征表示。绕过已训练网络中的注意力块也保留了训练时的影响。本轮从随机初始化开始，分别训练一个模态内自注意力对照组和一个双向交叉注意力实验组。两组都使用 RGB 和深度，分类头中都融合了图像与点云信息。

1. **独立规划**。每个布局分别重置两次机器人，交替改变模型出场顺序，两次各自运行感知、MoveIt 2 规划、夹爪控制和 MuJoCo 接触仿真。80 个正例中，两组同时抓稳 70 次，同时失败 9 次，仅交叉注意力组抓稳 1 次。差值 +1.25 个百分点，保守 95% 区间为 −5.31 到 +7.71 个百分点，双侧精确 McNemar 检验 p = 1.00。
2. **控制运动轨迹的补充复测**。在第一轮发现相同指令产生不同结果后，对全部 120 个布局反转出场顺序并再次独立重置。只在同一静态布局、实测六轴起点与目标关节角完全一致时，共用该段 MoveIt 2 轨迹。两个模型仍分别运行识别、ROS 2、H743 控制器和物理引擎。120 对动作决定全部一致，其中 72 对有运动。核对轨迹校验值、逐步关节状态校验值、接触力及结果均一致。71 对同时抓稳，9 对同时失败，双侧 p = 1.00。

![每类布局的独立规划和控制轨迹后抓稳数](comparison.png)

| 条件 | 独立规划 · 自注意力 | 独立规划 · 交叉注意力 | 受控 · 自注意力 | 受控 · 交叉注意力 | 受控失败原因 |
| --- | ---: | ---: | ---: | ---: | --- |
| 常规台面 | 15/16 | 16/16 | 16/16 | 16/16 | 全部抓稳 |
| 前景遮挡 | 16/16 | 16/16 | 16/16 | 16/16 | 全部抓稳 |
| 复杂光照 | 12/16 | 12/16 | 12/16 | 12/16 | 4 次白色比例不足 |
| 多物体混放 | 15/16 | 15/16 | 15/16 | 15/16 | 1 次未得到可抓位姿 |
| 三种干扰叠加 | 12/16 | 12/16 | 12/16 | 12/16 | 2 次位姿不合格，1 次颜色不合格，1 次碰撞检查停止 |
| **合计** | **70/80** | **71/80** | **71/80** | **71/80** | **9 次未抓稳** |

**统计口径**　以白杯布局为配对单位。主试验是 120 个不同布局，独立规划和受控复测各 240 次运行。分母包含拒抓、规划失败和滑脱。每种方法对 40 个无白杯布局的误发抓取指令和实际抓稳非目标均为 0/40。重复测量和三个训练种子均不扩大独立样本数。受控复测是发现差异后做的归因检查，不能和第一轮合并来缩小区间。

[统计代码](../../homemate/ablation/statistics.py)用交叉独赢数减自注意力独赢数，再除以白杯数。对两种独赢概率分别算 97.5% 双侧 Clopper–Pearson 区间，以 Bonferroni 法相减得到保守的 95% 区间，即使两组结果完全一致也保留不确定性。区间按独立抽取的混合布局近似计算，场景比例固定且几何模板相似。各子组用作描述，未宣布子组显著性。

## 哪一步决定了结果

![相同位姿下不同规划导致的收臂差异](mug-clean-11.png)

- **收臂滑脱**。在 `mug-clean-11`，自注意力和交叉注意力的白杯概率分别为 0.97995 和 0.98109。两次都下发 84.0 mm 的夹爪目标和完全相同的抓取位姿。独立规划时前一次在收臂阶段一侧夹指接触力降到 0 N，后一次持续抓稳。受控复测时两次都抓稳。因此第一轮多出的 1 次成功没有对应的感知决定变化。
- **暖色光照**。`mug-lighting-00` 的交叉注意力概率为 97.79%，但只有 46.2% 的实例点符合白色条件，低于 60%。两组都未发出抓取动作。
- **碰撞检查**。`mug-combined-10` 的两组概率均超过 98%，夹爪目标均为 86.6 mm。完成接近段后，MoveIt 2 在下降规划时返回 `arm_collision`，机器人停止。
- **分类器的实际作用**。每组处理 228 个实例。共有 72 个正例候选通过位姿和颜色检查，最低白杯概率为自注意力 0.97273、交叉注意力 0.96970，均高于 0.80。负例没有候选通过这两项检查。离线逐一改用单个种子，或暂时忽略分类阈值，120 个布局的最终动作都未改变。另有 32 个白杯布局出现多个高分片段或邻近物体，概率高本身无法保证选对实例。[逐项诊断](diagnostics.json)

![强侧光下两种分类器都通过，但白色比例未通过](lighting.png)

## 外观相似的额外挑战

主试验中，几何和颜色检查已经拦截了全部非目标。为检查分类器在外形相似时的价值，主试验结束后增加了 40 个布局，保持原六份权重、阈值和控制器不变。每类条件增加四对短把白杯与带实体侧扣的封盖圆罐。每对共用直径、摆位、光照与遮挡设置，两个模型各自运行，共 80 次接触仿真。该探索性测试单独统计。

| 额外挑战 | 自注意力 | 交叉注意力 |
| --- | ---: | ---: |
| 短把白杯抓稳 | 19/20，95% | 19/20，95% |
| 密封罐误发指令 | 1/20，5% | 1/20，5% |
| 密封罐误抓并保持 | 1/20，5% | 1/20，5% |

![额外挑战中的短把白杯、误抓密封罐和正确拒抓样例](challenge.png)

**分类器改变了哪些决定？** 离线仅保留颜色、几何和唯一候选检查时，20 个密封罐中有 19 个会触发抓取。两种模型都拦下了其中 18 个。这里的 19 次是离线推算的指令数，没有为这个无分类器的假设执行抓取。两种实际模型最终都误抓 `can-extra-lighting-3`，该罐在冷色聚光下的白杯概率分别为 95.82% 和 94.76%，均下发 88.3 mm 的开度，实际抬升 139 mm。下一轮应优先加入带扣罐、窄杯把和反光杯盖等难区分样本，同时单独验证光照校正对拒抓和误抓的影响。

[额外场景代码](../../homemate/ablation/challenge.py) · [逐次结果](challenge-trials.csv) · [分组汇总和离线诊断](challenge-summary.json) · [原始输入、轨迹与力数据](challenge.zip?raw=true)

## 场景和成功判据

![同一车载相机拍摄的五组场景](scenes.png)

每类含 16 个白杯和 8 个非目标布局，非目标包括 4 个彩色杯、3 个白色圆罐和 1 个苹果。[布局生成器](../../homemate/ablation/scene.py)使用独立种子 90291，杯径 77–93 mm，偏航 ±24°，横向偏移 −17 至 +19 mm，还改变杯把尺度和遮挡强度。两个模型在每个布局接收的 RGB、深度、点云和点颜色逐字节匹配。不同条件的几何分别采样，表中各行不可解释为单一环境因素的因果效应。

- **遮挡**使用有碰撞体积的前景挡板。RGB 与深度都由相同相机渲染。完成试验后，把挡板设为不可见，在相同机位用几何分割掩码对照。32 个有挡板的白杯中，挡板遮住原可见杯子像素的 15.26%–54.74%，中位数 30.48%。其他物体保持不变。[逐帧测量](visibility.json)
- **光照**切换暖色侧光、逆光、低补光和冷色聚光，改变光源方向、颜色、环境光和阴影。
- **混放**在目标两侧放置一黄一蓝或一黄一白的固定纸盒，改变高度与位置。挡板与纸盒一同加入 MoveIt 2 碰撞场景。面向静态台面，未验证移动干扰物、密集堆叠或真实相机噪声。
- **决策**对每个实例独立预测。白杯概率至少 0.80，至少 60% 的点满足 RGB 最大通道差小于 40 且最暗通道大于 92，并能估计符合范围的圆柱和杯把方向。只有唯一合格实例才能执行抓取。模拟器的物体类别、遮挡率和真实位姿不作为分类输入。
- **抓稳**要求完成接近、下降、抬升和收臂四段规划，抬升至少 100 mm。保持阶段连续 10 个 20 Hz 样本的杯心高于 0.535 m，两指法向力分别至少 1 N，桌面支撑力为零，杯身倾角不超过 10°，夹爪开度误差小于 0.15 mm。[物理判据](../../homemate/rgbd/audit.py)

## 技术选型和训练

![车载 RGB、深度及点群对图像块的注意力](attention.png)

| 环节 | 选择与用途 |
| --- | --- |
| 视觉与几何 | 冻结 CLIP ViT-B/32 量化 ONNX，读取 49 个图像块和全局图像向量。冻结 PointNet++ MSG，读取 256 个可见点对应的 10 个局部点群和全局形状向量。 |
| 空间对齐 | 用相机内参、里程计和实例裁剪窗口，把点群的归一化中心投影到 7 × 7 图像块坐标。注意力分数加入 `−距离² / (2 × 1.5²)`，距离以图像块边长计。全局 token 保持零偏置。 |
| 对照设计 | 两侧都采用 64 维、4 头注意力和残差前馈层。对照组的图像和点群只在各自序列内读取键和值，实验组从另一模态读取。两者都使用相同公式的空间偏置，最终拼接两路全局特征和局部均值，输出白杯、彩色杯、圆罐、苹果四类概率。 |
| 公平性 | 每个融合头 193,572 个可训练参数。对应种子复用初始化和小批次顺序，记录二者 SHA-256。只在训练集拟合特征标准化。按验证集正确数优先、损失次优选权重，三个种子的类别概率等权平均。 |
| 训练 | 每个头从头训练 16 轮，批量 32，AdamW，权重衰减 0.01，学习率从 0.0008 余弦下降到 0.00002。交叉熵标签平滑 0.03，梯度范数上限 1。 |
| 执行 | ROS 2 Jazzy 同步 RGB、深度、相机参数和 PointCloud2。Open3D 反投影、体素化与 DBSCAN 分割，MoveIt 2 规划六轴关节轨迹。MuJoCo 计算接触，STM32H743 的 C 控制核心在主机上以软件在环方式运行。 |

配对训练数据为 22 组几何 × 5 种场景 × 4 类物体 × 3 个视角，共 1,320 对。按几何组划分为 840 对训练、240 对验证、240 对测试。每组的全部颜色、类别、视角和条件进入同一个分区。训练数据包含曝光、深度扰动和点缺失。采集训练标签时用已知位置关联中央物体，部署时逐实例评分。物理评测采用另一组几何。两个编码器和校准参数在整个实验中固定。

![两种模型的训练和验证损失区间](training.png)

| 随机种子 | 自注意力选中轮次 | 交叉注意力选中轮次 | 自注意力测试正确数 | 交叉注意力测试正确数 | 两者测试交叉熵 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 377 | 5 | 13 | 239/240 | 239/240 | 0.03783 / 0.03575 |
| 811 | 9 | 14 | 239/240 | 239/240 | 0.03360 / 0.03703 |
| 1613 | 10 | 10 | 239/240 | 239/240 | 0.02481 / 0.02952 |
| 等权平均 | — | — | 239/240 | 239/240 | 0.02819 / 0.03298 |

两组集成各有一个混放场景的白杯被判成圆罐。此处准确率为已关联实例的四分类结果，抓取成功率还受分割、安全检查和物理执行影响。注意力热图使用三次训练、各头和局部查询的平均值，略去全局键后在当前图内缩放，仅用于观察读取位置。当前对照估计的是空间对齐模型中跨模态读取的增量，未独立估计空间偏置本身相对旧网络的贡献。

### 从存档重新推理

用原始配对数据逐一复算 6 × 240 = 1,440 条留出集预测。另由深度图反投影，在 120 个主布局和 40 个额外布局上各运行两种模型，共 320 次重新推理，核对 604 个实例的成员概率和注意力摘要。主试验的独立规划和轨迹受控两轮共用同一批输入，累计核对 560 条动作记录。[复核代码](../../homemate/ablation/recheck.py) · [复核结果](recheck.json)

| CPU 感知耗时 | 中位数 | P95 |
| --- | ---: | ---: |
| 自注意力 | 76.46 ms | 238.39 ms |
| 交叉注意力 | 75.74 ms | 228.45 ms |

在 Intel Xeon Platinum 8573C 云主机上，ONNX Runtime 使用 2 个线程，PyTorch 使用 1 个线程。完成留出集和额外挑战的复核后，对 120 个主布局交替交换顺序，每帧每组计时一次。计入 Open3D 反投影、分割、每个实例的两个冻结编码器、三个融合头、位姿估计与决策。未计入图形渲染、ROS 传输、加载与运动。计时期间主机还有其他任务，单轮小幅差异不支持推断稳定加速。

## 交付物与验证

- [模型](../../homemate/ablation/model.py) · [数据生成](../../homemate/ablation/dataset.py) · [训练](../../homemate/ablation/train.py) · [感知接口](../../homemate/ablation/perception.py) · [独立规划](../../homemate/ablation/benchmark.py) · [共用轨迹](../../homemate/ablation/locked.py) · [回放](../../homemate/ablation/video.py)
- [配对样本](pairs.npz?raw=true) · [测试集预测](predictions.npz?raw=true) · [逐轮损失、混淆矩阵和哈希](training.json) · [权重文件](../../homemate/ablation/weights/)
- [原始输入、动作序列和关节回放](paired.zip?raw=true) · [独立规划汇总](summary.json) · [共用轨迹、动作序列和关节校验值](locked.zip?raw=true) · [受控汇总](locked-summary.json) · [离线推理复核](recheck.json)
- [两次完整配送](delivery.zip?raw=true) · [配送验收结果](delivery.json) · [自动化测试](tests.txt) · [文件校验](SHA256SUMS)

深度图将 float32 位模式按行差分后无损存储，读取方法见 [archive.decode](../../homemate/ablation/archive.py)。可由 RGB 与深度重建点云并校验完整输入哈希。试验记录中的 `series` 依次为仿真秒数、动作阶段、夹爪间距毫米数、物体中心高度米数、两指法向力、桌面支撑力、倾角度数和控制器周期数。

两种模型还分别在 `recovery` 配送场景中配合规则策略运行。两次都发生一次避障重规划，第一次抓空后重新拍摄，第二次抓稳并送达，均通过 13 段轨迹验证。该测试检查整机接口，未计入统计分母。

## 复现步骤

在仓库根目录运行。检查存档仅需 Python 3.12 和 NumPy。请先校验已发布结果，再在独立工作副本内重跑写入实验，避免覆盖存档。

```bash
sha256sum -c docs/ablation/SHA256SUMS
python -m homemate.ablation.audit
python -m homemate.ablation.locked check
python -m homemate.ablation.challenge_report
python -m homemate.ablation.delivery
```

**运行环境**　Linux x86-64、ROS 2 Jazzy、MoveIt 2.12.4、MuJoCo 3.17.0、Open3D CPU 0.20.0、PyTorch 2.8.0+cpu、ONNX 1.19.1、ONNX Runtime 1.32.0。需要 Micromamba、C99 编译器、EGL，视频另需 FFmpeg 和 Noto Sans CJK。可复用项目原来的 MoveIt 环境。

```bash
micromamba create -y -p "$PWD/runs/moveit" -f environment-moveit.yml
PY="$PWD/runs/moveit/bin/python"
"$PY" -m pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu
"$PY" -m pip install -r requirements-cross.txt pytest
export MUJOCO_GL=egl OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 LP_NUM_THREADS=1
"$PY" -m homemate.embodied.fetch
"$PY" -m homemate.ablation.recheck
"$PY" -m pytest -q tests/test_ablation.py
```

**重训**　保留原配对样本时直接从第二条开始。特征缓存只在本地生成，绑定数据和两个编码器的校验值。默认在仓库内更新权重和报告。只训练到其他目录可用 `--weights runs/new/weights --report runs/new/report`。

```bash
"$PY" -m homemate.ablation.dataset --workers 3
"$PY" -m homemate.cross.features --data docs/ablation/pairs.npz --out runs/ablation/features.npz
"$PY" -m homemate.ablation.train
```

**重测与回放**　确保 `runs/ablation/bench`、`runs/ablation/locked` 和 `runs/ablation/challenge` 未混入其他轮次的输入。规划算法含随机性，独立重跑的运动时间和滑脱次数可能不同。三个物理试验入口均支持 `--shard i --shards N`，使用不同 ROS_DOMAIN_ID 且所有分片完成后再打包。本次独立规划、轨迹受控、外观挑战分别使用 4、4、3 个分片。

```bash
"$PY" -m homemate.ablation.benchmark
"$PY" -m homemate.ablation.archive
"$PY" -m homemate.ablation.audit --write
"$PY" -m homemate.ablation.diagnostics
"$PY" -m homemate.ablation.visibility
"$PY" -m homemate.ablation.locked run
"$PY" -m homemate.ablation.locked pack
"$PY" -m homemate.ablation.challenge
"$PY" -m homemate.ablation.challenge_report --pack
"$PY" -m homemate.ablation.recheck
"$PY" -m homemate.ablation.video
```

**完整配送**　下面两个命令使用相同规则策略，只切换融合头。若需运行本地语言模型，先执行 `"$PY" -m homemate.autonomy.qwen`，再把 `--agent rules` 改为 `--agent qwen`。

```bash
"$PY" -m homemate.ablation --mode cross --agent rules --scenario recovery --out runs/ablation/smoke/cross
"$PY" -m homemate.ablation --mode self --agent rules --scenario recovery --out runs/ablation/smoke/self
"$PY" -m homemate.ablation.delivery --pack
```
