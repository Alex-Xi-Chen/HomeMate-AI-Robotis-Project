# HomeMate｜移动机械臂结构设计、运动控制与 PCB 开发

[GitHub 项目](https://github.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project) · [六轴控制仿真](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/matlab/HomeMate-MPC.mp4) · [算法版](resume-embodied-ai.md) · [综合版](resume.md)

## 简历项目经历

**技术栈**　CadQuery、FreeCAD、Gmsh、CalculiX、MATLAB/Simulink、KiCad、STM32H743、C、ROS 2

面向 400 g 设计载荷，完成六轴机械臂、差速底盘和双指夹爪的机械与电控设计。将 CAD 装配体的质量、重心和惯量用于六轴伺服仿真，将底盘与夹爪固件接入虚拟电机模型，验证闭环控制效果。

- **机械设计与选型**　用 CadQuery 参数化建模，在 FreeCAD 中复核装配。依据关节载荷选配伺服电机、减速器、轴承及紧固件，校核轴承座尺寸链与配合公差，输出 STEP 总装、**6 张接口图**、BOM 和首件检验表。
- **有限元与结构优化**　用 Gmsh 划分网格，以 CalculiX 复核线性结果。考虑 18 颗螺栓预紧与法兰摩擦接触，增设双侧圆角加强筋。肩座增重 **4.68%**，近水平伸臂时肩轴中心仿真位移降低 **89.7%**。
- **疲劳评估**　对收纳与伸臂循环进行 Goodman 平均应力修正和 Miner 累积损伤分析。优化后最大修正应力幅从 **30.82 MPa 降至 18.83 MPa**，并将螺钉头下的局部承压列为样机验证重点。
- **六轴控制仿真**　在 MATLAB/Simulink 建立逆动力学与三环伺服模型，对比 PID、LQR 与受约束 MPC。400 g 负载、前馈匹配且肩轴受扰时，LQR 末端位置均方根误差最低，为 **1.825 mm**。
- **PCB 设计与保护**　用 KiCad 设计 STM32H743 主控板、编码器板和四路驱动板，为 24 V 底盘与 12 V 夹爪集成电流检测、过流保护与独立急停。**三块 PCB 均通过 ERC 和 DRC**，另完成 12 种联锁故障注入仿真。
- **嵌入式闭环控制**　用 C 实现轮速前馈与 PI 反馈、双指交叉耦合同步控制，经虚拟串口与 ROS 2 联调。标称工况软件在环测试中，直行速度均方根误差降低 **59.1%**，**60 组**参数对照中双指最大行程差均减小。

## 精简版

完成六轴移动机械臂参数化设计与传动选型，基于预紧、非线性接触和疲劳分析优化肩座。在 400 g 负载、近水平伸臂工况下，肩轴中心仿真位移降低 89.7%。基于装配体惯量建立 MATLAB/Simulink 三环伺服模型，对比 PID、LQR 与 MPC。用 KiCad 设计主控、编码器及驱动三块 PCB，完成 STM32H743 固件与 ROS 2 软件在环联调，标称直行速度均方根误差降低 59.1%。

## 工程依据

结构和控制指标来自仿真。PCB 已完成设计与规则检查，尚未打样、上电或完成整机实测。

| 环节 | 设计条件与验证范围 |
| --- | --- |
| [机械选型与图纸](cad/revb/README.md) · [线性校核](fea/README.md) | 对 7 个承力件做有限元分析，使用 CalculiX 独立复核代表工况。Rev B 图纸对应原设计，圆角双筋肩座为后续优化件。 |
| [肩座与疲劳分析](shoulder/README.md) · [结构对照数据](shoulder/comparison.csv) | 采用相同的 2.52 mm 目标网格与 144 个接触分区，肩轴中心位移由 0.21504 mm 降至 0.02205 mm。该指标反映肩座与接口变形。疲劳分析基于假设载荷谱，寿命仍需台架验证。 |
| [六轴联合仿真](matlab/README.md) · [负载对照](matlab/matched.csv) | 在 400 g 匹配前馈、相同轨迹与扰动下，PID、LQR、MPC 的末端位置均方根误差分别为 2.024、1.825、1.915 mm。负载估计变化会影响排序。 |
| [三板设计](../hardware/README.md) · [保护仿真](../hardware/HM-DRV4/validation/README.md) · [闭环验证](../hardware/HM-H743/validation/README.md) | 四路驱动分别控制两轮和两指。以仅前馈为基线，加入 PI 反馈后，直行速度均方根误差由 39.55 mm/s 降至 16.16 mm/s。驱动板保护电路尚需实物验证。 |
