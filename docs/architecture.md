# 系统架构与控制接口

[项目首页](../README.md) · [机械臂运行手册](manipulation/README.md) · [训练与视觉](embodied/README.md) · [实验记录](results/README.md)

HomeMate 包含三类应用。二维应用处理对话，固定路线基线评估导航与接触，自主配送根据传感器反馈选择工具。三者共用公寓地图，各个三维入口复用差速底盘、视觉校验、机械臂规划与接触验收。机械设计单独生成，修改 CAD 参数不会自动改写控制器。

## 自主配送

### Llama 双问校准与并发推理

[当前入口](../homemate/calibrated/__main__.py)复用下方的可达性复核、一次性许可和轨迹检查。Llama 3.2-3B-Instruct 继续负责首个搜索点。调度器只接受加急和轻拿两种白杯配送请求。视觉、关节与轮速反馈、抓取策略和硬件接口沿用上一版。

```mermaid
flowchart LR
    A[历史双策略实测时间与夹持力] --> B[拟合选择门槛]
    C[有限摘要的正反问法] --> D[Llama 原始肯定和否定分数]
    E[已复核观测与任务] --> F[提取当前摘要]
    F --> G[取出两组分数并计算分差]
    D --> G
    B --> H{高于门槛吗}
    G --> H
    H -->|高于| I[SmolVLA]
    H -->|低于| J[Diffusion Policy]
    H -->|无效或相等| K[终止抓取]
    I --> L[轨迹和碰撞检查]
    J --> L
```

[预计算](../homemate/calibrated/bank.py)覆盖 72 种合法摘要，只存原始分数。[校准](../homemate/calibrated/fit.py)使用旧实验相同输入的双策略记录，按加急任务的动作生成耗时和轻拿任务的采样峰值力拟合门槛。[在线双问入口](../homemate/calibrated/online.py)可直接重算模型分数。传感器必须实时通过复核，动作也须由获选策略重新生成。

[并发测试](../homemate/calibrated/parallel.py)单独启动三个常驻进程，按相同顺序提交三种方案的 RGB-D 观测和关节状态。各进程持有独立模型与有界请求队列，主进程以单调时钟计到收到动作或拒抓结果。该测试离线重放输入，不发送机械臂指令。详见[闭环对照、计时边界与复现](calibrated/README.md)。

### 可达性复核与上一版单问调度

[上一版入口](../homemate/adaptive/__main__.py)沿用六个软件智能体、一次性许可、ROS 2 和 H743 反馈。正面相机确认目标后，[反思与独立许可检查](../homemate/team/agents.py)把杯心投影到底盘前向。超过 550 mm 时，抓取从可用工具中移除。[低速前移](../homemate/adaptive/docking.py)只用于正对这两处仿真台面的姿态。停车后使用第二相机重拍，重新检查杯心一致性和距离。过远、过期、复核失败或已超预算均不能绕过检查抓取。

```mermaid
flowchart TD
    A[正面相机确认杯心] --> B{超过抓取距离吗}
    B -->|是| C[清除旧目标，低速前移至多 50 mm]
    C --> D[停车并用第二视角重新定位]
    B -->|否| E[原有复核和安全检查]
    D --> E
    E -->|允许抓取| F[Llama 判断是否需要额外小心]
    E -->|未通过| G[拒绝或停止]
    F --> H[按固定含义与耗时权重选择一种技能]
    H --> I[生成四个关键姿态]
    I --> J[检查轨迹与间隙，合格后执行]
```

[技能选择](../homemate/adaptive/manager.py)不向主管展示候选列表。肯定与否定分数分别绑定 SmolVLA 与 Diffusion Policy。肯定分扣除固定的 ln 2 后再比较，原始分数和调整后分数均须有限且无平局。两种模型仍共用[轨迹检查](../homemate/imitation/motion.py)。只在为可达性重新停靠后改变下探和抬升的插值，在径向平面中连接预测腕心，校验关节分支、限位、离散速度和加速度。详见[对照、诊断轨迹与复现步骤](adaptive/README.md)。

