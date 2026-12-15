# HomeMate HM-H743 机器人主控板 · A0

[中文装配与接线手册](HM-H743-Guide.pdf) · [原理图 PDF](HM-H743.pdf) · [三维 STEP](assembly/HM-H743.step) · [物料表](assembly/BOM.csv) · [全部接口](interfaces.csv) · [验证结果](validation/README.md)

HM-H743 接收 [HM-ENC4](../HM-ENC4/) 的四组正交编码器信号，在 STM32H743VIT6 上实现差速底盘闭环控制、夹爪双侧归零和同步控制。Linux 上位机用 [ROS 2 Jazzy 节点](ros2/bridge.py) 交换指令、里程计、开口及故障状态。

**当前为低压台架样板设计。** KiCad 检查、Arm 交叉编译、主机端 C 控制器闭环测试和 ROS 2 虚拟串口联调已完成。尚未制板、焊接、烧录或连接真实电机。四路接口只输出 3.3 V 逻辑，由 [HM-DRV4](../HM-DRV4/README.md) 或兼容的外部 H 桥驱动电机。12 V、24 V 和六轴伺服电源均不得接入 HM-H743 或 HM-ENC4。

配套驱动板仅直连 J4、J6–J9 五个同号排针。主控 J10 接限位，驱动板 J10 输出模拟电流，两者不可互接。

![HM-H743 的 KiCad 三维装配渲染](views/side.png)

## 工程与试制资料

| 所需资料 | 文件 |
|---|---|
| 可编辑 KiCad 9 工程 | [项目](HM-H743.kicad_pro) · [原理图](HM-H743.kicad_sch) · [PCB](HM-H743.kicad_pcb) · [本地 IDC 封装](HomeMate.pretty/) · [库表](fp-lib-table) |
| 装配与结构 | [正面](views/top.png) · [背面](views/back.png) · [装配图](views/placement.svg) · [贴片坐标](assembly/HM-H743-pos.csv) · [STEP](assembly/HM-H743.step) |
| 四层铜箔 | [L1 信号](views/copper-front.svg) · [L2 地](views/copper-gnd.svg) · [L3 3.3 V](views/copper-3v3.svg) · [L4 信号](views/copper-back.svg) |
| 制造数据 | [10 个 Gerber X2 图层、Job 和 PTH/NPTH 钻孔](fabrication/) · [KiCad XML 网表](validation/netlist.xml) |
| 软件 | [固件和构建入口](firmware/) · [ELF 与 BIN](firmware/release/) · [串口与 ROS 2 协议](PROTOCOL.md) · [测试脚本和数据](validation/) |

### 器件与电源

| 器件 | 选型和设计理由 |
|---|---|
| U1 | STM32H743VIT6，LQFP100，Cortex-M7。四组定时器作正交计数，TIM8 输出四路同频 PWM，保留 USART3 与 SWD。采用复位默认 HSI 64 MHz，未启用 PLL、DMA 或 RTOS。 |
| U2 | LDL1117S33R，SOT-223。外部稳压 5 V 经 J2 输入，生成本地 3.3 V。焊片与 2 脚同接输出。[本地符号](HomeMate.kicad_sym)和[符号库表](sym-lib-table)对应 **3.3 V** 固定输出版本。 |
| U3 | SN74LVC1G11DBVR，三输入与门。主控请求、外部许可和驱动器正常信号同时为高才输出 EN。三路输入与使能输出均有硬件下拉。 |
| C5、C6 | VCAP 48、73 脚各接一只 2.2 µF 至地，按有效容量 ±20%、ESR 小于 100 mΩ 选型。每个 VDD 附近布置 100 nF，VDDA、VREF+ 各用 100 nF 和 1 µF。 |
| J1 | 与编码器板使用相同的 Würth 61202021621 防呆 IDC20。两端均使用 1.10 mm 成品孔的本地封装，需保留同目录库表。 |
| J2–J10 | 2.54 mm 单排排针，适合短线台架。端口缺少防错插、隔离和工业长线防护，车载前需重新确认线束、屏蔽与锁扣。 |

