# HomeMate · 家庭服务机器人

HomeMate 从客厅驶向厨房，用车载相机确认台面上有杯子，夹起杯子并带回客厅，再把它放到桌面的圆标上。

[观看 36 秒配送回放](docs/media/HomeMate-arm.mp4?raw=true) · [查看逐步截图与实验数据](docs/results/README.md) · [下载机械设计包](docs/cad/revb/HomeMate-RevB.zip?raw=true) · [有限元分析](#有限元分析) · [肩座优化](#肩座优化) · [快速运行](#快速运行)

![HomeMate Rev B 的两种姿态，左侧为空爪收纳，右侧为伸臂持杯](docs/images/revb-studio.jpg)

*同一台机器人的两种姿态。效果图由 Rev B CAD 装配体在 Blender 中渲染。下方的物理仿真使用简化几何和独立的质量参数。*

HomeMate 源于多伦多大学 MIE1077 课程项目（2026）。项目包含二维家庭交互、三维具身智能仿真和移动机械臂的机械设计。**取杯、搬运和放置已经在 MuJoCo 中完成接触验证，硬件仍处于样机设计阶段。** 运行三维实验无需大模型 API 密钥。

## 一次完整的配送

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
| 任务与导航 | 共享技能接口、代价地图、A* | 将目标设备转为可停靠的网格位置，保留路线拐点 |
| 底盘控制 | MuJoCo、差速运动学、比例控制或 PPO | 根据位姿误差以 20 Hz 调整车速与转向，逐步核对里程计和前方距离 |
| 策略训练 | Gymnasium、Stable-Baselines3、PyTorch、NumPy | 训练 65,536 步，导出轻量策略，用 CPU 在五个动作中选择 |
| 视觉确认 | CLIP ViT-B/32、量化 ONNX、ONNX Runtime | 车载 RGB 图像与杯子、苹果、空台面三类文本匹配，杯子须排名第一且相对得分至少 80% |
| 机械臂规划 | ROS 2 Jazzy、MoveIt 2、KDL、OMPL RRTConnect | 求六关节逆解、检查碰撞、规划带时间戳的关节轨迹 |
| 操作与验收 | MuJoCo 2 ms 物理步长、位置电机、双指接触 | 模拟关节跟踪、夹持、搬运与松爪，检查杯子姿态和支撑力 |
| 机械设计 | CadQuery、Open CASCADE、ezdxf、LibreDWG、FreeCAD | 生成 STEP 装配、DWG/DXF 接口图、载荷计算和公差检验表 |
| 有限元分析 | Gmsh、scikit-fem、CHOLMOD、CalculiX、VTK | 用三维二次四面体计算 7 个承力件的位移与等效应力，比较不同网格和安装约束 |
| 肩座优化 | 静力凝聚、牛顿迭代、库仑摩擦、Goodman 修正与 Miner 累积损伤 | 对比两版肩座的刚度、18 颗螺栓轴力、法兰压力与疲劳应力幅 |

三维配送由 Python 编排任务顺序，PPO 负责局部行驶，CLIP 负责类别确认，MoveIt 2 负责机械臂轨迹。二维对话代理与三维实验共用技能接口。各模块的输入、输出和设计取舍见[系统架构与控制接口](docs/architecture.md)。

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

## 快速运行

推荐 Python 3.12。克隆仓库后，可先用标准库复核已发布的接触数据、底盘对照与有限元记录，无需安装仿真环境。

```bash
git clone https://github.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project.git
cd HomeMate-AI-Robotis-Project
python docs/results/verify.py
python docs/fea/verify.py
python docs/shoulder/verify.py
```

[分环境测试记录](docs/results/README.md#二维交互与自动化测试)共覆盖 191 项测试，离线评测通过 20 个场景、109 条判据。下面三种方案可独立安装。使用相机识别的三维实验首次运行 `fetch` 时，需联网下载并校验约 156 MB 的量化 CLIP 模型与分词器。

### 方案一 · 六轴抓取与放置

在具有 EGL 支持的 Linux 上安装 Micromamba 后执行。此模式自动启用原生 ROS 2 仿真节点。

```bash
micromamba create -y -p "$PWD/runs/moveit" -f environment-moveit.yml
micromamba run -p "$PWD/runs/moveit" python -m pip install -r requirements-embodied.txt pytest
micromamba run -p "$PWD/runs/moveit" python -m homemate.embodied.fetch
micromamba run -p "$PWD/runs/moveit" python -m homemate.embodied --arm --scene all
```

正常场景应输出 `delivered`，苹果与空台面为 `visual_rejection`，挡路场景为 `blocked`。批量测试四项均符合预期时退出码为 0。详见[机械臂实验、ROS 2 话题与回放](docs/manipulation/README.md)。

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
