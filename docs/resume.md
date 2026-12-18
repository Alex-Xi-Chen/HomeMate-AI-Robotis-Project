# HomeMate｜具身智能家庭服务机器人软硬件协同设计

[GitHub 项目](https://github.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project) · [66 秒仿真演示](https://raw.githubusercontent.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/main/docs/media/HomeMate-Calibrated.mp4)

**按岗位查看**　[具身智能算法](resume-embodied-ai.md) · [机械设计与机电控制](resume-mechatronics.md)

## 项目经历

**核心工具**　Python、C/C++、PyTorch、ROS 2、MuJoCo、MoveIt 2、CadQuery、Gmsh、CalculiX、MATLAB/Simulink、KiCad、STM32H743

面向家庭取杯与配送任务，设计六轴移动机械臂及配套控制电路。基于 ROS 2 和 MuJoCo 搭建仿真系统，通过 LangGraph 编排六个智能体，实现自主寻物、动态避障、抓取重试与放置。

- **多模态感知**　用 Open3D 分割 RGB-D 点云，将局部点群投影到图像块，通过双向交叉注意力融合 CLIP 图像特征与 PointNet++ 几何特征。按物体几何分组划分数据，独立测试集四分类准确率达 **99.58%（239/240）**。
- **模仿学习与抓取优化**　用 MoveIt 2 生成示教，筛选 76 条有效轨迹，基于 PyTorch 训练 SmolVLA 动作头和 Diffusion Policy。针对台面后沿取杯失败，结合底盘微调、第二视角复核与腕心直线插值，将配对仿真的抓取成功率从 **90%（18/20）提升至 100%（20/20）**。
- **智能技能调度**　用 Llama 3.2-3B 对同一场景进行正反双问评分，根据历史动作耗时与夹指峰值力拟合两种抓取策略的选择阈值。预计算 72 种任务与场景摘要的模型分数，保留在线感知和动作生成，并发推理中位耗时从 **6.13 秒降至 3.43 秒，降低 44.1%**。
- **机械设计与有限元分析**　用 CadQuery 完成机械臂参数化建模、传动选型与公差设计。结合螺栓预紧、非线性接触及疲劳分析，将肩座改为圆角双筋结构。在 400 g 负载、近水平伸臂工况下，肩座增重 4.68%，肩轴中心仿真位移降低 **89.7%**。
- **运动控制与联合仿真**　将 CAD 装配体的质量、重心和惯量参数用于 MATLAB/Simulink 逆动力学与三环伺服建模，对比 PID、LQR 和受约束 MPC。在 400 g 负载、前馈匹配及肩轴受扰工况下，LQR 的末端轨迹均方根误差最低，为 **1.825 mm**。
- **PCB 与嵌入式控制**　用 KiCad 设计 STM32H743 主控板、四路编码器接口板和四路电机驱动板，集成电流检测、过流保护与独立急停电路。用 C 实现轮速前馈与 PI 反馈、双指同步控制，通过虚拟串口与 ROS 2 联调。标称工况软件在环测试中，直行速度均方根误差降低 **59.1%**。

## 实验依据与验证范围

整机结果来自 MuJoCo 仿真，STM32H743 控制核心在主机上以软件在环方式运行。三块 PCB 均通过 KiCad 电气规则检查（ERC）和布线规则检查（DRC），尚未打样、上电或完成实机联调。

| 项目 | 对照条件与结果 | 技术记录 |
| --- | --- | --- |
| 视觉识别 | 1,320 对样本按几何分组，训练、验证、测试各 840、240、240 对。99.58% 衡量四分类准确率。固定运动轨迹后，自注意力和交叉注意力两组的抓稳率均为 71/80。 | [感知与消融实验](ablation/README.md) |
| 抓取与配送 | 有效示教中 61 条用于训练、15 条用于验证。后沿抓取对照覆盖 12 个布局、24 项任务，其中 20 项有白杯，另 4 项考察正确拒抓。 | [示教训练](imitation/README.md) · [后沿取杯对照](adaptive/README.md) |
| 推理性能 | 预热后以 3 个进程处理每批 6 个请求，三组共 216 次计时。计入排队、传输、感知和动作生成，排除离线预计算与物理运动。 | [并发对照](calibrated/README.md) · [逐请求计时](calibrated/timing.csv) |
| 结构设计 | 用 CalculiX 独立复核线弹性基线。肩座优化另用 Gmsh 划分网格、CHOLMOD 做静力凝聚，在相同预紧与接触模型下比较，肩轴中心位移从 0.21504 mm 降至 0.02205 mm。 | [机械选型](cad/revb/README.md) · [有限元基线](fea/README.md) · [肩座优化](shoulder/README.md) |
| 六轴控制 | 同一轨迹与扰动下，PID、LQR、MPC 的末端位置均方根误差分别为 2.024、1.825、1.915 mm。 | [MATLAB 与 Simulink 对照](matlab/README.md) |
| 底盘与夹爪 | 相比仅用速度前馈，增加 PI 反馈后，直行速度均方根误差从 39.55 mm/s 降至 16.16 mm/s。另在 60 组参数对照中验证双指同步控制，行程偏差均减小。 | [三板设计](../hardware/README.md) · [控制器验证](../hardware/HM-H743/validation/README.md) |
