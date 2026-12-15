# HomeMate 六轴机械臂配送

机械臂在厨房夹起杯子，保持夹持状态随底盘返回客厅，再把杯子放在主人旁边的桌面圆标上。整个任务在同一个 MuJoCo 物理场景中完成。咖啡杯有独立的自由关节和重力，搬运依靠两个夹指与杯壁之间的接触和摩擦。

| 抬离厨房台面 | 放在客厅桌面后松爪 |
| --- | --- |
| ![抬升时两侧受力，桌面支撑力为零](lift.jpg) | ![松开后夹持力为零，由桌面支撑杯子](release.jpg) |

[观看完整视频](../media/HomeMate-arm.mp4?raw=true) · [分步截图与接触力曲线](../results/README.md) · [下载四组原始记录](episodes.zip?raw=true)

## 运行

已有下述 MoveIt 环境与视觉权重时，在仓库根目录直接执行以下命令。

```bash
runs/moveit/bin/python -m homemate.embodied --arm --scene all
```

重建环境时，在 Linux 上使用 Micromamba 安装 ROS 2 Jazzy、MoveIt 2、KDL 和 OMPL。测试环境采用 Python 3.12、MoveIt 2.12.4 和 MuJoCo 3.17.0。无显示器的 Linux 主机需要 EGL 支持，例如 Mesa。

```bash
micromamba create -y -p "$PWD/runs/moveit" -f environment-moveit.yml
micromamba run -p "$PWD/runs/moveit" python -m pip install -r requirements-embodied.txt pytest
micromamba run -p "$PWD/runs/moveit" python -m homemate.embodied.fetch
micromamba run -p "$PWD/runs/moveit" python -m homemate.embodied --arm --scene all
```

`fetch` 校验本地 `runs/clip/` 中的模型和分词器，缺失或损坏时会从 Hugging Face 下载约 156 MB。训练好的 PPO 策略已随源码提供。无需 API 密钥。

- 单独运行正常配送用 `python -m homemate.embodied --arm`。使用已激活的 MoveIt 环境。
- `--scene apple` 和 `--scene empty` 应在视觉检查时取消取杯，`--scene blocked` 应在厨房门口停车。这三个单独运行的任务未达成交付目标，退出码为 1。批量测试 `--scene all` 会按各自预期检查，四个场景都符合时返回 0。
- `--policy classic` 可以切换为比例控制底盘。两种底盘控制方式共用同一机械臂任务。省略 `--arm` 时使用[原有轻量模式](../embodied/README.md)，只通过库存模拟交接。
- `--out runs/trial01` 为这次运行指定独立目录。默认输出到 `runs/physical/`，同名场景会覆盖先前记录。默认场景运行约 72 秒仿真时间，实际计算时间依赖机器性能。

## 如何核对抓取和放置

本次示例的[运行结果](delivery.json)和[九段机械臂轨迹](plans.json)可直接查看。下表取自一轮 PPO 配送，展示仿真记录。由于 OMPL 采样和物理接触数值差异，重复运行的数据可能略有变化。

| 检查项 | 这次运行的测量值 |
| --- | --- |
| 抬升结束时杯底离厨房台面高度 | 13.92 cm |
| 运输阶段两指中最小的法向力 | 12.36 N |
| 运输阶段杯身最大倾角 | 0.54° |
| 撤臂后目标桌面对杯子的支撑力 | 1.57 N |
| 杯底中心相对圆标的水平误差 | 0.13 mm |
| 机械臂和夹爪的轨迹消息 | 9 段六轴轨迹，2 次夹爪开合 |