### 历史基线中的 Llama 双候选调度

[技能调度入口](../homemate/dispatch/__main__.py)在同一台机器人上复用六个智能体和同一份 Llama 3.2-3B-Instruct 权重。主管先选搜索地点。只有目标复核通过、底盘停稳、拿到单次抓取许可后，[选择器](../homemate/dispatch/manager.py)才根据配送偏好和相机观测，在两种学习策略之间选择一次。只执行获选策略。固定模式保留相同的搜索、复核、规划、控制和验收过程。

```mermaid
flowchart LR
    A[配送偏好] --> C[Llama 技能选择]
    B[已许可的 RGB-D 观测摘要] --> C
    C -->|A| D[Diffusion Policy]
    C -->|B| E[SmolVLA]
    F[最新图像、杯子几何量和关节状态] --> D
    F --> E
    D --> G[末端、开度、前臂与夹指间隙、碰撞检查]
    E --> G
    G -->|通过| H[ROS 2 轨迹和 H743 夹爪闭环]
    G -->|越界| I[停止并记录原因]
```

[MuJoCo 间隙检查](../homemate/imitation/motion.py)在独立状态中扫描每段学习轨迹的离散关节位置，补查原 MoveIt 2 简化模型忽略的前臂与夹指。指令发送前必须留出至少 1 mm。这是特定部件的附加检查，不能保证连续碰撞安全。[12 个布局的三组实验及局限](dispatch/README.md) · [原始选择和控制记录](dispatch/auto.zip)

### Llama 主管与学习型抓取

[模仿学习入口](../homemate/imitation/__main__.py)复用六个角色，默认 Llama 3.2-3B-Instruct 与 SmolVLA，分别用 `--head` 和 `--arm` 切换主管与抓取方法。原 `homemate.team` 保留 Qwen 默认配置，可传 `--policy llama`。历史基线的抓取与新实验的规划对照都走 MoveIt 2。

```mermaid
flowchart TD
    A[合法工具和观测] --> B[Llama 或 Qwen]
    B --> C[安全许可]
    C --> D[导航与 RGB-D 复核]
    D --> E[最新图像、杯子几何量和实测关节]
    E --> F[SmolVLA 或 Diffusion Policy]
    E --> G[MoveIt 2 逆解和规划]
    F --> H[四个姿态、开度和轨迹检查]
    H --> I[ROS 2 六轴轨迹与 H743 夹爪反馈]
    G --> I
    I --> J[双侧接触和抬升检查]
    J --> K[运送、放置、稳定性验收]
```

