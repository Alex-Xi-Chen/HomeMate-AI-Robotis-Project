# HomeMate 具身智能实验

要运行六轴机械臂的抓取、搬运与放置，请看[MoveIt 2 机械臂实验](../manipulation/README.md)。本页介绍不带机械臂的轻量版本。

机器人从客厅出发，到厨房停靠，等待咖啡机完成冲煮。取杯前，它用车载相机拍摄一次台面，只有视觉检查通过后才会取杯并返回主人身边。以下三张图是 ROS 2 节点收到的原始 RGB 画面。

| 咖啡杯，继续配送 | 苹果，取消取杯 | 空台面，取消取杯 |
| --- | --- | --- |
| ![咖啡杯](mug.png) | ![苹果](apple.png) | ![空台面](empty.png) |
| 杯子得分 99.75% | 杯子得分 0.01% | 杯子得分 6.92% |

[观看轻量版演示](../media/HomeMate-embodied.mp4?raw=true) · [打包下载四个场景的记录](episodes.zip?raw=true) · [训练日志](training.txt) · [对照图表](../results/README.md#底盘对照)

## 运行四个场景

在仓库根目录使用 Python 3.12。只做推理时，使用仓库附带的 [PPO 策略](../../homemate/embodied/waypoint.npz)，无需安装 PyTorch、显卡驱动或配置 API 密钥。

```bash
python -m pip install -r requirements-embodied.txt
python -m homemate.embodied.fetch
python -m homemate.embodied --scene all
```

首次运行 `fetch` 会从 Hugging Face 获取约 156 MB 的量化 CLIP 权重和分词器，写入 `runs/clip/`。已有两份文件且 SHA-256 校验通过时会直接使用本地文件。推理期间不会发送图像或自动下载权重。无桌面的 Linux 机器需要可用的 EGL 和 OpenGL 实现，例如 Mesa。也可以通过 `MUJOCO_GL` 选择本机支持的渲染后端。

| 参数 | 预期结果 | 检查重点 |
| --- | --- | --- |
| `--scene mug` | `delivered` | 真实轮速控制、模拟取杯、返回与交付 |
| `--scene apple` | `visual_rejection` | 咖啡机状态显示已就绪，视觉检查否决取杯 |
| `--scene empty` | `visual_rejection` | 不执行取杯或配送 |
| `--scene blocked` | `blocked` | 门口出现地图外障碍，停车并取消后续操作 |

默认运行 `mug`。单独运行时，只有交付成功才返回退出码 0。用 `--scene all` 验证四种预期结果，全部符合时返回 0。可用 `--out runs/trial-01` 指定输出根目录。每个场景保存任务事件和状态 `result.json`、控制指令及反馈 `trace.jsonl`。执行视觉检查时还会保存原始帧 `camera.png`。重复运行同一路径会覆盖该场景的记录。

## 用原生 ROS 2 运行

已配置 ROS 2 Jazzy、`rclpy`、`geometry_msgs`、`nav_msgs` 和 `sensor_msgs` 的 Python 环境可以直接安装推理依赖并添加 `--ros2`。也可用 Linux 上的 Micromamba 创建独立环境。

```bash
micromamba create -y -p "$PWD/runs/ros" -f environment-ros2.yml
micromamba run -p "$PWD/runs/ros" python -m pip install -r requirements-embodied.txt
micromamba run -p "$PWD/runs/ros" python -m homemate.embodied.fetch
micromamba run -p "$PWD/runs/ros" python -m homemate.embodied --ros2 --scene all --out runs/native
```

[ROS 2 仿真接口](../../homemate/embodied/ros2.py)在同一进程内启动两个原生节点，使用每次运行独立的 `/homemate_sim_<随机标识>/` 命名空间。仿真端每收到一条速度指令就推进 50 毫秒物理时间。控制端等待时间戳一致的里程计和测距消息。20 Hz 指仿真频率，运行所需的实际时间取决于计算机性能。

| 相对话题 | 消息类型 | 方向 |
| --- | --- | --- |
| `cmd_vel` | `geometry_msgs/msg/Twist` | 控制器 → MuJoCo |
| `odom` | `nav_msgs/msg/Odometry` | MuJoCo → 控制器 |
| `scan` | `sensor_msgs/msg/LaserScan` | MuJoCo → 控制器 |
| `camera/image_raw` | `sensor_msgs/msg/Image` | 取杯前按需发送一帧 RGB8 图像 |

一次成功配送用时 48.2 秒仿真时间，控制器发送了 960 条速度指令，收到 961 条里程计、961 条测距和 1 张图像。初始观测先于第一条指令。可在 `result.json` 的 `ros2_messages` 中核对。

## 机器人怎么做决定

1. **规划路线。** 已知公寓地图上，原有 A* 代价地图规划器给出折点和停靠点。送咖啡的任务顺序由 Python 编排。
2. **控制运动。** [PPO 策略](../../homemate/embodied/policy.py)根据目标距离和相对方向，每 50 毫秒在直行、左右原地转向、左右弧线行驶中选择一项。差速模型把线速度和角速度转换成左右轮速度，MuJoCo 每个控制周期推进 25 个 2 毫秒物理步。
3. **独立检查反馈。** [底盘控制器](../../homemate/control/drive.py)限制速度，检测停靠误差、超时和陈旧反馈。前方 ±30° 的 13 条测距射线中，只要最近距离达到 0.30 米或更近，就阻止继续前进。距离从底盘中心计算，制动还会产生位移。当前遇障行为是停车，未启用绕行。
4. **确认杯子。** [视觉模块](../../homemate/embodied/vision.py)将相机帧与白色带柄咖啡杯、红苹果和空台面的英文描述进行 CLIP 图文匹配。杯子必须排名第一，且三项归一化得分中占比至少 80%。模型只接收图像和文本，不接收场景名、物体 ID 或模拟库存。相对得分未经概率校准，80% 是本实验的决策阈值。三类测试无法证明开放环境中的识别可靠性。
5. **模拟交付。** 轻量版本在视觉通过后调用拿取和递送技能，使用库存状态模拟交接。启用 `--arm` 后需要通过夹持、抬升和实际放置检查。两个版本都使用已知地图和理想位姿反馈，未实现 SLAM 或实机验证。

## 训练和评测

训练推荐使用单独的 Python 3.12 环境。以下组合已在 Linux CPU 上验证。

```bash
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0
python -m pip install -r requirements-training.txt
python -m homemate.embodied.train --steps 65536 --seed 42 --out runs/waypoint.npz
python -m homemate.embodied.evaluate --actor runs/waypoint.npz --trials 24 --seed 2026
python -m homemate.embodied --actor runs/waypoint.npz --scene all --out runs/retrained
```

[Gymnasium 环境](../../homemate/embodied/train.py)在每回合随机采样 0.12 至 2.9 米的初始距离和完整一圈的朝向。训练使用原 MuJoCo 差速底盘，奖励靠近目标和减小方向误差，惩罚耗时、偏航和接近障碍。Stable-Baselines3 的 PPO 每轮收集 1,024 步，向上取整到完整轮次。导出时将两层 32 单元的策略网络写为 NumPy 数组，并在 771 组输入上核对导出前后的动作。导出文件用于推理，不包含优化器或价值网络。

只评测附带的策略时无需训练，也无需 CLIP 下载。

```bash
python -m homemate.embodied.evaluate --trials 24 --seed 2026
```

以下是 [24 组配对仿真结果](comparison.json)。每个控制器都跑了 4 条路线，每条 6 个随机起始朝向。两组共用路径、限速、停车阈值和底盘。表中均值仅统计成功到达的试验。

| 控制器 | 到达次数 | 平均终点误差 | 平均仿真用时 |
| --- | --- | --- | --- |
| 传统比例控制 | 24 / 24 | 24.46 mm | 24.84 s |
| PPO 策略 | 24 / 24 | 5.86 mm | 23.85 s |

该测试仅比较给定仿真路线中的底盘控制，不测视觉准确率或真实刹车距离。传统控制器会提前减速，两者停止前的速度曲线不同，结果受当前底盘惯性和停车规则影响。

## 自动化测试和模型来源

```bash
python -m pip install pytest
python -m pytest -q tests/test_embodied.py
```

测试不会自动下载模型。缺失 CLIP、ROS 2 或训练依赖时，对应的集成测试会跳过。完整项目测试还需原项目的测试与可选依赖，见[项目说明](../../README.md)。

- 视觉模型使用 [OpenAI CLIP ViT-B/32](https://huggingface.co/openai/clip-vit-base-patch32) 的 [Xenova 量化 ONNX 版本](https://huggingface.co/Xenova/clip-vit-base-patch32/tree/6b7c523703ae26e39be4b03774966f8571c7f523)，遵循 [MIT 许可](CLIP-LICENSE)。下载器固定了版本和文件摘要。
- 训练和评测使用 Python 3.12、MuJoCo 3.17.0、Gymnasium 1.2.3、Stable-Baselines3 2.7.1、PyTorch 2.8.0 CPU。视觉推理使用 ONNX Runtime 1.32.0。不同平台和依赖版本可能改变结果。
- `--ros2` 只连接本地仿真。现有 [rosbridge 接口](../../homemate/control/rosbridge.py)用于外部 ROS 2 连接，命令行探测默认只读。接入硬件前还需验证坐标系、传感器安装位置、制动距离、独立急停和底盘端指令超时保护。
