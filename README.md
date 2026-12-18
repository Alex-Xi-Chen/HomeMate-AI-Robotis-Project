# HomeMate · 家庭服务机器人

**简历项目经历**　[具身智能算法](docs/resume-embodied-ai.md) · [机械设计与机电控制](docs/resume-mechatronics.md) · [软硬件综合版](docs/resume.md)

## Llama 双问调度与并发推理优化

**同一批 36 项任务，两版均完成 30 次配送和 6 次正确拒抓。** 三个进程同时收到六个请求时，从提交传感器数据到收到动作或拒抓结果，新版中位耗时从 6.132 秒降到 3.428 秒，降低 **44.1%**。替换英文问法后，改选技能的次数从 13 次减少到 4 次。

[下载 66 秒中文演示 MP4](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Calibrated.mp4) · [完整技术报告与复现步骤](docs/calibrated/README.md) · [代码](homemate/calibrated/) · [72 次闭环结果](docs/calibrated/trials.csv) · [216 次并发计时](docs/calibrated/timing.csv) · [验证记录](docs/calibrated/tests.txt)

[![点击下载视频，查看暮色混放与后沿窄道的两次厨房配送](docs/media/HomeMate-Calibrated-preview.gif)](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Calibrated.mp4)

| 同一套 18 个新布局 | 上一版单问调度 | 新版双问校准 |
| --- | ---: | ---: |
| 任务成功率，含正确拒抓 | 36/36，100% | 36/36，100% |
| 白杯抓取成功率 | 30/30，100% | 30/30，100% |
| 更换措辞后改变选择 | 13/30 | **4/30** |
| 端到端推理中位耗时 | 6.132 秒 | **3.428 秒** |
| 端到端推理 P95 | 11.296 秒 | **6.221 秒** |
| 吞吐量 | 0.592 请求/秒 | **1.053 请求/秒** |