[示教采集](../homemate/imitation/collect.py)从机器人停靠后开始。两种学习策略只接管抓取，预测失败或轨迹检查未通过时停止。夹爪间距以模型输出为目标，双指实际接触、持续承重与桌面支撑力由 MuJoCo 核验。六组任务的输入、控制与响应分别归档。[控制边界与技术选型](imitation/README.md#技术选型) · [推理计时范围](imitation/README.md#推理速度)

### 单机器人多智能体协作

`python -m homemate.team` 默认运行 D 组。一次 ReAct 决策调用一次 LangGraph，领域角色依据上一动作的观测和当前合法工具提出建议。主管处理多选，安全角色独立核验许可。除仿真执行器外的角色均不直接写入底盘或机械臂。详见[角色与接口](team/README.md#六个智能体怎样协作)和[分组对照](team/README.md#四组对照)。

```mermaid
flowchart LR
    W[(SQLite 观测与历史)] --> N[导航]
    N --> P[感知]
    P --> M[操作]
    M --> R[反思]
    R --> Q[主管与受限 ReAct]
    Q --> S{安全许可}
    S -->|通过| X[单一执行器]
    S -->|拒绝| H[停止]
    X --> V[导航和双视角 RGB-D]
    X --> A[MoveIt 2 和夹爪]
    V --> T[MuJoCo 与 H743 软件在环]
    A --> T
    T -->|本轮观测| W
    T -->|新鲜状态| S
```

仿真使用独立 ROS 2 命名空间。`team/proposal` 为消息，`team/authorize` 为服务，`compute_path_to_pose` 为 Nav2 的路径规划 Action。自定义服务端用 HomeMate A* 生成路径，NavFn 检查可达性。切换相机或撤回夹爪后，执行器清除可抓位姿。下一次抓取必须有当前台面的最新测量。安全停机由独立的 H743 控制器状态和原有执行监控共同约束。

### 视觉和操作基线

`python -m homemate.cross` 启动[交叉注意力配送](cross/README.md)。`python -m homemate.rgbd` 保留[原版分数融合](rgbd/README.md)。MuJoCo 在同一姿态采集 RGB 与米制深度，Open3D 反投影到相机光学坐标系。ROS 2 传输同步的 `camera/image_raw`、`camera/depth/image_raw`、`camera/camera_info`、`camera/points`。订阅端校验时间戳、内参与点云布局，用里程计和标定外参转到台面附近，体素降采样并分离实例。

[空间对齐与消融](ablation/README.md)沿用 CLIP 和 PointNet++，用里程计、相机内参和图像裁剪参数将局部点群中心投影到 7 × 7 图像块网格。两组融合头均用距离偏置。分别在各自模态内做自注意力或交换两路键和值，最后取三个随机种子模型的平均类别概率。接口见 [AlignedDetector](../homemate/ablation/perception.py)，两组共享颜色、位姿与唯一候选检查。

[三维感知](../homemate/rgbd/perception.py)分别保留实例的米制坐标和供分类的 256 点样本。[新版](../homemate/cross/features.py)从 CLIP 读取 49 个图像块与全局图像向量，从 PointNet++ 读取 10 个点群与全局形状向量。[双向交叉注意力](../homemate/cross/model.py)将两组序列投影至 64 维，分别作为另一组的键和值。两路更新后的特征用于四分类。原版使用两个分类器杯子得分的几何平均。两者均保留白色、杯把及可达范围检查。[位姿估计](../homemate/rgbd/pose.py)给出中心与旋转矩阵，腕部跟随偏航角，夹爪控制器使用受行程限制的开口。抓空后丢弃旧位姿。

`python -m homemate.autonomy` 保留[单目自主配送基线](autonomy/README.md)。三条路径共用决策和执行代码。[任务状态](../homemate/autonomy/react.py)限制可用动作，[本地 Qwen](../homemate/autonomy/qwen.py)在多个选项间选择。每个工具返回观察值后重新评估下一步。主机编译 [H743 控制核心](../hardware/HM-H743/firmware/)，在 MuJoCo 步进期间读取编码器并更新轮速和夹爪。主回路不打开串口。

```mermaid
flowchart TD
    A["任务目标与最新观察"] --> B["ReAct 工具选择与动作约束"]
    B --> C["检查候选台面"]
    C --> D["A* 与 ROS 2 里程计、激光"]
    D -->|挡路| E["停车并回报阻挡格"]
    E --> A
    D -->|单目基线| F["RGB → CLIP 分类 → 固定杯径定位"]
    D -->|RGB-D| M["Open3D → PointCloud2 → 实例分割"]
    M -->|特征融合| N["CLIP 与 PointNet++ 双向交叉注意力、位姿与开口估计"]
    M -->|分数融合| P["合并两种分类结果、位姿与开口估计"]
    P --> A
    N --> A
    F --> A
    B --> G["MoveIt 2 规划六轴轨迹"]
    G --> H["夹持、抬升与松爪验收"]
    H -->|安全抓空| I["松爪撤回，清空旧定位"]
    I --> A
    H -->|持杯| A
    H -->|稳定落桌| J["完成"]
    D <-->|速度与编码器| K["H743 控制核心与 MuJoCo"]
    H <-->|夹指行程与接触| K
    K -->|故障| L["停机并锁存"]
```

[新旧方案复测](cross/summary.json) · [三维感知结果](rgbd/suite.json) · [四种方案对照](rgbd/summary.json) · [单目六场景结果](autonomy/suite.json) · [ROS 2 与 H743 接口](autonomy/README.md#控制链路) · [视频与截图](autonomy/README.md#演示中的关键时刻)

## 二维交互与固定路线配送

```mermaid
flowchart TD
    A["Pygame · 文本或语音"] --> B["模拟代理 / Claude / OpenAI"]
    B --> C["技能分发 dispatch_tool"]
    D["三维配送任务 run_episode"] --> C
    C --> E["代价地图与 A* 路线"]
    E --> F["Drive · 比例控制或 PPO"]
    F --> G["MuJoCo 差速底盘"]
    G -->|里程计与测距| F
    G -->|抵达厨房| H["模拟冲煮与 RGB 拍照"]
    H --> I{"CLIP 确认为杯子？"}
    I -->|否| J["取消取杯并记录原因"]
    I -->|是，启用机械臂| K["MoveIt 2 · KDL 与 RRTConnect"]
    K --> L["ROS 2 轨迹与 MuJoCo 双指接触"]
    L --> M["收臂运输，监测夹持与倾角"]
    M --> N["放下、松开、撤臂并验收"]
    I -->|是，轻量模式| O["库存状态模拟交接"]
```

图中三维分支需要向技能层注入底盘或机械臂对象。默认二维应用在网格中执行任务并播放路径动画。固定路线模式运行 `python -m homemate.embodied --arm` 时创建 MoveIt 规划器及带接触的物理场景。

## 模块选择与边界

| 模块 | 实现与取舍 | 源码 |
| --- | --- | --- |
| 家庭环境 | 24 × 16 网格，四个房间，门口显式可通行。二维和三维共用房间、设备及目标位置定义 | [公寓](../homemate/world/apartment.py) · [设备](../homemate/world/iot.py) |
| 任务选择 | MockLLM 和关键词分解器便于重复评测。Claude、OpenAI 和 LangGraph 可按工具反馈继续规划 | [对话](../homemate/cognition/) · [任务分解](../homemate/planning/react.py) |
| 技能层 | `dispatch_tool` 统一接收工具参数。`Skills` 先确认设备可达，机械臂动作抛错时保留失败状态 | [分发](../homemate/cognition/tools.py) · [技能](../homemate/action/skills.py) |
| 环境探索 | 维护主人所在房间的概率，支持覆盖、前沿探索、多设备路线选择和移动目标跟踪。使用简化网格传感器 | [机器人控制](../homemate/robot/) |
| 全局规划 | 代价地图 A* 在已知拓扑中规划可走路线，保留拐点与停靠点，避免直穿墙角 | [代价地图](../homemate/planning/costmap.py) |
| 局部跟踪 | 固定比例控制器提供基线，PPO 使用相对目标信息选速度。两者共享测距、超时和停靠验收 | [Drive](../homemate/control/drive.py) · [PPO](../homemate/embodied/policy.py) |
| 视觉 | 224 × 224 RGB 输入，CLIP 匹配三条英文描述。选用量化 ONNX，推理只依赖本地 CPU | [视觉](../homemate/embodied/vision.py) · [权重文件校验](../homemate/embodied/fetch.py) |
| 机械臂 | 统一六轴顺序、关节轴向和连杆长度，生成 URDF、SRDF，降低规划和仿真之间的几何偏差 | [运动学模型](../homemate/manipulation/model.py) · [物理场景](../homemate/manipulation/scene.py) |
| 轨迹 | KDL 解逆运动学，OMPL RRTConnect 在停稳的底盘坐标系中规划。MoveIt 校验起终点及轨迹并做时间参数化 | [规划器](../homemate/manipulation/planner.py) |
| 接触验证 | 位置电机跟踪插值目标，读取双指法向力、杯子位姿和桌面支撑力。自主任务对满足条件的抓空允许一次重试，其他抓取异常停止任务 | [轨迹](../homemate/manipulation/trajectory.py) · [验收](../homemate/manipulation/servo.py) |
| 六轴控制仿真 | 将 S4R 装配合成为关节刚体，逐步计算前馈、反馈和电机电流，检验带载误差与扰动恢复 | [建模与控制](../matlab/) · [MATLAB 与 Simulink 对照](matlab/README.md) |
| 机械工程 | CadQuery 参数化实体与装配，Open CASCADE 消隐投影与布尔干涉检查，ReportLab 与 openpyxl 导出计算书及工作簿 | [Rev B 源码](../homemate/cad/revb/) · [选型依据](cad/revb/README.md) |

## 为什么分别使用 A*、PPO 和 CLIP

- **路线**由 A* 求解。PPO 只看到当前拐点的相对距离与方位误差。三个输入为截断的归一化距离、方位差除以 π、`tanh(20 × 方位差)`。后者能区分接近对齐时的小角度变化。
- **车速**由两层各 32 个单元的策略网络决定。以最大输出对应的动作执行，候选包括直行、左右原地转向和左右弧线。训练需要 PyTorch，推理加载仓库中的 [NumPy 权重](../homemate/embodied/waypoint.npz) 即可。
- **是否允许抓取**由相机帧决定。只有“杯子”得分第一且达到 0.80 才能继续。模拟咖啡机报告就绪后，图像仍可能只有苹果或空桌。模型无法由此推断任意物体的三维位置、材质或可抓取区域。
- **抓取姿态**取自已标定场景。机器人停靠后再规划手臂运动，运输时监测夹持。桌面遮挡、不同形状杯子、传感器噪声和未知地图需要独立实验。

## 底盘驱动协议

`MobileBase` 把任务代码与具体执行环境隔开。位置和距离用米，时间用秒，角度用弧度。地图每格 0.60 m，网格坐标 `(i, j)` 对应 `(0.60i, −0.60j)`。零航向朝东，正角度逆时针。

| 方法 | 驱动职责 |
| --- | --- |
| `observe()` | 返回新鲜的 `Feedback(time_s, x, y, yaw, front_m)` |
| `step(Velocity(linear, angular))` | 应用一次指令并返回下一帧测量。自主配送每次推进 50 个 1 ms 物理步，固定路线基线推进 25 个 2 ms 物理步 |
| `stop()` | 下发零速度。到达、超时、异常或中断时由 `Drive.follow` 调用 |

前进速度指令上限为 0.35 m/s，角速度指令限于 ±1.4 rad/s。前方 ±30° 扇区取 13 条射线，距底盘中心 0.30 m 内触发停车，制动仍需距离。时间戳停滞、传感器更新间隔过大、起点不符或超时都会结束行驶。到达判定要求实测位置距目标不超过 0.035 m。

安装 [底盘依赖](../requirements-control.txt) 后，可在仓库根目录运行以下程序。

```python
from homemate.control import Drive
from homemate.control.mujoco_base import MujocoBase
from homemate.planning.costmap import astar_costmap
from homemate.world.apartment import Apartment

home = Apartment()
start = home.room("living_room").center
route = astar_costmap(home, start, home.room("kitchen").center)
result = Drive(MujocoBase(home, start)).follow(route.path)
print(result.status, result.last.tile, result.error_m)
```

```bash
python -m homemate.control --trace runs/coffee.jsonl
python -m homemate.control --device lamp.bedroom
python -m homemate.control --block-door
```

第二条只停靠卧室灯。第三条在地图未标记的厨房门口加障碍，预期得到 `blocked`、最后一条零速度指令和退出码 1。有图形桌面时可添加 `--view` 查看 MuJoCo 窗口，按 Esc 退出。

## ROS 2 与外部设备

原生 ROS 2 模式在同一进程启动两个节点，话题位于独立的 `/homemate_sim_<随机标识>/` 命名空间。每条底盘指令对应 50 ms 仿真时间。里程计与测距按时间戳配对，20 Hz 是仿真频率。

| 相对话题 | 消息类型 | 用途 |
| --- | --- | --- |
| `cmd_vel` | `geometry_msgs/msg/Twist` | 控制端发送底盘速度 |
| `odom` | `nav_msgs/msg/Odometry` | 返回底盘位姿 |
| `scan` | `sensor_msgs/msg/LaserScan` | 返回测距 |
| `camera/image_raw` | `sensor_msgs/msg/Image` | 取杯前按需回传 RGB8 图像 |
| `arm/joint_trajectory` | `trajectory_msgs/msg/JointTrajectory` | 六关节轨迹。固定路线基线还通过该话题发送夹爪目标 |
| `joint_states` | `sensor_msgs/msg/JointState` | 按请求回传六轴与两指的实测位置 |

机械臂模式使用 MoveItPy 规划，MuJoCo 端控制器接收轨迹。尚未通过外部 `FollowJointTrajectory` 动作服务器驱动实机。

[rosbridge 适配器](../homemate/control/rosbridge.py) 另提供 WebSocket 接口。下面的命令只读取一组里程计和测距，不发布速度命令。

```bash
python -m homemate.control --rosbridge ws://127.0.0.1:9090
```

默认话题为 `/odom`、`/scan`、`/cmd_vel`。只有 Python 显式允许 `allow_motion=True` 才发布速度。适配器假定雷达位于底盘中心并向前对齐，消息时间戳和本地时钟相差不超过 350 ms，不执行 TF 变换。实际硬件接入前需验证坐标、足迹、独立急停、驱动端超时与实际制动距离。通信中断时最后一条停车命令可能无法抵达。

### STM32H743 三板控制接口

[HM-H743、HM-ENC4 与 HM-DRV4](../hardware/README.md) 面向 Rev B 的左右轮和双指夹爪。主机端 [rclpy 节点](../hardware/HM-H743/ros2/bridge.py) 使用相对话题名，建议运行在独立的 `/homemate_hw` 命名空间。通过 USART3 和自定义二进制帧以 50 Hz 通信。主控端以 200 Hz 读取四路正交计数，向 HM-DRV4 输出 PWM、方向及共用使能。

[HM-DRV4](../hardware/HM-DRV4/README.md) 将左右轮和两根夹指分别接到 24 V、12 V 母线。主控通过 J4 读取供电与运行许可，两路都有效时才允许使能。任一驱动器报错或过载比较器动作，板上逻辑撤销运行许可。外接常闭急停回路物理切断两只继电器线圈的电源。恢复供电和运行许可需人工操作，ROS 服务只能复位主控状态。驱动板 J10 引出滤波电流信号，现有 UART 协议不发送逐轴电流。

| 主机接口 | 与配送仿真的衔接 |
| --- | --- |
| `cmd_vel`、`odom` | 消息类型与底盘仿真一致。里程计由轮编码器积分，未融合测距、IMU 或外部定位 |
| `gripper/gap_mm`、`gripper/measured_mm` | 自主配送使用相同的毫米开度接口。固定路线实验单独使用关节轨迹 |
| `h743/status`、`h743/arm`、`h743/home`、`h743/stop`、`h743/reset` | 状态上报与显式操作分开。服务应答仅确认请求已安排，最终状态以反馈帧为准 |

现有演示不会自动连接硬件。主控没有发布 `scan` 或图像，也没有提供六轴轨迹接口。已完成的[虚拟串口联调](../hardware/HM-H743/validation/README.md)验证了 ROS 消息、帧收发与控制状态机。接入真实底盘前仍需独立验证驱动器、传感器、急停和制动距离。

## 机械版与物理仿真如何对应

| 属性 | MuJoCo 配送实验 | CAD Rev B |
| --- | --- | --- |
| 用途 | 验证导航、轨迹和接触 | 评审装配、接口、支承与公差 |
| 共用几何 | 肩高 394 mm，大臂 340 mm，前臂 320 mm，工具偏移 152 mm | 沿用上述轴距与工具参数 |
| 杯子 | 160 g 自由刚体，液面为显示效果 | 杯体 160 g 加 240 g 内容物，用于载荷计算 |
| 抓取机构 | 双指直线位置执行器及简化碰撞体 | 两套微电机、丝杠与导杆，预计从 126 mm 合到 84 mm 需 6.31 s |
| 承载与运动 | 仿真肩轴上限 32 N·m，使用重力补偿 | 近水平伸臂选型约 36.69 N·m，质量与惯量按装配重新计算 |

Rev B 中采购伺服按外形、轴承接口和法兰表达。机械设计中发现腕部内折自碰，CAD 生成器和 MATLAB 机械模型使用 J5 的评审范围，原配送实验保留各自的规划与执行限位。见[样机限制及原厂目录](cad/revb/README.md#样机限制)。

## 六轴闭环仿真如何交换状态

[MATLAB 参数导出](../matlab/export_cad.py)用 S4R 肩座替换基线件，分别合成六组运动件和一个负载。参考轨迹给出角度、速度和加速度。位置与速度反馈经逆动力学转换为六轴力矩指令，电流环再把指令转换成周期平均力矩。[Simulink](matlab/Simulink.png) 中，刚体、速度积分和电机状态由三组离散延迟保存。

[ROS Toolbox](../matlab/hm_ros.m) 在本地域 72 用两条话题交换本步力矩指令和下一步状态。独立的 [Jazzy 复算](../matlab/jazzy.py)在域 73 把电流环放在控制器侧，发送的是电流环后的输出力矩。两边都以序号匹配响应。它们与配送程序的 MoveIt 规划、底盘速度话题和实机动作接口分开运行。5 ms 是仿真步长，消息往返可能超过这个时间。

## 结构分析如何复用 CAD 模型

[分析模块](../homemate/fea/)读取 Rev B 实体、关节姿态和装配质量。它将下游重力变换到各零件局部坐标，在安装孔壁上分配合力与合矩，夹指另用胶垫面载荷。Gmsh 网格进入 scikit-fem，稀疏刚度矩阵只需分解一次即可求解同一约束下的多个姿态。CalculiX 读取相同的节点力与边界条件独立复算。

[有限元报告](fea/README.md)给出的位移相对每个零件的支承点。当前 MuJoCo 和 MoveIt 仍采用刚体模型，未把局部挠度反馈给运动规划器。

## 扩展项目

| 目标 | 建议入口 |
| --- | --- |
| 新增工具 | 在 [skills.py](../homemate/action/skills.py) 实现方法，向 [tools.py](../homemate/cognition/tools.py) 增加定义和分发分支。MCP 复用同一套定义 |
| 新增设备 | 继承 [IoTDevice](../homemate/world/iot.py)，在 `IoTNetwork.default()` 注册动作和状态，补齐 UI 及测试 |
| 新增离线任务 | 扩展 [关键词任务分解](../homemate/planning/react.py) 和对应执行器 |
| 新增评测 | 在 [scenarios.py](../homemate/eval/scenarios.py) 组合 [criteria.py](../homemate/eval/criteria.py) 中的规则，更新覆盖测试 |
| 调整记忆 | 维护 [记录格式](../homemate/memory/store.py) 的向后兼容性，并同步更新 [可检索文本](../homemate/memory/retrieval.py) |
| 更换底盘或夹爪 | 实现 [MobileBase](../homemate/control/drive.py) 或 [CupHandler](../homemate/manipulation/__init__.py)，通过反馈测试后接入 `Skills` |
