# HomeMate 六轴机械臂的 MATLAB 与 Simulink 仿真

[回到首页](../../README.md) · [五页中文报告](HomeMate-MATLAB.pdf) · [观看 10.8 秒回放](HomeMate-MPC.mp4?raw=true) · [下载完整演示包](HomeMate-demo.zip?raw=true) · [原始曲线](traces.zip?raw=true) · [源码与参数](../../matlab/) · [复现方法](#复现方法)

**如果能估计负载，建议先校准动力学前馈，再用 LQR 做样机台架的第一组对照。** 在本次匹配负载的三个工况下，LQR 的末端位置均方根误差和峰值都最低。若前馈固定在 200 g，手中实际有 400 g，PID 的全程均方根误差更小，LQR 受扰时的最大偏差更小。控制器的排名依赖负载估计、扰动方向和控制目标。

[![S4R 装配体在 4.65 秒时的姿态、关节角、力矩和末端误差](tracking.png)](HomeMate-MPC.mp4?raw=true)

上图和视频按 MATLAB 记录的 400 g MPC 关节角逐帧驱动 248 个 CAD 实体，绿色曲线为实际仿真轨迹，橙色时间段为肩轴扰动。若网页无法播放，可下载 MP4 后打开，或直接查看下方静态曲线。

本实验固定底盘和夹爪开度，把负载刚性连接在腕部，用来比较跟踪控制。机械版的质量、质心和惯量来自 [Rev B 总装](../cad/revb/README.md)和 [S4R 肩座](../shoulder/README.md)。需要确认夹紧、打滑、释放和桌面支撑时，请看独立的 [MuJoCo 自由杯接触实验](../manipulation/README.md)。

## 七项功能和验收结果

| 项目 | 实现和检查 | 结果 |
| --- | --- | --- |
| 1. 六轴正逆运动学 | [标准 DH 正解](../../matlab/hm_fk.m)与[带限位的阻尼最小二乘逆解](../../matlab/hm_ik.m) | [4 个 CAD 姿态](checks.csv)均通过，最大逆解位置残差 0.000084 mm，2 m 外的目标返回失败 |
| 2. 工作空间与奇异性 | [Halton 采样和雅可比奇异值](../../matlab/hm_workspace.m) | 16,384 个样本，另扫描 602 个腕部角度，J5 为 −90° 时出现奇异位形 |
| 3. 六轴力矩、速度与加速度 | [刚体动力学](../../matlab/hm_dynamics.m)与[五次多项式轨迹](../../matlab/hm_reference.m) | 400 g 参考轨迹的肩轴峰值力矩 28.196 N·m，六轴中最高速度 0.547 rad/s、最高加速度 0.468 rad/s² |
| 4. 电机三环伺服 | [位置 P 和速度 PI](../../matlab/hm_control.m)、[电流 PI 与绕组 RL](../../matlab/hm_drive.m) | 外环 200 Hz，电流环 2 kHz。400 g PID 肩轴峰值电流 5.418 A |
| 5. PID、LQR、MPC | [离散控制器设计](../../matlab/hm_design.m)与[同参数闭环试验](../../matlab/hm_study.m) | [9 组主试验](metrics.csv)，每组 2,161 个采样点。400 g MPC 有 53 个采样点需要约束求解 |
| 6. 负载对跟踪误差的影响 | [匹配实际负载的配对试验](../../matlab/hm_matched.m) | [另 9 组试验](matched.csv)改变前馈使用的质量，空载 PID 全程误差从 8.328 降至 2.353 mm |
| 7. MATLAB 与 ROS 2 联合仿真 | [ROS Toolbox 双节点闭环](../../matlab/hm_ros.m)和[独立的 Jazzy 与 MuJoCo 检验](../../matlab/jazzy.py) | 各完成 2,160 次命令与反馈交换，逐步检查序号和状态 |

## 受扰时哪种控制器更稳

末端位置误差取工具中心点（TCP）与参考位置的三维欧氏距离。全程均方根误差（RMS）为 2,161 个距离的平方均值开根号。峰值取全程最大距离。下表使用相同的取样时刻、轨迹、驱动限幅和外力矩，单位均为 **mm**，各栏按 **RMS / 峰值** 排列。

| 控制器的前馈负载 | 实际负载 | PID | LQR | MPC |
| --- | ---: | ---: | ---: | ---: |
| 固定 200 g | 0 g | 8.328 / 26.765 | 8.397 / 26.848 | 8.495 / 27.530 |
| 固定 200 g | 160 g | 2.513 / 16.913 | 2.355 / 16.019 | 2.457 / 16.542 |
| 固定 200 g | 400 g | 1.157 / 8.789 | 1.351 / 6.712 | 1.513 / 7.140 |
| 随实际负载更新 | 0 g | 2.353 / 16.125 | 2.148 / 15.018 | 2.243 / 15.535 |
| 随实际负载更新 | 160 g | 2.212 / 15.330 | 2.010 / 14.223 | 2.103 / 14.739 |
| 随实际负载更新 | 400 g | 2.024 / 14.240 | 1.825 / 13.139 | 1.915 / 13.637 |

![固定与匹配前馈下九组负载和控制器的误差对比](comparison.png)

**空载为何更难跟踪？** 控制器按 200 g 准备了重力和惯性补偿。完全空载时，这一补偿过大。受扰后，空载 PID 的 J4 最大角度偏差达到 9.57°。改用空载模型并保持其他控制参数不变，J4 最大偏差降至 0.17°，末端 RMS 下降 71.7%。这组对照说明，比较控制器前应先控制好负载估计误差。

**为什么 400 g 匹配后的 RMS 反而增大？** 扰动前，匹配负载将 PID、LQR、MPC 的最大位置误差分别从 0.549、0.922、1.057 mm 降到 0.006、0.006、0.007 mm。4.45 s 至 4.70 s 期间，肩轴受到 −5.5 N·m 的额外力矩。按参考轨迹计算，200 g 模型比 400 g 模型在 J2 上平均少提供约 1.00 N·m 的负向补偿，偏差恰好与外扰方向相反。再加上反馈和加速度限幅，固定前馈的峰值低于匹配前馈的峰值。这个现象不能推广到其他扰动方向。

![400 g 时三种控制器的全程误差与扰动恢复曲线](pulse.png)

固定前馈的 400 g 工况中，LQR 的峰值比 PID 低 23.6%，PID 的全程 RMS 比 LQR 低 14.3%。MPC 能在预测窗口内显式处理加速度边界，本次增益和时域下没有取得最低误差。若要选择上机方案，还应补测正反向冲击、编码器噪声、摩擦、通信延迟和每周期求解时间。以上为确定性仿真，未计算统计置信区间。

## 从机械图纸建立运动学模型

[导出脚本](../../matlab/export_cad.py)将装配按关节分组，用平行轴定理合成质量、质心和惯性张量。夹爪开度固定为 84 mm。以地面为零高，肩轴高度为底盘原点 70 mm 加上 CAD 偏移 324 mm。变量角均取弧度。下表使用标准 DH 顺序 `Rz(q + θ₀) Tz(d) Tx(a) Rx(α)`。

| 关节 | a / m | α | d / m | θ₀ |
| --- | ---: | ---: | ---: | ---: |
| J1 | 0 | −π/2 | 0.394 | 0 |
| J2 | 0.340 | 0 | 0 | 0 |
| J3 | 0 | π/2 | 0 | π/2 |
| J4 | 0 | −π/2 | 0.320 | 0 |
| J5 | 0 | π/2 | 0 | −π/2 |
| J6 | 0 | 0 | −0.152 | 0 |

[校核程序](../../matlab/hm_checks.m)用收纳、持杯、近水平伸臂和倾斜四个位姿与 CAD 比对，并用中心差分检查雅可比矩阵。逆解从各关节偏离目标 ±0.03 rad 的初值开始，收敛误差仅反映这四个局部数值解。样机的绝对定位精度还受加工、装配和标定影响。

![半径与高度散点图和 J5 俯仰角对应的最小奇异值曲线](workspace.png)

采样服从[关节限位](../../matlab/parameters/drives.csv)。雅可比平移部分除以 0.66 m 后计算最大和最小奇异值之比的倒数。2,529 个样本低于 0.01，占 15.4%。阈值只用于本次筛查。图中包含 1,538 个地面以下的样本，未扣除自碰撞和障碍物。实际规划仍需用 MoveIt 2 做场景碰撞检查。

## 从轨迹计算关节力矩

三段五次多项式各持续 3.6 s，段间速度与加速度均回到零。起点和第一个中间点取自收纳与持杯姿态，后两点让腕部三轴参与运动。参考力矩由 `M(q) q̈ + b(q,q̇) + B q̇` 计算。质量矩阵包含折算到输出轴的转子惯量，偏置项包含重力、离心力和科里奥利力。[连杆和负载参数](../../matlab/parameters/bodies.csv)的长度单位为 m，惯量单位为 kg·m²。不同负载保持质心与形状不变，按质量比例缩放惯量。

![六轴参考力矩、速度和加速度曲线](dynamics.png)

| 400 g 参考运动的绝对峰值 | J1 | J2 | J3 | J4 | J5 | J6 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 力矩 / N·m | 0.295 | 28.196 | 9.484 | 0.964 | 0.144 | 0.021 |
| 速度 / rad/s | 0.294 | 0.499 | 0.529 | 0.443 | 0.352 | 0.547 |
| 加速度 / rad/s² | 0.251 | 0.427 | 0.453 | 0.379 | 0.301 | 0.468 |

参考轨迹、闭环驱动与选型计算使用不同条件。400 g MPC 实际施加的 J2 周期平均力矩峰值为 **28.203 N·m**。另取[机械选型姿态](../../matlab/parameters/poses.csv)中的近水平伸臂，J2 静态重力矩为 **30.220 N·m**。按单轴 1 rad/s² 加速、再留 10% 余量，选型需求为 **36.690 N·m**。本次短轨迹不能替代持续负载、温升或寿命试验。

## 三环伺服与 Simulink

![由 Simulink 导出的 HomeMateServo 模型，显示控制、电机、刚体动力学和三组状态反馈](Simulink.png)

[模型](HomeMateServo.slx?raw=true)用 [Level-2 MATLAB S-Function](../../matlab/hm_block.m)连接控制器、电机与六轴刚体模型。三组 Unit Delay 分别保存速度积分、电机状态和关节状态。模型工作区内置轨迹和参数，默认选用 400 g 与 MPC。模型依赖仓库的 `matlab` 目录。每个主步长 5 ms，按该步的平均电机力矩计算刚体加速度，再以步内恒加速度更新速度和位置。

| 环节 | 参数与做法 |
| --- | --- |
| 共同前馈 | 参考轨迹的质量矩阵、偏置力矩与黏性项。姿态、速度用仿真反馈。控制器只读取运动参考，不读取未来扰动 |
| 串级 PID | 位置 P 增益 9，速度 PI 增益 23、38，限幅时抑制积分饱和 |
| LQR | 误差采用离散双积分器，迭代求解离散代数 Riccati 方程。状态权重 `diag(300², 16²)`，输入权重 1 |
| MPC | 使用同一阶段代价，预测 24 步即 120 ms，优化各轴加速度修正量。用加速投影梯度法解箱约束二次规划，只施加第一步 |
| 驱动边界 | 各轴加速度指令限于 ±1.6 rad/s²。仿真后检查关节限位和 1.6 rad/s 的速度上界。速度与实际加速度会受扰动影响 |
| 电机模型 | 平均化的单轴 RL 等效电路，电流 PI 含反电动势前馈与限幅抗饱和。每个外环周期运行 10 个电流子步 |

![400 g PID 肩轴在受到扰动时的位置、速度、电流和末端误差](servo.png)

**需要标定的参数。** 输出轴等效力矩常数由堵转力矩除以对应电流估计，在 SI 制下反电动势常数取同一数值。电流指令取峰值电流和峰值力矩换算电流中较小者。[参数文件](../../matlab/hm_params.m)假设电压限幅 ±48 V、电流环带宽 800 rad/s，J1 至 J6 的电阻为 [1.1, 0.55, 0.55, 1.2, 1.2, 1.8] Ω，电感为 [4, 3, 3, 4, 4, 5] mH，黏性系数为 [0.08, 0.16, 0.12, 0.03, 0.03, 0.02] N·m·s/rad。尚未引入开关波形、齿隙和热保护。表中 `copper_J` 用外环采样电流计算等效铜耗，仅作模型内比较。

## 联合仿真与交叉检查

[原生运行记录](https://github.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/actions/runs/49610123807)使用 MATLAB R2025b、Simulink 25.2 和 ROS Toolbox 25.2。[工作流](../../.github/workflows/matlab.yml)在主分支的 MATLAB 源码或参数变化后自动运行，也可在 GitHub Actions 中手动启动。

- **MATLAB 与 Simulink** 使用同一组函数和参数。对 9 组主试验分别检查 43 个通道，每通道 2,161 点，[最大绝对差](simulink.csv)为  0。这项检查覆盖接线、时序、积分记忆与数值输出。
- **ROS Toolbox** 在域 72 建立控制器和被控对象节点。每步先向 `/homemate/lab/torque` 发送序号与 6 个关节力矩指令，再从 `/homemate/lab/feedback` 读取序号、6 个关节角和 6 个角速度。双方使用 `std_msgs/Float64MultiArray`。400 g MPC 的 2,160 个反馈状态与直接仿真的最大差为  0。
- **独立的 ROS 2 Jazzy 路径** 使用域 73 的两个本地 `rclpy` 节点。GNU Octave 计算电流环后的六轴力矩，MuJoCo 求正动力学，再用相同步长推进状态。2,160 步关节角最大差为  5.05×10⁻¹² rad，角速度最大差为  3.10×10⁻¹² rad/s。两条路径均以收到反馈为下一步的起点，仿真步长不代表实时时限。
- **MuJoCo 3.17.0** 用[独立建立的刚体模型](../../matlab/crosscheck.py)计算三组逆动力学，再逐步重算九组闭环正动力学。[最大力矩差](mujoco.csv)为 1.48×10⁻¹⁰ N·m。两边共用 CAD 参数，能检验求解实现的一致性，参数准确度仍需实测。
- **GNU Octave 10.3.0** 独立执行相同的 `.m` 数值计算，逐文件比较[20 份数值结果](octave.csv)。它不参与原生 Simulink 模型执行。

### 如何读取数据

[下载原始数据](traces.zip?raw=true)后可用表格软件打开 CSV。负载后缀 `_1`、`_2`、`_3` 分别代表 0、160、400 g。汇总表的 `method` 编号 1、2、3 分别代表 PID、LQR、MPC。

| 文件 | 含义 |
| --- | --- |
| `inverse_*.csv` | 参考时间、角度、角速度、角加速度与逆动力学力矩 |
| `PID_*.csv`、`LQR_*.csv`、`MPC_*.csv` | 时间、43 个闭环通道、末端坐标和位置误差。43 个通道依次为六轴角度、角速度、周期平均力矩、电流指令、周期末电流、周期末电压、速度参考及一个 MPC 约束标志 |
| `matched_errors_*.csv` | 配对试验中三种控制器的逐时刻 TCP 误差，单位 mm |
| `workspace.csv`、`singularity.csv` | 关节空间样本、工具坐标、最小奇异值与逆条件数 |
| `ros2.csv`、`jazzy.csv` | 序号、仿真时间、往返耗时和状态偏差。两条路径的计时起止点不同，不能直接比较通信性能 |
| `octave/` | 复算引擎版本、两张汇总表和逐文件差异 |

## 复现方法

**仅检查发布数据**时，在仓库根目录运行下面的命令。只需 Python 3 标准库。脚本独立计算末端位置和误差，复核指标与两条 ROS 2 序列，并检查 SLX 内的模型结构。

```bash
python docs/matlab/verify.py
```

**最快的演示方式**是[下载完整演示包](HomeMate-demo.zip?raw=true)并完整解压，在 MATLAB R2025b 中打开 [HomeMateDemo.m](HomeMateDemo.m) 后点击运行。需要 Simulink，演示无需 ROS Toolbox。程序载入 SLX，在 400 g 与 MPC 条件下重新仿真，并和随包的实际曲线逐点核对。桌面环境会打开模型与关节曲线。没有 MATLAB 也可以查看包内的 MP4、PDF 和模型图。

[独立解压运行检查](https://github.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/actions/runs/49611463713)已在新的 MATLAB 会话中通过。将演示包解压到仓库外，使用随包源码运行模型，43 个通道与随包 CSV 的最大绝对差为 4.999×10⁻¹¹。CSV 写出时保留 12 位有效数字，前文的原生通道对比直接使用内存中的双精度值。

**在仓库中打开原生模型**时，在 MATLAB 中将当前文件夹切换到仓库根目录，使用 R2025b 和 Simulink。请保留整个 `matlab` 源码目录，单独下载 SLX 文件无法找到 `hm_block`。

```matlab
addpath(fullfile(pwd,'matlab'))
open_system(fullfile(pwd,'docs','matlab','HomeMateServo.slx'))
result = sim('HomeMateServo');
size(result.jointLog)
```

要单独切换控制器或负载，可在打开的模型中修改工作区参数。下例将前馈保持在 200 g，改用 160 g 实际负载和 PID。无需保存更改。

```matlab
ws = get_param('HomeMateServo','ModelWorkspace');
cfg = getVariable(ws,'cfg');
cfg.method = 1;
cfg.actualLoad = 0.16;
assignin(ws,'cfg',cfg)
pidResult = sim('HomeMateServo');
```

**完整复算**还需要 ROS Toolbox。先关闭已打开的 HomeMateServo 模型，在空闲的本地 ROS 域中运行。输出写入 `runs/matlab`，同名结果会覆盖。生成模型图需要图形显示环境，GitHub 工作流使用虚拟显示器。

```matlab
addpath(fullfile(pwd,'matlab'))
setenv('ROS_LOCALHOST_ONLY','1')
hm_native(fullfile('runs','matlab'))
```

只做 18 组数值试验时，可在基础 MATLAB 或 GNU Octave 中运行下列代码，无需 Simulink、ROS Toolbox、Control System Toolbox 或 MPC Toolbox。

```matlab
addpath('matlab')
hm_study('runs/octave')
hm_matched('runs/octave')
```

**交叉检查、绘图与打包**为可选步骤。下面的 `runs/moveit` 使用[现有 Jazzy 环境](../manipulation/README.md#运行)，无需下载视觉权重。制作图表和动画使用安装了 [requirements-fea.txt](../../requirements-fea.txt) 的 Python 3.12 环境，另需 Noto Sans CJK、EGL 与 FFmpeg。将原生输出放在 `runs/matlab`，Octave 输出放在 `runs/octave`，并将 `octave-cli` 加入 PATH。

```bash
runs/moveit/bin/python matlab/crosscheck.py runs/matlab --out runs/matlab/mujoco.csv
runs/moveit/bin/python -m matlab.jazzy runs/matlab
python -m matlab.plots runs/matlab runs/review
python -m matlab.movie runs/matlab runs/review
python -m matlab.publish runs/matlab runs/octave runs/review
python -m matlab.kit runs/matlab runs/review
```

若更新装配，在 CAD 与有限元依赖环境运行 `python -m matlab.export_cad`，重新生成 `matlab/parameters` 下的三张输入表。几何变化涉及关节轴线或工具偏移时，同时更新 DH 表、独立模型和核查脚本的几何常数。