J2 需外部限流、防反接和稳压 5 V ±5%。5 V 分支经排线给 HM-ENC4，其 150 mA 自恢复保险丝只保护编码器支路。3.3 V 供 MCU、逻辑门和编码器板缓冲器。稳压器功耗可按 `(Vin − 3.3 V) × Iout` 初估。若 3.3 V 负载为 200 mA，5.0 V 输入时约 0.34 W，5.25 V 时约 0.39 W，均未计静态电流。这是计算示例。实际峰值电流、去耦偏压、温升、供电压降和启动顺序仍需测量，避免直接按芯片额定电流分配板上负载。

### 装配与布线

板外形 100 × 80 mm，四角 2.5 mm 倒角，建议 FR-4、1.6 mm、外层铜约 35 µm。相对左上理论外角，安装孔中心为 (4,4)、(96,4)、(96,76)、(4,76) mm，孔径 3.2 mm。KiCad 贴片 CSV 使用绝对坐标，参考左上角为 (108, −65) mm。贴片机旋转基准和焊盘 1 需与装配厂确认。

- 46 个正面贴片器件、10 个通孔连接器。4 个安装孔不列入 BOM。STEP 回读得到板体与 56 个元件共 57 个实体，外包尺寸 100 × 80 × 12.1 mm。三维模型用于初步装配检查，实际公差、线缆和插头余量以采购件为准。
- L1 和 L4 走信号，L2 接地，L3 为 3.3 V 电源面。最小线宽 0.16 mm，铜间距规则 0.20 mm，100 个 0.60/0.30 mm 通孔过孔。孔数、板框和层数以[导出检查](validation/hardware.txt)为准。试制前需板厂确认叠层、孔径、阻焊桥、铜厚和 DFM。

## 接线

| 端口 | 从 1 脚开始的连接顺序 | 用途 |
|---|---|---|
| J1 | 1 为 +5 V，19 为 +3.3 V，偶数脚均接地，3–17 的奇数脚依次为四路 B/A | 直通排线连接 HM-ENC4 J5，红边朝 1 |
| J2 | +5 V、GND | 单一稳压输入 |
| J3 | GND、TX、RX | 3.3 V USB 转 TTL，收发交叉，禁止接 RS-232 或转接器电源线 |
| J4 | GND、DRIVE_OK、DRIVER_FAULT_N | 两路独立的 3.3 V 有效高电平。外部电路汇总驱动器状态，开漏信号需先适配 |
| J5 | VREF、SWDIO、GND、SWCLK、NRST | VREF 只供探头检测电压 |
| J6–J9 | 每组 GND、PWM、DIR、EN | 左轮、右轮、左指、右指，高有效 EN。HM-DRV4 在 EN 有效且 PWM 为零时低侧制动，EN 撤销时休眠 |
| J10 | GND、左全开、右全开、左内限、右内限 | 四路常闭触点接地，断开为触发。线缆断开可能被误判为到位 |

四组编码器的 A/B 依次接 PA0/PA1、PA6/PA7、PB6/PB7、PE9/PE11。轮子向前、夹指向内约定为正。镜像装配后必须独立核对每一轴的计数和驱动极性，调整 [target.c](firmware/target.c) 的 `encoder_sign` 和 `driver_sign`。符号错误会使负反馈变成正反馈。

## 控制与保护

- **差速底盘**　轮径 140 mm，轮距 308 mm，每输出轴圈 4,480 计数，理论位移 0.098175 mm/计数。左、右轮速度取 `v − 154ω`、`v + 154ω`，v 用 mm/s，ω 用 rad/s。指令范围为 ±350 mm/s 和 ±1.4 rad/s。任一轮超过 480 mm/s 时同比例缩放。
- **双指夹爪**　全开 126 mm，目标范围 84–126 mm，丝杠导程 1 mm，按 12 × 150.58 计数/转换算。两侧分别向外归零，先触发的一侧先撤销输出，两侧连续 5 拍确认后进入同步控制。每侧目标内移量为 `(126 − 开口)/2`。参考速度限制 2.2 mm/s，位置增益 8 s⁻¹，交叉耦合增益 5 s⁻¹。
- **速度环**　TIM5 提供时基，主循环每 5 ms 更新。计数差分测速，一阶滤波系数 0.25，前馈叠加归一化 PI。Kp 为 0.65，Ki 为 5 s⁻¹，积分项上限 0.45，输出上限 90%。TIM8 以 3,200 计数产生 20 kHz PWM，带载反向前先令该轴一个控制周期为零。
- **故障锁存**　串口命令 30 拍超时、驱动器异常、外部许可撤销、计数突变、内限位异常、堵转、偏差大于 1 mm 持续 20 拍、归零超时、控制迟到或串口硬件错误均可使输出关闭。独立看门狗按 32 kHz LSI 估算约 50 ms，实值需测量。复位故障后仍需单独使能，夹爪还需归零。
- **台架安全**　配套 HM-DRV4 提供限流和故障锁存，须接外部常闭急停。主控与门本身没有故障记忆，短于采样间隔的许可丢失可能未被软件锁存。软件停止不保证机械立即静止或继续夹紧。系统无力传感器、冗余位置检测或防夹认证。

