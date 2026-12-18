# 台面后沿取杯与 Llama 技能调度优化

[项目首页](../../README.md) · [66 秒中文演示](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Adaptive.mp4) · [代码](../../homemate/adaptive/) · [逐次结果](trials.csv) · [汇总与曲线数据](summary.json) · [验证记录](tests.txt) · [复现实验](#复现实验)

**厨房后沿的两次配送从停机变为送达。** 加急任务前后都选 Diffusion Policy，轻拿任务前后都选 SmolVLA。机器人通过小幅前移和第二视角复核，把杯心移入稳定的抓取范围。随后调整腕部下探路径，让夹爪在靠近后挡板时仍留有间隙。

[![回放后沿白杯的下探、夹持和抬升，点击下载完整视频](../media/HomeMate-Adaptive-preview.gif)](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Adaptive.mp4)

视频第 5 秒展示模型分数，第 11 秒调换候选顺序，第 17 秒比较复核前后的相机画面，第 23 秒解释后挡板间隙。**第 29.4 秒开始回放完整取杯与配送动作**，第 53.4 秒进入结果表。按阶段改变回放速度，每帧用实际记录的 MuJoCo 状态渲染。若浏览器无法播放，可下载 [MP4 文件](../media/HomeMate-Adaptive.mp4?raw=true)，或查看[底盘靠近](advance.png)、[双指抬升](lift.png)和[结果图](results.png)。

## 同一批任务的结果

以 [a4c44c3 发布的调度器](https://github.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/tree/a4c44c3251b09fd50ea1f45d83f14c285347c959/homemate/dispatch)为对照，在同一云环境重跑两版。复用[原有 12 个布局](../dispatch/README.md#十二个-mujoco-布局)，每个布局做加急和轻拿两次。每版包含 20 个有白杯的任务，另有带侧扣的密封罐和蓝杯各两次。两版的初次搜索地点和复拍前的 RGB-D 序列逐项一致。旧版重跑的输入文件还与[上一轮归档](../dispatch/auto.zip)逐字节核对。

| 指标 | 旧版自动调度 | 新版自动调度 | 变化 |
| --- | ---: | ---: | ---: |
| 任务成功 | 22/24，91.67% | 24/24，100% | +8.33 个百分点 |
| 白杯抓稳并抬起 | 18/20，90% | 20/20，100% | +10 个百分点 |
| 白杯正确送达 | 18/20 | 20/20 | 多送达 2 次 |
| 实际伸爪后首次抓稳 | 18/18 | 20/20 | 均为 100% |
| 正确拒抓 | 4/4 | 4/4 | 均无误抓或误送 |
| 后沿任务完成 | 0/2 | 2/2 | 两次均通过 |
| 共同送达的 18 项平均仿真用时 | 75.608 秒 | 75.608 秒 | 持平 |
| 全部成功配送平均仿真用时 | 75.608 秒 | 80.080 秒 | 成功样本范围改变 |

任务成功要求正确送到客厅桌上、松爪并保持稳定，或在无目标任务中不调用抓取策略并正确退出。白杯抓取成功率的分母包含伸臂前遭拦截的任务。判断抓稳依据双指接触与物理抬升记录。两组均无推车接触。仿真在模型计算期间暂停，不能从物理时钟推断用户等待时间。

**变化集中在同一个布局。** 两次新增送达分别耗时 94.90 和 145.75 仿真秒。轻拿任务带杯返程时再次遇到推车，多做了一次重规划。其余 18 次配送都成功。新旧两版的独立白杯布局只有 10 个，每个布局两次使用相同起始场景。结果适合做回归检查，无法证明一般家庭环境也会有相同增益。

## 推理速度

[逐次计时和动作输出](profile.json) · [完整提示计时](uncached.json) · [单线程脚本](../../homemate/adaptive/profile.py) · [前缀失效脚本](../../homemate/adaptive/uncached.py)

| 同输入复测，每组 20 次 | 旧版 | 新版 | 变化 |
| --- | ---: | ---: | ---: |
| 每次重算的词元数中位数 | 27 | 12 | 减少 15 个 |
| 选技能中位耗时 | 2,011.09 ms | 1,113.54 ms | **降低 44.63%** |
| 选技能 P95 | 2,176.84 ms | 1,164.54 ms | 降低 46.50% |
| 获选策略生成动作中位耗时 | 931.06 ms | 976.34 ms | 增加 45.28 ms |
| 选技能与动作预测合计中位耗时 | 2,900.57 ms | 2,089.05 ms | **降低 27.98%** |
| 合计 P95 | 3,246.49 ms | 2,254.89 ms | 降低 30.54% |
| 合计平均耗时 | 2,627.72 ms | 1,928.15 ms | 降低 26.62% |

- **主要比较**使用旧版的 20 份输入，包含两次安全拦截。两版共用每份 RGB、感知记录和关节输入，分别维护自己的 Llama 上下文。同一进程串行计算，按样本交替先后，每个模型单线程预热一次。选技能时间从提取特征到分数比较，包含提示构造和 Llama 前向。动作耗时包含获选模型的预处理和预测。每次先相加再统计分位数，排除模型加载、搜索选点、公共感知、安全检查、规划和物理运动。
- **复核后的实际输入**有 18 份完全相同，直接共用这 18 条计时。后沿任务有 2 份更新的输入，各重新测一次。合计平均 1,926.23 ms，中位数与 P95 恰好不变。`profile.json` 的 `before`、`matched`、`after` 分别对应旧版、同输入新版及替换两份复拍后的新版。文件中共 42 条正式计时。
- **缓存条件**只复用相同的系统提示词元及其键值缓存。抓取模型选择、动态输入和动作预测每次重新计算。首条无前缀调用各测一次，分别是 6.455 和 3.481 秒。另在 20 份输入上逐次清空上下文、重算完整提示，固定前缀从 76 个词元缩到 34 个，选技能中位耗时从 6,831.95 降至 3,525.33 ms，降低 48.40%。两版各 20 次，分数与预热复测一致至 0.005 以内。该计时包括前缀计算，排除模型加载。
- **并行闭环的原始耗时**也保留在 [CSV](trials.csv)。旧版使用一个进程，新版按布局分三个进程，同期还有仿真与回放任务。导航选点会占用上下文，原 20 项前缀命中从 18 次降到 14 次。选技能中位耗时从 2,795.51 增至 3,014.24 ms，合计从 3,854.28 增至 4,568.67 ms。不同负载下没有观察到同样的加速。前表采用单独受控复测，不能据此承诺并行部署延迟或实时性。旧版历史报告的 3,029.89 ms 属于另一轮测量。
- **动作预测变慢与获选模型有关。**原 20 次中 SmolVLA 从 12 次增至 16 次，另 4 次使用 Diffusion Policy。`bins`、`shadow`、`angle`、`front` 的加急任务从 Diffusion Policy 切换到耗时更长的 SmolVLA，四次前后均成功。若仅看任务耗时和成功率，本次实验没有证明这四次切换有收益。

![三种输入条件下的选择耗时、动作预测和合计分位数](speed.png)

## 候选顺序和模型偏好

[语义评分实现](../../homemate/adaptive/manager.py) · [逐项反转结果](order.json) · [顺序实验代码](../../homemate/adaptive/order.py)

旧版列出 A、B 及对应技能描述。将顺序、字母与描述一同交换，在 20 个输入上重新计算，`market-express` 和 `sunset-express` 从 SmolVLA 改选 Diffusion Policy。两个任务压缩后共享同一条提示。这是 **2/20 次决策反转**。

新版向 Llama 提问取杯是否需要额外小心。它接收亮度、物体数、相机视角、横向偏差和任务偏好的英文短语，例如 `bright single direct center. Urgent`。轻拿映射为 `Fragile`，只表示用户要求。主管看不到布局名、目标真值、候选名称、列表位置、动作输出或事后得分。

1. 从 RGB 每隔四行四列采样。平均亮度小于 105 记为暗光，否则标准差超过 65 记为光照不均。实例数分 1、2、至少 3 个。横向偏差按 18 mm 分档。提示中加入人工偏好，要求轻拿或拥挤时倾向肯定。
2. 在同一次前向中读取单词元 `Yes` 和 `No` 的原始分数。前者固定关联 SmolVLA，后者关联 Diffusion Policy。考虑到 CPU 上两种专家的耗时差，人工给肯定分扣除 `ln(2) ≈ 0.693`。只有原始分差超过此门槛时才选 SmolVLA。校正前后任一平局、非有限值、未知任务或非法候选都会终止选择。
3. 新版交换的是技能注册顺序，输入问题和词义不变。在相同 20 份输入上逐项重新推理，**0/20 次改变选择**。顺序不影响问题是接口设计带来的性质。这里没有测试颠倒词义、改写提问或导航选项顺序，也没有把反转重评分计为新配送。
4. **原始分数在 20/20 次中均更倾向肯定。** 加入上述代价后有 4 次选择 Diffusion Policy。单杯加急的原始分差为 0.162，轻拿为 2.997。10 对布局中根据任务切换技能的数量从 8 对降至 4 对。顺序稳定仍伴随对肯定答案的偏好。提示与代价值经过开发阶段的观测组合试选，未做独立校准或重新训练。分值不能解释为成功概率，也没有证据保证轻拿模式更保护易碎物。

![同一画面下两种要求对应的原始分差和门槛](selector.png)

## 后沿抓取为什么恢复

[底盘前移](../../homemate/adaptive/docking.py) · [许可检查](../../homemate/team/agents.py) · [轨迹插值](../../homemate/imitation/motion.py) · [运动学复算](../../homemate/adaptive/geometry.py)

原场景的白杯直径为 96 mm，向后偏移 49 mm。首次观测的前向距离是 577.82 mm。旧版 Diffusion Policy 的最大预测末端误差为 16.70 mm，超过 12 mm 容差。SmolVLA 的误差为 11.82 mm，但前臂与指垫的预测间隙为 −4.15 mm。两条轨迹都在伸臂前安全停止。

1. **重新定位**。正面视角确认白杯后，利用 RGB-D 杯心和里程计计算底盘前向投影。超过 550 mm 时移除直接抓取选项。只在朝向台面、空载、观测时间和底盘位姿一致、距离不超过 590 mm 时允许短距离靠近。申请一次换视角许可，清除旧目标，保留杯心供一致性比较。
2. **靠近与制动**。目标距离 530 mm，速度 35 mm/s，每 50 ms 核对里程计、航向与前向激光。位移上限 50 mm，预留 6 mm 制动和一周期的测距余量。航向相对台面法线偏差大于 0.04 rad、反馈过期或超时就停车。最终测距须至少 332 mm。两次实测移动 47.27 mm，最小测距 343.04 mm。
3. **停稳后复拍**。第二视角测得前向距离 530.06 mm。重新识别目标，检查两次杯心相差不超过 18 mm，并执行原有形状、置信度、开度与许可检查。复核仍超距就拒抓。技能选择和动作预测都用新画面。
4. **改变下探与抬升的中间路径**。保留四个模型关键姿态。只对为可达性重新靠近后的下探和抬升，在半径与高度组成的平面内连接两个腕心。用五次时间曲线插值，余弦定理解肩肘，腕关节补偿总俯仰角。其他轴继续插值，夹爪尖端在三维空间不保证严格走直线。每 25 ms 采样，调整用时至关节速度不超过 1.4 rad/s、加速度不超过 1.85 rad/s²。保留分支、关节限位、12 mm 与 6° 末端约束、前臂到指垫至少 1 mm 以及 MoveIt 2 碰撞检查。

![复核前后相机画面与实测前向距离](dock.png)

### 单独验证路径的作用

在同一个加急布局固定技能，分别试验只前移与前移后再调整插值。每种技能的三帧 RGB-D 文件和模型输出逐项配对。仅前移时两种技能都完成接近动作，随后在下探前被规划场景拒绝。改变插值后两次均送达。四次诊断独立保存，不进入上面的分母。

| 固定技能 | 仅前移，原关节插值 | 前移后改腕部路径 | 新版自动组抬升 | 新版自动组落点误差 |
| --- | ---: | ---: | ---: | ---: |
| Diffusion Policy | [−3.16 mm，停止](pilot/diffusion.zip) | [+3.93 mm，送达](straight/diffusion.zip) | 139.10 mm | 0.96 mm |
| SmolVLA | [−3.33 mm，停止](pilot/smolvla.zip) | [+3.84 mm，送达](straight/smolvla.zip) | 138.68 mm | 1.30 mm |

中间两列是固定底盘姿态下，按 URDF 手部碰撞盒离散计算的**夹爪包络到后挡板前平面最小有符号距离**。负值表示规划几何重叠，危险下探没有执行。最后两列取自自动组两种任务。自动组的另一项指标是前臂与指垫的最小间隙，分别是 11.67 和 11.84 mm。离散检查无法排除采样间的碰撞，更不能替代实机校准。

![两种插值下夹爪与后挡板之间的距离曲线](paths.png)

### 额外的后沿布局

[四种布局参数](../../homemate/adaptive/scenes.py)均通过正常感知触发前移。下表每行的加急和轻拿分别选用 Diffusion Policy 和 SmolVLA。两种请求都成功送达，8/8 单列，旧版未运行这四种布局。只有相近杯型和固定朝向的两个台面，不能外推到任意物体或角度。

| 布局 | 环境 | 杯径 | 横移 / 后移 | 朝向 | 底盘移动 | 两次落点误差 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `left` | 厨房、推车 | 89 mm | −18 / 43 mm | 11° | 40.27 mm | 0.30 / 0.59 mm |
| `small` | 厨房、推车 | 82 mm | +8 / 46 mm | −6° | 43.77 mm | 0.37 / 0.45 mm |
| `sidewall` | 边桌 | 92 mm | −7 / 46 mm | 17° | 45.80 mm | 0.32 / 0.33 mm |
| `shade` | 边桌、复杂光照 | 86 mm | +14 / 40 mm | −13° | 38.79 mm | 0.89 / 0.45 mm |

## 技术选型

| 部分 | 技术和边界 |
| --- | --- |
| [任务与调度](../../homemate/adaptive/__main__.py) | LangGraph 六个角色、SQLite 记忆和 ROS 2 单次许可。沿用本地 Llama 3.2-3B-Instruct Q4_K_M 和 llama-cpp-python 0.3.38，缩短提示避免两次正反推理。选点缓存只匹配完全相同的请求、历史和动作，选技能不缓存结果。 |
| [感知](../../homemate/team/perception.py) | 448 × 448 RGB-D、Open3D、CLIP、PointNet++ MSG、双向交叉注意力，先验证杯子和几何信息。Llama 读取其文本摘要。 |
| [抓取专家](../../homemate/imitation/learning.py) | Diffusion Policy 使用 10 步 DDIM，SmolVLA 使用 5 步流积分与项目动作头。每次仅运行获选模型，返回 4 × 7 的关节姿态和双指开度。复用[原有训练与验证](../imitation/README.md#示教数据与训练)的[检查点](../imitation/weights/)，本轮没有训练新权重。 |
| [执行及复核](../../homemate/adaptive/recheck.py) | MuJoCo、ROS 2 Jazzy、Nav2 NavFn、MoveIt 2 与 STM32H743 C 固件软件在环。抓取失败或检查不通过时保留实际结果，不补写专家动作。未连接真实机器人。 |

## 复现实验

### 离线复算

在完整仓库根目录使用 Python 3.12 和 NumPy。离线脚本逐项复核结果、观测、许可、轨迹、停靠和计时统计。重新运行模型和测量延迟需要下一节的环境。

```bash
sha256sum -c docs/adaptive/SHA256SUMS
python -m homemate.adaptive.report
```

[旧版 24 项](before/auto.zip)和[新版 32 项](after/auto.zip)包含逐回合 `result.json`、`trace.jsonl`、`plans.json`、`world.json` 与 `inputs/` 下无损 RGB-D 和里程计。CSV 的 `before` 和 `after` 每组 24 行，`extra` 有 8 行。`selection_ms` 表示选搜索地点，`route_ms` 表示选抓取技能，`generate_ms` 表示生成动作。CSV 是并行闭环日志，单线程数据见 `profile.json` 和 `uncached.json`。`score_difference` 为决策时 SmolVLA 分减 Diffusion Policy 分，只有新版扣除了固定代价。

### 运行后沿示例

先按[安装环境和基础权重](../imitation/README.md#安装环境和基础权重)完成准备并保留环境变量。Linux x86-64，EGL，CPU 推理。基础模型需另行下载。每次使用新目录，防止覆盖 SQLite 记忆。

```bash
PY="$PWD/runs/moveit/bin/python"
"$PY" -m homemate.adaptive --mode auto --layout back --request all --out runs/demo-rear
```

### 重跑对照与诊断

以下命令会重写相应的本地实验产物，宜在独立工作副本运行。可以按下列顺序单进程重跑新版。发布时旧版单进程，新版用 `--shards 3 --shard N` 按布局分片，N 取 0、1、2，分别使用不同的 `ROS_DOMAIN_ID`。分片与单进程的前缀命中数和日志耗时会有差异。原始归档校验要求本轮旧版重跑与上版输入一致，仿真或渲染环境变化可能导致核对失败。

```bash
"$PY" -m homemate.dispatch --mode auto --layout all --request all --out runs/adaptive/base
"$PY" -m homemate.adaptive --mode auto --layout all --request all
"$PY" -m homemate.adaptive.archive both

for skill in diffusion smolvla
do
    "$PY" -m homemate.adaptive.pilot --mode "$skill" --layout back --request express
    "$PY" -m homemate.adaptive --mode "$skill" --layout back --request express --out runs/adaptive/straight
done
"$PY" -m homemate.adaptive.archive diagnostic
```

### 重测模型与制作演示

`order` 和 `profile` 分别按反向、正常注册顺序调用 Llama。`uncached` 强制每次重算前缀。建议在其他仿真结束后依次运行。`recheck` 原生重跑感知、NavFn 与 MuJoCo 间隙。视频依赖 Pillow、Noto Sans CJK 字体与支持 libx264 的 FFmpeg。

```bash
"$PY" -m homemate.adaptive.order
"$PY" -m homemate.adaptive.profile
"$PY" -m homemate.adaptive.uncached
"$PY" -m homemate.adaptive.report --write
"$PY" -m homemate.adaptive.report
"$PY" -m homemate.adaptive.recheck
"$PY" -m pytest -q tests/test_adaptive.py
"$PY" -m homemate.adaptive.replay
"$PY" -m homemate.adaptive.video
```

[测试代码](../../tests/test_adaptive.py) · [发布文件校验表](SHA256SUMS) · **Built with Llama** · [模型来源和许可](../imitation/README.md#来源与许可)