Llama 3.2-3B 分别判断“是否需要小心”和“能否快速抓取”。两问分差抵消共同的肯定偏好，使用历史双策略的实测动作生成时间和夹指峰值力[拟合门槛](docs/calibrated/README.md#数据怎样取代手调耗时权重)。新增不对称窄道、后沿遮挡、复杂光照、混放和相似容器。MuJoCo、ROS 2、MoveIt 2 和 STM32H743 软件在环均参与闭环实验，尚未接入实机。

**主要提速来自预计算有限输入的模型分数。** 72 种摘要的双问分数一次构建约 263 秒。接单后仍根据相机观测调度并实时生成动作。只预计算旧版分数、保留原选择规则，中位耗时已降至 3.734 秒。[并发测速](docs/calibrated/README.md#端到端推理速度)每组 72 次，含排队、传输和感知，排除预热、采集和机器人运动。逐次在线双问仍需约 10–12 秒。改写问法仍影响部分轻拿任务，分组留出的综合损失高于旧版，尚未证实可以更好地保护易碎物品。[措辞消融](docs/calibrated/README.md#换种说法的消融) · [窄道取杯截图](docs/calibrated/lift.png) · [六请求时间线](docs/calibrated/queue.png)

**Built with Llama** · [模型来源与许可](docs/imitation/README.md#来源与许可)

## 上一版实验 · 台面后沿取杯与 Llama 调度优化

**原来在台面后沿停机的两次任务，现在都能把白杯送到客厅桌上。** 机器人先根据激光测距前移 47.27 mm，停稳后用第二视角重新测量杯心。下探和抬升时改走腕部直线路径，保留模型预测的关键姿态和原有安全检查。

[下载 66 秒中文演示 MP4](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Adaptive.mp4) · [完整中文对比和复现步骤](docs/adaptive/README.md) · [调度与控制代码](homemate/adaptive/) · [56 次仿真记录](docs/adaptive/trials.csv) · [轨迹间隙图](docs/adaptive/paths.png) · [验证记录](docs/adaptive/tests.txt)

[![点击下载完整视频，查看底盘靠近、白杯抓取、运送与放置](docs/media/HomeMate-Adaptive-preview.gif)](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Adaptive.mp4)

| 同一批任务与输入 | 优化前 | 优化后 |
| --- | ---: | ---: |
| 任务成功率，含 4 次正确拒抓 | 22/24，91.67% | **24/24，100%** |
| 白杯抓取成功率，含伸臂前拦截 | 18/20，90% | **20/20，100%** |
| 交换候选顺序后改变选择 | 2/20 | **0/20** |
| Llama 选技能中位耗时，复用固定前缀 | 2,011.09 ms | **1,113.54 ms** |
| 每次重算完整提示的选技能中位耗时 | 6,831.95 ms | **3,525.33 ms** |
| 选择与动作预测合计中位耗时，复用固定前缀 | 2,900.57 ms | **2,089.05 ms** |

**同输入单线程复测，选技能耗时降低 44.6%，连同动作预测降低 28.0%。** Llama 3.2-3B 改为判断取杯是否需要额外小心。技能列表不进入提示，系统按固定含义和人工设定的耗时权重选择 SmolVLA 或 Diffusion Policy。两次后沿任务前后选用的技能相同，成功率的改善来自重新定位和路径调整。[顺序与模型偏好](docs/adaptive/README.md#候选顺序和模型偏好) · [单线程与并行耗时](docs/adaptive/README.md#推理速度)

两版都在 MuJoCo、ROS 2、MoveIt 2 和 STM32H743 软件在环环境中重跑。共同送达的 18 项平均仿真用时均为 75.61 秒。独立测速不含感知、导航、安全检查和运动，使用不同进程数的并行仿真未观察到同样的加速。另测四种后沿布局的 8 次配送全部成功，单列统计。样本有限，尚未实机验证。

**Built with Llama** · [模型来源与许可](docs/imitation/README.md#来源与许可)

## 历史对照实验 · Llama 自动选择与两种固定策略

**同一只白杯，加急配送时选 Diffusion Policy，轻拿轻放时选 SmolVLA。** 这是边桌单杯场景的实测选择。厨房有推车、遮挡和多个物体时，机器人先停车绕行，再换视角复核。即使要求加急，这次主管也选择了 SmolVLA。两种技能都只负责抓取，机械臂指令由独立安全检查把关。

[下载 70 秒中文演示 MP4](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Dispatch.mp4) · [调度代码](homemate/dispatch/) · [技术选型与分析](docs/dispatch/README.md) · [任务切换截图](docs/dispatch/selector.png) · [全部 72 条结果](docs/dispatch/trials.csv) · [验证记录](docs/dispatch/tests.txt) · [复现实验](docs/dispatch/README.md#复现实验)

[![边桌白杯抓取，点击下载含厨房绕行、运送和放置的完整视频](docs/media/HomeMate-Dispatch-preview.gif)](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Dispatch.mp4)

| 抓取策略 | 任务成功率 | 白杯抓取成功率 | 无目标正确拒抓 | 选择技能与预测动作的中位耗时 |
| --- | ---: | ---: | ---: | ---: |
| Llama 自动调度 | 22/24，91.67% | 18/20，90% | 4/4 | 3,029.89 ms |
| 固定 SmolVLA | 22/24，91.67% | 18/20，90% | 4/4 | 894.69 ms |
| 固定 Diffusion Policy | 22/24，91.67% | 18/20，90% | 4/4 | 8.59 ms |

**自动组能切换技能，这批测试中没有提高成功率。** 12 个布局各执行两种要求，三组都送达 18 次。每组另有 2 次在厨房台面后沿被[末端位置或前臂与夹指间隙检查](docs/dispatch/README.md#后沿取杯为什么失败)拦截，计入抓取失败。实际伸爪后的抓稳率均为 18/18。环境为 MuJoCo、ROS 2、MoveIt 2 和 STM32H743 软件在环，尚无实机测试。

自动组调用 Diffusion Policy 8 次、SmolVLA 12 次。相同画面下有 8/10 个白杯布局会随任务要求改变选择。[交换选项顺序](docs/dispatch/README.md#哪些情况会改变选择)后，有 2/20 次选择反转。两次都出现在复杂场景的加急任务中。测速采用同一批 20 个输入、CPU 单线程、模型预热，排除感知、运动检查和执行。仅 Llama 选技能的中位耗时就有 2.184 秒。[测速明细](docs/dispatch/README.md#推理速度) · [夹持力与倾角](docs/dispatch/README.md#轻拿轻放有改变实际动作吗)

**Built with Llama** · [模型来源与许可](docs/imitation/README.md#来源与许可)

## 让六轴机械臂从示教中学会取杯

**HomeMate 现在可以用 Llama 3.2-3B-Instruct 选择搜索地点，用 SmolVLA 或 Diffusion Policy 生成抓取动作。** 原来的 Qwen 和 MoveIt 2 都能独立切换。机器人靠双指摩擦力抬起白杯，在客厅桌上放稳后松爪。实验运行在 MuJoCo、ROS 2 和 STM32H743 软件在环环境中，尚未接入实机。

[下载 60 秒中文演示 MP4](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Imitation.mp4) · [抬升截图](docs/imitation/lift.png) · [技术选型与对照报告](docs/imitation/README.md) · [源码](homemate/imitation/) · [示教数据](docs/imitation/expert.zip) · [训练权重](docs/imitation/weights/) · [逐次结果](docs/imitation/trials.csv) · [复现实验](docs/imitation/README.md#复现实验)

[![同一厨房场景中三种方法抓取白杯的同步回放](docs/media/HomeMate-Imitation-preview.gif)](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Imitation.mp4)

**六组都完成了 12/12 个任务，抓取成功率均为 10/10。** 每组包括 10 次白杯送达和 2 次无目标拒抓。下面的配送均时只计算 10 次正确送达，使用仿真时钟。模型推理时仿真暂停。

| 抓取方法 | Qwen 主管配送均时 | Llama 主管配送均时 | 单次抓取计算中位耗时 |
| --- | ---: | ---: | ---: |
| MoveIt 2 | 93.37 秒 | 78.50 秒 | 29.30 ms，逆解和规划 |
| SmolVLA | 92.36 秒 | 77.52 秒 | 816.57 ms，预测四个姿态 |
| Diffusion Policy | 92.38 秒 | 77.51 秒 | 4.85 ms，预测四个姿态 |

**为什么 Llama 配送更快，选点却更慢？** 单次 CPU 选点的中位耗时为 Llama 5.43 秒、Qwen 0.51 秒。Llama 先去边桌，Qwen 先去厨房。白杯有 6 次在边桌、4 次在厨房，先搜边桌节省了行程。两种模型都只在同一个英文开局做二选一。抓取耗时不含执行和学习策略的额外轨迹检查。详见[搜索顺序](docs/imitation/README.md#搜索顺序的代价)及[同输入测速](docs/imitation/README.md#推理速度)。

**训练数据**来自 80 个布局的 MoveIt 2 示教，61 条用于训练，15 条用于验证，4 次感知拒绝保留审计。SmolVLA 冻结预训练骨干与动作专家，训练新输出头。轻量 Diffusion Policy 从头训练。各训练 1,800 步，验证集关节角平均绝对误差分别为 0.539 和 0.535 毫弧度。两者共用 RGB-D 几何测量、碰撞检查和放置流程。[训练曲线](docs/imitation/validation.png) · [图像错配检查](docs/imitation/sensitivity.json) · [验证记录](docs/imitation/tests.txt)

**Built with Llama** · [上游模型与使用许可](docs/imitation/README.md#来源与许可)

## 六个智能体如何协作送一只白杯

**“请找到白色咖啡杯，送到客厅桌上。”** 一台机器人由导航、感知、操作、反思、主管和安全六个软件智能体协作控制。它会在遇到推车时绕行，抓空后重新定位，遇到像杯子的密封罐时换个角度再判断。下面的结果来自 **MuJoCo、ROS 2、MoveIt 2 和 STM32H743 软件在环**，还没有实机测试。

[下载 67 秒中文演示 MP4](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-MultiAgent.mp4) · [抓取截图](docs/team/lift.png) · [六个角色](docs/team/agents.png) · [完整源码](homemate/team/) · [技术选型与对照分析](docs/team/README.md) · [40 次记录](docs/team/trials.csv) · [复现实验](docs/team/README.md#复现步骤)

[![查看绕行、抓空重试和放置白杯的完整视频](docs/media/HomeMate-MultiAgent-preview.gif)](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-MultiAgent.mp4)

| 对照组 | 任务达标 | 白杯正确送达 | 无目标误抓 | Qwen 调用次数 | 共同送达任务的平均仿真用时 |
| --- | ---: | ---: | ---: | ---: | ---: |
| A 单智能体 ReAct | 8/10 | 5/6 | 1/2 | 20 | 83.44 秒 |
| B 多智能体分工 | 8/10 | 5/6 | 1/2 | 10 | 83.25 秒 |
| C 分工和共享记忆 | 8/10 | 5/6 | 1/2 | 3 | 87.51 秒 |
| D 加入反思和换视角复核 | **10/10** | **6/6** | **0/2** | **2** | 87.76 秒 |

十个场景包括六次白杯配送、两次无目标拒抓、一次连续抓空后撤回和一次驱动联锁停机。**改变结果的两次复核**分别避免了[把密封罐当成杯子](docs/team/latch.png)，以及找回[暖光下漏掉的白杯](docs/team/warm.png)。只有两个无目标场景，不能据此推断实际家庭中的误抓率。

LangGraph 负责调度。主管只在多个合法工具之间调用本地 Qwen，安全智能体统一授权。SQLite 记忆可以优先搜索上次取杯的台面，杯子换位置后也会[增加行程](docs/team/memory.png)。四组共同送达的五个任务里，D 组平均比 A 组多用 4.32 秒。[独立复测与运行成本](docs/team/README.md#时间和资源) · [测试记录](docs/team/tests.txt)

## 交叉注意力能提高抓取成功率吗？

**这次消融实验没有检出独立提升。** 在同一批 80 个白杯布局上，控制运动规划的随机性后，两组模型均抓稳 **71 只白杯，成功率 88.75%**。抓稳率差值为 0.00 个百分点，保守 95% 区间为 −5.33 到 +5.33 个百分点。测试采用 MuJoCo、ROS 2、MoveIt 2 和 STM32H743 软件在环，尚无实机数据。

[下载 66.8 秒中文演示](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Ablation.mp4) · [场景截图](docs/ablation/scenes.png) · [完整源码](homemate/ablation/) · [技术选型与训练](docs/ablation/README.md#技术选型和训练) · [对比分析](docs/ablation/README.md) · [复现实验](docs/ablation/README.md#复现步骤)

[![自注意力与交叉注意力分别执行有遮挡的白杯抓取，点击下载完整视频](docs/media/HomeMate-Ablation-preview.gif)](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Ablation.mp4)

新模型把 PointNet++ 的局部点群投影到 CLIP 的 7 × 7 图像网格，按空间距离调整注意力权重。对照组在图像和点云内分别做自注意力，实验组让两种特征双向读取。**两组均使用图像和点云**，每个融合头有 193,572 个参数。用 1,320 对图像和点云分组训练、验证和测试，每组从三个随机种子重新训练，留出集均正确 239/240。

| 配对实验 | 无交叉注意力 | 有交叉注意力 | 观察到的差异 |
| --- | ---: | ---: | --- |
| 各自规划运动，白杯抓稳 | 70/80，87.50% | 71/80，88.75% | +1.25 个百分点，p = 1.00 |
| 相同指令共用轨迹，白杯抓稳 | 71/80，88.75% | 71/80，88.75% | 0.00 个百分点 |
| 主试验无目标误抓 | 0/40 | 0/40 | 两组均未误抓 |
| 额外挑战，短把白杯抓稳 | 19/20 | 19/20 | 两组各拒抓 1 次 |
| 额外挑战，带侧扣密封罐误抓 | 1/20 | 1/20 | 同一只罐子被误抓 |

主试验覆盖常规台面、前景遮挡、复杂光照、多物体混放和三重干扰。第一轮唯一的差异来自[收臂时失去夹持](docs/ablation/mug-clean-11.png)，两组当时给出了相同的抓取位姿和开度。受控复测的 9 次失败包括 5 次[颜色检查未通过](docs/ablation/lighting.png)、3 次位姿不合格和 1 次碰撞检查停止。另做的 40 个[相似物体布局](docs/ablation/challenge.png)独立统计。

[分场景对照图](docs/ablation/comparison.png) · [训练曲线](docs/ablation/training.png) · [六份权重](homemate/ablation/weights/) · [独立规划 CSV](docs/ablation/trials.csv) · [受控复测 CSV](docs/ablation/locked-trials.csv) · [额外挑战 CSV](docs/ablation/challenge-trials.csv) · [验证结果](docs/ablation/tests.txt)

## 完整配送演示

**“请找到白色咖啡杯，送到客厅桌上。”** HomeMate 在边桌只看到了苹果。它绕过挡路的推车，在厨房台面上分出苹果和白杯，测量杯径与杯把方向。第一次抓空后，机器人松爪撤回，重新拍摄并调整夹爪，第二次夹起白杯，送到客厅。

[下载 74.5 秒演示](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-CrossAttention.mp4) · [逐步截图](docs/cross/README.md#配送演示) · [技术选型](docs/cross/README.md#技术选型与数据流) · [源码](homemate/cross/) · [训练结果](docs/cross/README.md#训练结果) · [升级前后对照](docs/cross/README.md#抓取与推理速度对照) · [快速运行](#快速运行)

[![双向交叉注意力、避障、抓空后的自适应抓取与放置，点击下载完整视频](docs/media/HomeMate-CrossAttention-preview.gif)](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-CrossAttention.mp4)

*上方为加速预览。完整版是 1280 × 720 的 H.264 无声视频。画面根据当次 MuJoCo 仿真记录重建，片尾展示 55 组配对试验结果。若无法在线播放，可直接下载 MP4 或查看[分步截图](docs/cross/frames/)。*

## CLIP + PointNet++ + Cross-Attention Transformer

首版融合模型让 **49 个 CLIP 图像块和 10 个 PointNet++ 局部点群双向交换信息**。模型结合局部与全局特征，区分白杯、彩色杯、圆罐和苹果。只有一个候选通过类别、颜色和位姿检查时，机器人才能按测得的杯径和杯把方向调整夹爪与手腕。

![车载相机、点云对图像块的注意力和图像对点群的注意力](docs/cross/frames/06-inspect.png)

**首版与分数融合的历史复测**　两个版本使用完全相同的 55 组输入，分别独立执行物理仿真。31 组放有目标白杯，其余 24 组包含非目标或空桌。感知耗时含点云反投影，每版计时 330 次。

| 方案 | 白杯抓稳 | 非目标误发指令 | 实际误抓 | 感知中位数 | P95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 原版分数融合 | 28/31，90.32% | 0/24 | 0/24 | 77.53 ms | 142.03 ms |
| 新版双向交叉注意力 | **30/31，96.77%** | **0/24** | **0/24** | 79.34 ms | 145.96 ms |

新版多抓稳了两只紧邻苹果的白杯，感知中位耗时增加 1.81 ms。原来 23 组场景的结果保持不变，两次改进都来自 32 组新增布置。两个版本仍会拒抓杯把与杯身分离的 92 mm 白杯。[查看三个关键案例](docs/cross/cases.png) · [逐次 CSV](docs/cross/trials.csv) · [完整对照分析](docs/cross/README.md#抓取与推理速度对照)

**训练与验证**　冻结两个编码器，用 960 对模拟图像和点云训练 193,572 个参数。留出集正确 160/160，遮蔽图像或点云特征后分别为 120/160 和 158/160。绕过交叉注意力块后，55 组抓取决定未变。当前证据支持新版完整流程在这批场景中的表现，尚不能把提升单独归因于注意力模块。[训练曲线](docs/cross/training.png) · [配对数据](docs/cross/pairs.npz?raw=true) · [融合权重](homemate/cross/attention.npz?raw=true) · [复算记录](docs/cross/recheck.json)

**配送演示**　[六个场景](docs/cross/suite.json)中三次成功送达，三次按预期停止。视频中夹爪重试目标为 91.8 mm，白杯落点水平偏差 0.60 mm。当前任务限于已标定台面上的近直立杯。STM32H743 控制核心采用软件在环，尚未与实物机械臂和 PCB 联调。[配送记录包](docs/cross/delivery.zip?raw=true)

## RGB-D 分数融合与自适应抓取基线

[下载原版 69 秒演示](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-RGBD.mp4) · [原版技术选型](docs/rgbd/README.md#七项升级与技术选型) · [四种方案对比](docs/rgbd/README.md#四种方案的对照实验)

以下数据来自早期的四方案实验。图像分类计时与本轮的测试场景和运行顺序不同，升级前后的耗时以本轮配对复测为准。

HomeMate 移植了 [PointNet++ 优化项目](https://github.com/Alex-Xi-Chen/3D-Point-Cloud-Classification-with-Deep-Learning-PointNet-Optimization) 的 MSG 和 SSG 架构。Open3D 将深度图转成米制点云，经 ROS 2 传输。PointNet++ 判断物体形状，CLIP 匹配图像和描述，程序另行检查白色占比和杯把方向。MoveIt 2 规划六轴抓取轨迹，STM32H743 控制核心根据测量结果调整双指开口。

![厨房台面的彩色图像、深度图和物体点云，机器人估计杯径 91.9 mm](docs/rgbd/frames/06-inspect.png)

- **训练**使用机器人视角下的 684 份模拟点云。两种模型在 144 份留出点云上均分对 142 份，分类准确率为 **98.61%**。[训练曲线](docs/rgbd/training.png) · [数据集](docs/rgbd/training/visible.npz?raw=true) · [模型权重](homemate/rgbd/weights/)
- **抓取**在相同的 23 组布置上分别运行四种方案。融合方案抓稳了 **14/15** 个白杯，对 **8/8** 个非目标场景均拒抓。一只 92 mm 杯子的[杯把与杯身被分成两个实例](docs/rgbd/failure.png)，机器人因此放弃抓取。[逐次结果](docs/rgbd/trials.csv) · [原始记录](docs/rgbd/paired.zip?raw=true)
- **配送**的六个场景均符合验收条件，三次完成配送，三次按预期终止。视频中的白杯直径为 92 mm，第二次夹爪目标为 91.8 mm，杯底抬升 13.87 cm，落点水平偏差 0.66 mm。[决策与测量](docs/rgbd/recovery.json) · [六场景记录](docs/rgbd/delivery.zip?raw=true)

![四种方案在白杯抓稳、误发指令、总体正确与感知延迟上的对照](docs/rgbd/comparison.png)

**如何选择**　只处理已知白杯时，深度几何在本组试验中抓稳了全部 15 个目标，感知中位耗时 12.8 ms，但会夹起彩色杯和圆罐。需要从混放物品中选出白杯时，融合方案总体正确 22/23，耗时 100.3 ms。四个彩色杯由显式白色检查排除。保留白色和杯把检查时，移除 CLIP 后这组决定没有改变。[查看复算与失败分析](docs/rgbd/README.md#四种方案的对照实验)

**验证边界**　目前面向已标定台面上的近直立圆柱杯，使用单视角模拟深度和已知地图。六轴机械臂与夹爪接触在 MuJoCo 中运行，H743 为软件在环，三块 PCB 尚未上电。虚拟串口回放曾中断一次，单独复测完成。[控制链路与限制](docs/rgbd/README.md#控制链路与限制)

## 单目自主配送基线

[播放或下载 66 秒演示](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-autonomy.mp4) · [逐帧看过程](docs/autonomy/README.md#演示中的关键时刻) · [源码](homemate/autonomy/) · [技术选型与复现](docs/autonomy/README.md) · [下载原版六组记录](docs/autonomy/episodes.zip?raw=true)

本地 **Qwen2.5 + 受约束的 ReAct** 根据工具返回的观察选择下一步，**CLIP** 比对相机画面和三条文字描述，几何定位估计杯身位置。ROS 2 Jazzy 传递速度、测距、图像、夹爪和关节消息，MoveIt 2 规划六轴轨迹。MuJoCo 与 **STM32H743 的 C 控制器** 同步运行，左右轮和双指受闭环控制。

| 演示中的事件 | 机器人如何处理 | 本轮仿真结果 |
| --- | --- | --- |
| 两个候选台面 | 检查边桌，排除苹果，前往厨房 | 白杯相对得分从 0.011% 变为 99.81% |
| 推车进入原路线 | 激光发现阻挡，等待 1 秒后重新规划 | 首次测距 0.529 m，绕行 1 次，推车接触记录为 0 |
| 首次抓空 | 测试注入 72 mm 横向偏差，确认杯子仍在台面后撤回、重拍、重算轨迹 | 第二次抓取成功，杯底抬升 13.89 cm |
| 运输与放置 | 498 个运输采样点检查双侧夹持，松爪后继续检查支撑与稳定性 | 单侧最小法向力 9.95 N，最大倾角 0.43°，落点偏差 1.22 mm |

[六个场景](docs/autonomy/suite.json)均通过各自验收。三组完成配送，另三组验证目标缺失、连续两次抓空、驱动许可被撤销时的停止行为。[13 步决策与执行记录](docs/autonomy/results/recovery.json)中有 4 步由模型在多个合法动作间选择。模型不能直接发布电机指令。

**验证范围**为已知公寓地图、两个标定台面和固定尺寸的白杯。H743 使用软件在环，主机编译并运行固件控制核心，另用 Linux 虚拟串口验证现有 ROS 2 桥。[整段指令回放](docs/autonomy/results/serial-replay.json)中虚拟车速出现约 13.8% 超调，仍需台架整定。三块 PCB 尚未上电，六轴机械臂仍在仿真中运行。以上数值不能作为实机精度或安全认证依据。

## 机械设计与其他实验

[固定路线配送回放](docs/media/HomeMate-arm.mp4?raw=true) · [实验数据](docs/results/README.md) · [下载机械设计包](docs/cad/revb/HomeMate-RevB.zip?raw=true) · [三板控制系统](#三板控制系统) · [有限元分析](#有限元分析) · [肩座优化](#肩座优化) · [六轴控制仿真](#六轴控制仿真)

![HomeMate Rev B 的两种姿态，左侧为空爪收纳，右侧为伸臂持杯](docs/images/revb-studio.jpg)

*同一台机器人的两种姿态。效果图由 Rev B CAD 装配体在 Blender 中渲染。配送接触仿真使用简化几何与独立质量参数，六轴控制实验按 CAD 装配提取惯量。*

HomeMate 源于多伦多大学 MIE1077 课程项目（2026）。项目包含二维家庭交互、三维具身智能仿真、移动机械臂设计和 MATLAB 闭环控制实验。**取杯、搬运和放置已经在 MuJoCo 中完成接触验证，硬件仍处于样机设计阶段。** 运行三维实验无需大模型 API 密钥。

## 固定路线配送基线

[![机械臂下降、双指夹紧、抬升和放置的仿真动图，点击查看完整 MP4](docs/media/HomeMate-arm-preview.gif)](docs/media/HomeMate-arm.mp4?raw=true)

杯子是质量为 160 g 的自由刚体。夹紧后，双指靠接触和摩擦承重。松开后，程序检查杯子是否由客厅桌面独立支撑。整个过程没有把杯子焊到夹爪上，也没有逐帧重写杯子的位置。

| 车载相机确认杯子 | 离开厨房台面 | 松爪并撤回机械臂 |
| --- | --- | --- |
| ![CLIP 核对相机帧](docs/manipulation/inspect_cup.png) | ![夹指受力且桌面支撑力为零](docs/manipulation/lift.jpg) | ![杯子落在客厅目标圆标上](docs/manipulation/settle.png) |

这轮 [ROS 2 配送记录](docs/manipulation/delivery.json) 用了 **72.55 秒仿真时间**，包含 [9 段六轴轨迹](docs/manipulation/plans.json) 和 2 次夹爪开合。回放对行驶等阶段做了加速。

| 验证阶段 | 实现结果 | 验收条件 |
| --- | --- | --- |
| 抬升 | 杯底高出台面 13.92 cm | 至少 10 cm，双指均有接触力 |
| 运输 | 482 个采样点，单侧最小法向力 12.36 N，最大倾角 0.54° | 每侧至少 1 N，倾角不超过 10° |
| 放置 | 水平误差 0.13 mm，桌面支撑力 1.57 N | 水平误差不超过 25 mm，支撑力至少 1 N，夹指脱离 |
| 异常场景 | 苹果、空台面均取消抓取，厨房门被挡时停车 | 三个场景均未发出机械臂轨迹 |

这些数值来自一次物理仿真。场景使用已知地图、理想底盘定位和预先标定的桌面坐标，尚未测量实机重复定位精度。[查看验收逻辑与更多限制](docs/manipulation/README.md)

![夹持力、杯底高度和桌面支撑力的同步变化曲线](docs/results/contact.png)

## 技术选型

| 环节 | 技术 | 在项目中解决的问题 |
| --- | --- | --- |
| 家庭交互 | Python、Pygame、MockLLM，可选 Claude、OpenAI、LangGraph | 二维公寓中处理对话、情绪反馈、设备操作和多步任务 |
| 智能技能调度 | [Llama 双问](homemate/calibrated/router.py)、[实测成本校准](homemate/calibrated/fit.py)、RGB-D 摘要、[可达性复核](homemate/adaptive/docking.py) | 结合请求与观测评分，按技能标识选择抓取模型。必要时先低速靠近、停车复拍，再检查抓取轨迹 |
| 主管与动作学习 | Llama 3.2-3B Q4_K_M、SmolVLA、Diffusion Policy | 主管在合法工具中选点，两类策略根据当前 RGB-D 几何信息、图像和关节反馈预测抓取姿态与开度 |
| 多智能体协作 | LangGraph、SQLite、ROS 2 Action 和服务、Nav2 NavFn | 共享观察和取物历史，复核疑似目标，给每次动作签发单次许可 |
| 三维任务决策 | 受约束的 ReAct、Qwen2.5-0.5B-Instruct INT8、ONNX Runtime | 按观察选择台面、等待、绕行、复看或抓取。限制重试次数，出现驱动故障时停止 |
| 任务与导航 | 共享技能接口、代价地图、A* | 将目标设备转为可停靠的网格位置，保留路线拐点 |
| 底盘控制 | MuJoCo、差速运动学、比例控制或 PPO | 根据位姿误差以 20 Hz 调整车速与转向，逐步核对里程计和前方距离 |
| 策略训练 | Gymnasium、Stable-Baselines3、PyTorch、NumPy | 训练 65,536 步，导出轻量策略，用 CPU 在五个动作中选择 |
| RGB-D 与点云 | MuJoCo、Open3D、ROS 2 PointCloud2、PyTorch PointNet++ MSG / SSG | 按实例识别形状，拟合杯子中心、轴向和杯把，按实测直径设置开口 |
| 特征级融合 | CLIP ViT-B/32、PointNet++ MSG、双向四头交叉注意力 | 融合二维语义与三维形状特征，再检查颜色、杯把朝向与候选数量 |
| 空间对齐与消融 | 相机投影、空间距离偏置、等参数自注意力对照、配对检验 | 分开评估抓取决定与运动轨迹对最终抓稳率的影响 |
| 分数融合基线 | CLIP、PointNet++、颜色与几何约束 | 合并杯子类别得分，提供逐场景对照 |
| 单目视觉基线 | CLIP ViT-B/32、量化 ONNX、ONNX Runtime | 车载 RGB 图像与杯子、苹果、空台面三类文本匹配，杯子须排名第一且相对得分至少 80% |
| 机械臂规划 | ROS 2 Jazzy、MoveIt 2、KDL、OMPL RRTConnect | 求六关节逆解、检查碰撞、规划带时间戳的关节轨迹 |
| 操作与验收 | MuJoCo 自主任务步长 1 ms、基线 2 ms、位置电机、双指接触 | 模拟关节跟踪、夹持、搬运与松爪，检查杯子姿态和支撑力 |
| 六轴控制 | MATLAB R2025b、Simulink、ROS Toolbox、GNU Octave、MuJoCo | 计算空间与载荷，比较 PID、LQR 和受约束 MPC，核对经 ROS 2 返回的逐步状态 |
| 机器人主控 | STM32H743VIT6、四路定时器正交计数、20 kHz PWM、C、ROS 2 Jazzy | 以 200 Hz 闭环控制左右轮和双指，向上位机回传里程计、开口与故障 |
| 编码器接口 | KiCad 9、TPD2E2U06、74LVC2G17、IDC20 | 接收四组 5 V 霍尔编码器 A/B 信号，滤波、施密特整形并输出 3.3 V 逻辑 |
| 机械设计 | CadQuery、Open CASCADE、ezdxf、LibreDWG、FreeCAD | 生成 STEP 装配、DWG/DXF 接口图、载荷计算和公差检验表 |
| 有限元分析 | Gmsh、scikit-fem、CHOLMOD、CalculiX、VTK | 用三维二次四面体计算 7 个承力件的位移与等效应力，比较不同网格和安装约束 |
| 肩座优化 | 静力凝聚、牛顿迭代、库仑摩擦、Goodman 修正与 Miner 累积损伤 | 对比两版肩座的刚度、18 颗螺栓轴力、法兰压力与疲劳应力幅 |

[交叉注意力配送](docs/cross/README.md)、[RGB-D 分数融合](docs/rgbd/README.md)和[单目自主任务](docs/autonomy/README.md)使用 A* 和比例控制跟踪路线，结合激光测距重规划。下方 PPO 数据来自固定路线基线。各模块的输入、输出和设计取舍见[系统架构与控制接口](docs/architecture.md)。

### 车载相机看到了什么

以下三帧来自[轻量版 ROS 2 实验](docs/embodied/README.md)。表中为三条候选描述中“杯子”的相对得分，未经概率校准。

| 咖啡杯 · 99.75% | 苹果 · 0.01% | 空台面 · 6.92% |
| --- | --- | --- |
| ![真实输入给 CLIP 的模拟杯子图像](docs/embodied/mug.png) | ![模拟苹果图像](docs/embodied/apple.png) | ![模拟空台面图像](docs/embodied/empty.png) |
| 允许取杯 | 取消取杯 | 取消取杯 |

### PPO 与比例控制的对照

4 条路线各抽取 6 个初始朝向，两种控制器共用相同底盘、路线、限速和停车阈值。每种控制器都完成了 24 次试验。

| 控制器 | 到达 | 平均停靠误差 | 平均仿真时间 |
| --- | --- | --- | --- |
| 比例控制 | 24/24 | 24.46 mm | 24.84 s |
| PPO | 24/24 | 5.86 mm | 23.85 s |

[查看逐次数据与图表](docs/results/README.md#底盘对照) · [训练方法和日志](docs/embodied/README.md#训练和评测) · [下载轻量版视频](docs/media/HomeMate-embodied.mp4?raw=true) · [下载底盘控制视频](docs/media/HomeMate-3D-control.mp4?raw=true)

## 机械设计

![腕部与双指夹爪结构渲染，展示关节安装盘、夹指和参考杯](docs/images/revb-grip.jpg)

*Rev B 腕部与夹爪的 CAD 渲染。以下两张是 FreeCAD 打开 STEP 文件的界面截图。*

| 夹爪双丝杠传动 | 轮端双轴承剖面 |
| --- | --- |
| [![双指夹爪与导向机构](docs/cad/revb/HM-B-Hand-view.png)](docs/cad/revb/HM-B-Hand-view.png) | [![轮毂、法兰轴和独立轴承座](docs/cad/revb/HM-B-Section-view.png)](docs/cad/revb/HM-B-Section-view.png) |

机械版按 **0.40 kg 总载荷**估算，底板 394 × 394 mm，轮距 308 mm，大臂和前臂轴距分别为 340、320 mm。空载机械部分约 21.39 kg，未含电池、驱动器、线束和护罩。

| 部位 | 选型与设计 |
| --- | --- |
| 六轴伺服 | J1 选 FHA-14C，肩肘选两套带保持制动的 BHA-17A，腕部选两套 FHA-11C 和一套 FHA-8C，均为 100∶1 谐波减速 |
| 车轮 | 两套 Pololu #4694，24 V，70∶1，每侧两只 6001-2RS/C3 独立支承 |
| 夹爪 | 两套 Pololu #5218，12 V，150.58∶1，Tr6×1 丝杠与 MR125 轴承，设计开口 52–132 mm |
| 连接与加工 | 23 组共 161 颗螺钉，47 项首件检验特征，涵盖轴承配合、止口、轴距与导向 |
| 文件验证 | 65 个主模型，持杯装配共 248 个实体，6 张 DWG 与 DXF 的 41 个标注尺寸经回读比对 |

**制造前需要复核肩轴负载和腕部活动范围。** 近水平伸臂的肩轴需求约 36.69 N·m，高于简化仿真设置的 32 N·m。腕部向内折叠时存在自碰，Rev B 建模暂限 J5 在 −1.90 至 +0.20 rad。现有 MoveIt 和 MuJoCo 配置仍对应简化模型。原厂接插件、线束、散热、制动及动态稳定性尚待实物验证。

[完整设计说明](docs/cad/revb/README.md) · [9 页计算书](docs/cad/revb/HM-B-Design.pdf) · [6 张工程图](docs/cad/revb/HM-B-Drawings.pdf) · [Excel 选型与公差表](docs/cad/revb/HM-B-Spec.xlsx?raw=true) · [持杯 STEP](docs/cad/revb/HM-B-Lift.step?raw=true) · [早期 Rev A 方案](docs/cad/README.md)

## 三板控制系统

[下载三块 PCB 的完整工程、固件和验证数据](hardware/HomeMate-Drive-A0.zip?raw=true) · [接线总览](hardware/README.md) · [ROS 2 通信协议](hardware/HM-H743/PROTOCOL.md) · [原双板工程归档](hardware/HomeMate-PCB-A0.zip?raw=true)

### 四路电机驱动板 HM-DRV4

[中文接线手册](hardware/HM-DRV4/HM-DRV4-Guide.pdf) · [技术选型与电路说明](hardware/HM-DRV4/README.md) · [原理图](hardware/HM-DRV4/HM-DRV4.pdf) · [四层 PCB](hardware/HM-DRV4/HM-DRV4.kicad_pcb) · [STEP](hardware/HM-DRV4/assembly/HM-DRV4.step) · [BOM](hardware/HM-DRV4/assembly/BOM.csv) · [制板文件](hardware/HM-DRV4/fabrication/)

[![HM-DRV4 四路电机驱动板 KiCad 三维效果图](hardware/HM-DRV4/views/side.png)](hardware/HM-DRV4/README.md)

驱动板为 170 × 120 mm 四层板，含 122 个元件。四颗 DRV8874 接收主控的 20 kHz PWM、方向和使能信号。每轴独立斩波限流。电流经缓冲引出到 J10，任一通道持续过载或全桥报错，硬件锁存会关闭四路输出。主控接收汇总状态，读取各轴电流需外接高阻采集设备。

| 负载 | 供电与端口 | 每轴标称斩波限流 | 持续过载比较点 | ngspice 理想阶跃过阈时间 |
|---|---|---:|---:|---:|
| 左右轮 · Pololu 4694 | 24 V，J11 / J12 | 2.037 A | 1.273 A | 持续 1.80 A 时约 60 ms |
| 双指 · Pololu 5218 | 12 V，J13 / J14 | 0.447 A | 0.279 A | 持续 0.40 A 时约 66 ms |

**独立急停**使用外接常闭按钮直接断开两只继电器的线圈供电，分别切断 24 V 与 12 V 电机母线。解除急停后需手动恢复供电和运行许可，再由主控使能。独立断电不依赖 ROS 2 或 MCU。普通继电器和单通道急停回路没有安全等级，急停后仍有母线余压和机械惯性。

[![驱动板电流检测、过载与急停等效仿真](hardware/HM-DRV4/views/protection.png)](hardware/HM-DRV4/validation/README.md)

[驱动板验证报告](hardware/HM-DRV4/validation/README.md)记录了 19 个主控连接针脚的网表比对、12 种故障注入和四组 ngspice 仿真。仿真中的 20 ms 起动脉冲均未越过比较门限。24 V 母线在单纯电阻泄放模型中约 1.05 s 降到 5 V。电机回馈、TVS 峰值钳位、实际停机距离和温升仍需台架验证。

### 主控与编码器采集

| STM32H743 机器人主控板 | 四路编码器接口板 |
| --- | --- |
| [![主控板 KiCad 三维装配](hardware/HM-H743/views/side.png)](hardware/HM-H743/README.md) | [![编码器板 KiCad 三维装配](hardware/HM-ENC4/views/side.png)](hardware/HM-ENC4/README.md) |
| **HM-H743** · 四层，100 × 80 mm，56 个元件 | **HM-ENC4** · 双层，78 × 80 mm，60 个元件 |
| [中文手册](hardware/HM-H743/HM-H743-Guide.pdf) · [原理图](hardware/HM-H743/HM-H743.pdf) · [STEP](hardware/HM-H743/assembly/HM-H743.step) · [BOM](hardware/HM-H743/assembly/BOM.csv) | [中文手册](hardware/HM-ENC4/HM-ENC4-Guide.pdf) · [原理图](hardware/HM-ENC4/HM-ENC4.pdf) · [STEP](hardware/HM-ENC4/assembly/HM-ENC4.step) · [BOM](hardware/HM-ENC4/assembly/BOM.csv) |

HM-ENC4 把左右轮和两根夹指的八路 A/B 信号通过 IDC20 排线送到主控。STM32 每 5 ms 计算轮速和夹指位移，底盘使用速度前馈与 PI 反馈，夹爪先分别归零，再用双指行程差修正两侧速度。Linux 主机上的 ROS 2 Jazzy 节点通过串口下发速度与开口，并接收里程计、开口和故障状态。

![C 控制器在等效电机模型上的速度、角速度、开口与双指行程差](hardware/HM-H743/views/control.png)

| 标称工况 | 对照模型 | 编译后的 C 控制器接入虚拟电机 |
| --- | ---: | ---: |
| 直行速度误差 RMS | 仅前馈 39.55 mm/s | 16.16 mm/s |
| 转向角速度误差 RMS | 仅前馈 0.15976 rad/s | 0.01444 rad/s |
| 双指行程差峰值 | 两侧独立 0.0440 mm | 同步控制 0.0270 mm |

三板均通过 KiCad 电气与布线规则检查，主控与编码器板的 20 针排线逐脚匹配。[主控固件](hardware/HM-H743/firmware/)已交叉编译。用虚拟串口将[真实 ROS 2 节点](hardware/HM-H743/ros2/bridge.py)与主机端 C 控制器联调，验证了四项服务、话题超时、错误帧处理和断联锁存。另做的 60 组参数对照中，双指偏差全部降低，直行和转向误差分别在 55 组和 45 组降低。

**三块板均未打样或通电。** 图片来自 KiCad 三维渲染，运动指标来自[控制器与模型联测](hardware/HM-H743/validation/README.md)。四路功率级仅用于轮与夹指，六轴机械臂仍使用 MoveIt 2 仿真链路。

## 有限元分析

按 Rev B 的实际零件几何，对回转支筒、肩座、大臂、前臂、滚转桥、俯仰桥和右夹指做了线弹性静力分析。支筒与臂件按装配质量和重心加载，重力乘 1.30，载杯时含 0.40 kg 负载。夹指单独施加 12 N 单侧夹紧反力及分担的竖向载荷。

**原 Rev B 按孔壁固定计算时，近水平伸臂的肩座最大节点位移为 0.448 mm。** 变形集中在远离支承的上端，底脚和立板过渡处值得优先复核。下图左侧为 von Mises 应力，右侧几何变形放大 30 倍，灰线为原形。

![肩座近水平伸臂工况下的等效应力与变形云图](docs/fea/L01.png)

| 代表工况 | 最大位移 | 体积 P99 应力 | 积分点峰值应力 |
| --- | ---: | ---: | ---: |
| [肩座 · 近水平伸臂](docs/fea/L01.png) | 0.448 mm | 28.15 MPa | 69.27 MPa |
| [大臂 · 近水平伸臂](docs/fea/L02.png) | 0.378 mm | 10.25 MPa | 21.95 MPa |
| [滚转桥 · 倾斜](docs/fea/L04.png) | 0.284 mm | 11.37 MPa | 31.09 MPa |
| [夹指 · 上提](docs/fea/G11.png) | 0.046 mm | 3.60 MPa | 19.77 MPa |

26 组工况共用 23 套网格，另做肩座安装约束对照。CalculiX 复算了 7 个代表工况。最后两档网格间，最大位移的变化不超过 1.67%，局部应力峰值的变化最高仍有 18.72%。这些位移相对各自支承计算。下面单独复算肩座的圆角、预紧与接触，实机强度仍待验证。

[完整分析与 7 组云图](docs/fea/README.md) · [10 页中文报告](docs/fea/HomeMate-FEA.pdf) · [ParaView 三维结果](docs/fea/HomeMate-VTU.zip?raw=true) · [CalculiX 输入文件](docs/fea/HomeMate-CalculiX.zip?raw=true) · [86 次基础求解记录](docs/fea/cases.csv)

## 肩座优化

**S4R 在原肩座两侧各增加一片 4 mm 厚的加强筋，保留轴高和 18 个安装孔，单件增重 18.40 g。** 两版均先预紧底部 6 颗 M5 和肩轴侧 12 颗 M3，再计算法兰分离、摩擦滑移及工作载荷下的变形。下表采用相同的接触模型，与上节孔壁固定的线性结果分开比较。

![原肩座与圆角双筋肩座在同一色标下的位移，变形放大 30 倍](docs/shoulder/motion.png)

| 近水平伸臂，持杯 0.40 kg | 原 Rev B | 圆角双筋 S4R | 变化 |
| --- | ---: | ---: | ---: |
| 肩座质量 | 393.55 g | 411.96 g | 增加 4.68% |
| 肩轴中心相对预紧状态的位移 | 0.21504 mm | 0.02205 mm | 降低 89.7% |
| 肩座最大节点位移 | 0.40397 mm | 0.04345 mm | 降低 89.2% |
| 工作载荷引起的应力增量 P99 | 27.40 MPa | 11.53 MPa | 降低 57.9% |
| 含预紧的总应力峰值 | 152.41 MPa | 151.85 MPa | 降低 0.4% |
| 收纳至伸臂往返的最大 Goodman 修正幅 | 30.82 MPa | 18.83 MPa | 降低 38.9% |

**仍需验证肩轴法兰接触。** 在 144 个接触分区下，J2 最大开口从 0.951 降至 0.495 μm，分离面积占比却从 29.68% 增至 32.36%。用 3.50 mm 实体网格复核，把接触分区从 144 加密至 576 后，分离率的高低顺序反转。两版分离率的差异仍需实测，螺钉头下的局部应力也仍然较高。疲劳分析假设 100 万次往返，使用相近铝材的拟合曲线并做了外推。结果用于选样，实际寿命还需台架试验确认。

[结构尺寸与计算过程](docs/shoulder/README.md) · [五页中文对比图](docs/shoulder/L01-review.pdf) · [优化件 STEP](docs/shoulder/L01-S4R.step?raw=true) · [持杯总装 STEP](docs/shoulder/HM-S4R-Lift.step?raw=true) · [接触压力](docs/shoulder/contact.png) · [疲劳分布](docs/shoulder/fatigue.png) · [快速复算](docs/shoulder/README.md#快速复算)

## 六轴控制仿真

**六轴机械臂在 MATLAB R2025b 和 Simulink 中完成了运动学、工作空间与奇异性、逆动力学、三环伺服、控制器对比、负载敏感性和 ROS 2 联合仿真。** 本实验用 S4R 机械装配的质量、重心与惯量，固定底盘并把负载刚性连接到腕部。自由杯的夹持和释放见上方配送实验。

[![机械臂带 400 g 负载跟踪轨迹，右侧同步显示肩轴角度、力矩和末端误差](docs/matlab/tracking.png)](docs/matlab/HomeMate-MPC.mp4?raw=true)

[查看七项结果与复现步骤](docs/matlab/README.md) · [观看 10.8 秒回放](docs/matlab/HomeMate-MPC.mp4?raw=true) · [五页中文报告](docs/matlab/HomeMate-MATLAB.pdf) · [完整 Simulink 演示包](docs/matlab/HomeMate-demo.zip?raw=true) · [配套源码](matlab/) · [原始曲线](docs/matlab/traces.zip?raw=true)

[独立解压验证](https://github.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/actions/runs/49611463713)已通过。解压演示包后，在 MATLAB R2025b 和 Simulink 中运行 `HomeMateDemo.m`，即可打开模型并复算 400 g MPC 轨迹。查看视频和报告无需安装 MATLAB。

三种控制器沿同一条轨迹运动。在 4.45 s 至 4.70 s 之间，肩轴受到 −5.5 N·m 的外力矩。下表比较 400 g 实际负载下，当控制器采用不同负载估计时的末端误差。数值越小越好。

| 控制器 | 按 200 g 前馈的 RMS | 按 200 g 前馈的峰值 | 按 400 g 前馈的 RMS | 按 400 g 前馈的峰值 |
| --- | ---: | ---: | ---: | ---: |
| PID | **1.157 mm** | 8.789 mm | 2.024 mm | 14.240 mm |
| LQR | 1.351 mm | **6.712 mm** | **1.825 mm** | **13.139 mm** |
| MPC | 1.513 mm | 7.140 mm | 1.915 mm | 13.637 mm |

**负载估计会改变排名。** 本次 400 g 试验中，低估负载带来的补偿偏差与外扰方向相反，部分抵消了扰动。在扰动前，按实际负载计算前馈能让三种控制器的最大误差均降至 0.008 mm 以内。空载时，更新前馈使 PID 的全程 RMS 从 8.328 降至 2.353 mm。综合 0、160、400 g 三组匹配负载的结果，建议先标定负载，再用 LQR 做台架对照。

![固定前馈与匹配前馈下三种控制器的末端位置均方根误差](docs/matlab/comparison.png)

[原生运行](https://github.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/actions/runs/49610123807)逐点核对了 9 组 MATLAB 与 Simulink 曲线，每组 2,161 点、43 个通道。另有 9 组匹配负载试验。ROS Toolbox 双节点和独立的 ROS 2 Jazzy 与 MuJoCo 链路各完成 2,160 次命令与反馈交换。实验按仿真步同步，电机电气参数采用等效估算，实时性、定位精度和温升仍需实机验证。

## 快速运行

推荐 Python 3.12。克隆仓库后，可先用标准库复核已发布的接触数据、底盘对照、有限元与六轴控制记录，无需安装仿真环境。

```bash
git clone https://github.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project.git
cd HomeMate-AI-Robotis-Project
python -m homemate.cross.audit
python -m homemate.autonomy.verify docs/cross/delivery.zip
python -m homemate.rgbd.audit
python -m homemate.autonomy.verify docs/rgbd/delivery.zip
python -m homemate.autonomy.verify docs/autonomy/episodes.zip
python docs/results/verify.py
python docs/fea/verify.py
python docs/shoulder/verify.py
python docs/matlab/verify.py
```

[分环境测试记录](docs/results/README.md#二维交互与自动化测试)覆盖早期的 191 项测试，离线评测通过 20 个场景、109 条判据。[自主任务测试](docs/autonomy/README.md#验证与边界)和[三维感知回归](docs/rgbd/tests.txt)单独列出。下面的三维实验和二维应用可分别安装。使用相机识别的三维实验首次运行 `fetch` 时，需联网下载并校验约 156 MB 的量化 CLIP 模型与分词器。

### 智能技能调度快速入口

在仓库根目录使用 Python 3.12 和 NumPy，运行 `python -m homemate.calibrated.report` 即可离线复算 72 次闭环任务与 216 个并发请求。按[环境与基础模型](docs/imitation/README.md#安装环境和基础权重)准备后，下面的命令分别运行窄道后沿配送、直接调用 Llama 双问和并发测速。复跑请为仿真更换输出目录。

```bash
PY="$PWD/runs/moveit/bin/python"
"$PY" -m homemate.calibrated --mode auto --layout shelf --request all --out runs/demo-shelf
"$PY" -m homemate.calibrated.online --mode auto --layout dusk --request express --out runs/demo-direct
"$PY" -m homemate.calibrated.parallel
```

并发测速使用三个常驻进程，需足够的 CPU 内存，会重写本地并发记录。重新计时后用 `"$PY" -m homemate.calibrated.report --write` 更新对应报表。[完整步骤](docs/calibrated/README.md#复现实验)包含评分验证、拟合、闭环对照、独立复核和视频生成。

### 上一版后沿抓取入口

在仓库根目录用 Python 3.12 和 NumPy 运行 `python -m homemate.adaptive.report` 可离线复算前后对比。重新仿真请先按[环境和模型安装说明](docs/imitation/README.md#安装环境和基础权重)完成准备。下面的示例执行两次后沿配送和一次混放加急任务。复跑请更换输出目录。固定策略可用 `--mode smolvla` 或 `--mode diffusion`。

```bash
PY="$PWD/runs/moveit/bin/python"
"$PY" -m homemate.adaptive --mode auto --layout back --request all --out runs/demo-rear
"$PY" -m homemate.adaptive --mode auto --layout market --request express --out runs/demo-mixed
```

[完整复现实验](docs/adaptive/README.md#复现实验)包括旧版重跑、后沿路径对照、交换候选顺序、两种缓存条件测速和视频生成。保留 `python -m homemate.dispatch.report` 复算[上一版三组实验](docs/dispatch/README.md)。

### 主管与抓取策略快速入口

用 Python 3.12 和 NumPy 运行 `python -m homemate.imitation.report` 即可复核已发布数据。完成[依赖和权重准备](docs/imitation/README.md#安装环境和基础权重)后，在仓库根目录运行下列示例。各入口使用独立目录，复跑时更换 `--out`。

```bash
PY="$PWD/runs/moveit/bin/python"
"$PY" -m homemate.imitation --scenario kitchen --out runs/llama-demo
"$PY" -m homemate.imitation --head llama --arm diffusion --scenario mixed --out runs/diffusion-demo
"$PY" -m homemate.imitation --head qwen --arm moveit --scenario cart --out runs/moveit-demo
```

### 多智能体快速入口

在 Python 3.12 和 NumPy 环境中运行 `python -m homemate.team.report` 和 `python -m homemate.team.probe` 可以复核已发布的闭环记录和静态识别。要在 Linux 上重新仿真，按[完整安装步骤](docs/team/README.md#复现步骤)创建含 Nav2 的 MoveIt 环境，并下载和校验 CLIP 与 Qwen。下面的命令也适用于刚完成方案一的环境。

```bash
PY="$PWD/runs/moveit/bin/python"
"$PY" -m pip install -r requirements-team.txt
"$PY" -m homemate.team --mode D --scenario recovery --out runs/team-demo
```

### 方案一 · 交叉注意力与六轴自适应抓放

在支持 EGL 的 Linux 上准备 Micromamba 和 C 编译器。此方案自动启用原生 ROS 2 仿真节点，首次运行还需下载约 519 MB 的 Qwen 模型和分词器。

```bash
micromamba create -y -p "$PWD/runs/moveit" -f environment-moveit.yml
PY="$PWD/runs/moveit/bin/python"
"$PY" -m pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu
"$PY" -m pip install -r requirements-cross.txt pytest
export MUJOCO_GL=egl OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
"$PY" -m homemate.embodied.fetch
"$PY" -m homemate.autonomy.qwen
"$PY" -m homemate.cross --scenario recovery
```

在相同环境中，运行新模型的配送任务和两轮消融结果校验可用以下命令。两种模型默认采用仓库内对应的三份权重。

```bash
"$PY" -m homemate.ablation --mode cross --agent rules --scenario recovery --out runs/ablation/smoke/cross
"$PY" -m homemate.ablation --mode self --agent rules --scenario recovery --out runs/ablation/smoke/self
"$PY" -m homemate.ablation.audit
"$PY" -m homemate.ablation.locked check
"$PY" -m homemate.ablation.challenge_report
```

首版六场景批量验收使用 `--scenario all`，记录写入 `runs/cross/delivery/`。运行 `"$PY" -m homemate.cross.recheck` 可从发布的 RGB-D 数据重新推理。前两版可通过 `python -m homemate.rgbd` 和 `python -m homemate.autonomy` 调用。详见[训练与复现](docs/cross/README.md#复现实验)和[测试记录](docs/cross/tests.txt)。

### 方案二 · 在 CPU 上体验三维导航与视觉

可在独立 Python 虚拟环境中直接运行。此模式用库存状态记录取放，适合单独验证底盘和视觉。

```bash
python -m pip install -r requirements-embodied.txt
python -m homemate.embodied.fetch
python -m homemate.embodied --scene all
python -m homemate.embodied.evaluate --trials 24 --seed 2026
```

只体验底盘时，安装 `requirements-control.txt` 后运行 `python -m homemate.control --trace runs/coffee.jsonl`，无需下载 CLIP。

### 方案三 · 二维家庭交互

```bash
python -m pip install -r requirements-minimal.txt
python -m homemate.main --offline
```

按 `Enter` 输入英文请求，再按一次提交。也可以运行 `python -m homemate.main --script tired_coffee --auto-run` 自动演示。下图是由脚本设置示例对话和设备状态后截取的 Pygame 界面。

![二维公寓、主人与机器人位置、模拟设备和对话面板](docs/images/pygame_demo.png)

[交互、语音与模型配置](docs/interaction.md) · [无界面评测和测试记录](docs/results/README.md) · [源代码导航与扩展](docs/architecture.md#扩展项目)