![编译后的 C 控制器与虚拟电机的时间曲线](views/control.png)

## 构建和运行

在本目录执行。主机测试需要 Linux、Make、C99 编译器及 Python 3。`make check` 使用主机编译控制器和串口协议，执行状态机、帧解析和闭环测试。

```bash
make -C firmware check
python3 validation/verify.py --kicad
```

交叉编译使用 Arm GNU Toolchain 13.3.Rel1。`make cmsis` 用 curl 下载 8 个固定版本的头文件，并按 [SHA-256 清单](firmware/CMSIS.sha256) 核对。已有完整 STM32CubeH7 源码可直接使用 `make -C firmware arm CUBE=/path/to/STM32CubeH7`。

```bash
make -C firmware cmsis
make -C firmware arm
cmp firmware/build/hm.bin firmware/release/hm.bin
```

已生成面向 STM32H743VIT6 的[固件与校验值](firmware/release/)。启动地址 0x08000000，内部 LDO，未在目标 MCU 上执行。不同工具链可能产生不同的二进制。首次板级调试应断开功率驱动器，先核对上电、复位、时钟、串口、模拟脉冲、限位与 PWM，再进行轮子悬空和夹爪空载测试。

### ROS 2 Jazzy

Linux 主机安装 rclpy、geometry_msgs、nav_msgs、std_msgs、std_srvs 与 pyserial 3.5。先在已激活的 Jazzy 环境运行虚拟串口测试，自动使用独立命名空间和虚拟电机，无需串口设备。

```bash
python3 validation/test_ros2.py
```

连接实物时应选择专用 ROS 域、独立命名空间和实际的串口设备路径。下面只启动桥接和状态订阅。节点启动时保持停止，不能依赖串口重连恢复运动。

```bash
python3 ros2/bridge.py --ros-args -p port:=/dev/serial/by-id/REPLACE_ME -r __ns:=/homemate_hw
# 在已配置相同 ROS 域的另一终端查看状态
ros2 topic echo /homemate_hw/h743/status
```

[协议与状态机](PROTOCOL.md) 定义使能、归零、停止、复位服务及反馈。底盘使用 `cmd_vel` 和 `odom`，夹爪用 `gripper/gap_mm` 连续发送目标。ROS 主机通过 UART 桥接，MCU 端运行二进制协议。当前未接入激光雷达、相机、六轴轨迹服务器或夹持力闭环。

## 选型依据与授权

- [ST DS12110 第 11 版，图 5、复用功能表和表 114](https://www.st.com/resource/en/datasheet/stm32h743vi.pdf) · [LDL1117](https://www.st.com/resource/en/datasheet/ldl1117.pdf) · [TI SN74LVC1G11](https://www.ti.com/lit/ds/symlink/sn74lvc1g11.pdf)
- [CMSIS Core 5.9.0](https://github.com/ARM-software/CMSIS_5/tree/5.9.0) 与 [STM32H7 Device 1.10.5](https://github.com/STMicroelectronics/cmsis-device-h7/tree/v1.10.5) 使用 Apache 2.0。见[第三方许可](firmware/release/Apache-2.0.txt)。相关头文件版权归 Arm Limited 和 STMicroelectronics 所有。
- 符号、封装和 STEP 模型来自 KiCad 9.0.2。U2 由 KiCad 三端稳压器符号按 LDL1117 数据手册修改，J1 复用 HM-ENC4 的定制孔径 IDC 封装，沿用 [KiCad 库许可与例外](https://www.kicad.org/libraries/license/)。从源工程重建渲染需安装对应版本的三维模型库。