1. **底盘与相机。** A* 在已知公寓地图上规划路线，PPO 根据位姿反馈控制底盘。停稳后，CLIP 比较杯子、苹果、空台面三条描述与 RGB 图像的匹配程度。只有杯子排名第一且相对得分至少 80% 才进入机械臂流程。取放点使用标定好的场景坐标。
2. **六轴运动规划。** [模型定义](../../homemate/manipulation/model.py)同时为 MuJoCo 和 MoveIt 生成关节顺序、连杆尺寸、转轴和限位。[URDF](homemate.urdf) 中夹爪采用保守包围盒，[SRDF](homemate.srdf) 指定六轴规划组。KDL 计算末端位姿逆解。MoveIt 2 根据实测底盘位姿把两张桌面和挡板放入碰撞场景，检查起点和终点，再用 OMPL RRTConnect 规划、时间参数化并校验路径。
3. **电机与接触。** [仿真端](../../homemate/manipulation/scene.py)在 2 毫秒物理步长下跟踪插值的关节目标。手臂与夹指有重力补偿。杯子质量为 160 克，无重力补偿、焊接约束或运动过程中的位姿重设。两侧均达到 1 N 法向力并抬离台面至少 10 cm，且收臂成功后，系统才记录取杯。
4. **搬运监测。** [夹持检查](../../homemate/manipulation/servo.py)按 20 Hz 检查双侧受力、姿态和杯子相对夹爪的位移。任一侧法向力低于 1 N、杯身倾角超过 10° 或杯心与夹持点相距超过 2 cm 时，就会中止递送。底盘持续执行测距和限速保护。
5. **放置验收。** 张开夹指后先确认支撑来自目标桌面，再撤臂回位。最后连续检查 10 个采样点，要求杯底中心水平误差不超过 25 mm、高度误差不超过 3 mm、倾角不超过 4°、平移速度不超过 1 cm/s、桌面支撑力至少 1 N，且两侧夹指与杯子均已分离。只有通过检查才报告交付成功。

## ROS 2 接口和回放

`--arm` 自动开启 ROS 2。控制器与 MuJoCo 在独立的仿真命名空间内通信，沿用 `cmd_vel`、`odom`、`scan` 和 `camera/image_raw`。另有两个[运动接口](../../homemate/manipulation/trajectory.py)。

| 相对话题 | 消息 | 用途 |
| --- | --- | --- |
| `arm/joint_trajectory` | `trajectory_msgs/msg/JointTrajectory` | 发送带时间戳的六关节位置或两指开合目标 |
| `joint_states` | `sensor_msgs/msg/JointState` | 根据请求反馈六轴和两指的实测位置 |

MoveItPy 负责规划，专用的 MuJoCo 控制器接收 ROS 2 轨迹并驱动位置电机。当前没有向外部硬件的 FollowJointTrajectory 动作服务器发送指令。接触力与杯子位姿从 MuJoCo 读取，用作仿真验收信号。

`mug/` 下的 `trace.jsonl` 保存每次采样的底盘反馈、全部关节位置、杯子位姿和接触力。`plans.json` 保存六轴规划轨迹和终点跟踪误差。`camera.png` 是 CLIP 接收的图像。`result.json` 是最终状态和汇总。根目录另存本次运行的 URDF 和 SRDF。

安装 FFmpeg 和 Noto Sans CJK 字体后，可在 Linux 下从成功的仿真记录重放。回放在单独的可视化场景中重建各帧，不参与实时物理控制。画面中的倍速只影响播放。

```bash
python -m homemate.manipulation.replay --episode runs/physical/mug --out runs/delivery.mp4
python -m pytest -q tests/test_manipulation.py
```

自动化测试包含拒绝碰撞目标、夹爪无法闭合、抬升后意外松开、自由杯体约束检查、运动学一致性和完整物理配送。

## 使用边界

这是三维仿真验证，尚未接入实体机器人。模型使用已知桌面与物体位置、理想底盘定位和简化的碰撞几何。视觉只做类别确认，未估计任意物体的六维抓取位姿。咖啡冲煮使用设备计时器，咖啡液面只用于显示，没有液体动力学。交付终点是主人旁的桌面，没有人与机械臂直接接触。上表的亚毫米级结果只描述这次仿真。
