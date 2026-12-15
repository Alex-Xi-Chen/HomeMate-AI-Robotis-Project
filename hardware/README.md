# HomeMate · 三板控制系统 A0

这套设计用于 Rev B / S4R 的移动底盘与双指夹爪。主控板向编码器接口板提供 5 V 和 3.3 V，经一根 20 针直通排线接收四路正交信号，向 HM-DRV4 输出四组 3.3 V 控制信号。驱动板分别控制两台 24 V 轮电机和两台 12 V 指端电机。外部需准备稳压电源、常闭急停、常开复位按钮、限位开关和线束。

## [HM-DRV4 四路电机驱动板](HM-DRV4/README.md)

[![HM-DRV4 三维装配](HM-DRV4/views/side.png)](HM-DRV4/README.md)

四层，170 × 120 mm，102 个贴片件和 20 个通孔件。使用 DRV8874 全桥、四路电流镜、硬件过载锁存与独立双母线断电。

[中文手册](HM-DRV4/HM-DRV4-Guide.pdf) · [原理图](HM-DRV4/HM-DRV4.pdf) · [STEP](HM-DRV4/assembly/HM-DRV4.step) · [BOM](HM-DRV4/assembly/BOM.csv) · [试制文件](HM-DRV4/fabrication/) · [保护仿真与故障注入](HM-DRV4/validation/README.md)

## 主控与编码器板

| [HM-H743 主控板](HM-H743/README.md) | [HM-ENC4 编码器接口板](HM-ENC4/README.md) |
|---|---|
| ![HM-H743 装配](HM-H743/views/side.png) | ![HM-ENC4 装配](HM-ENC4/views/side.png) |
| 四层，100 × 80 mm，46 贴片件和 10 个通孔件 | 双层，78 × 80 mm，55 贴片件和 5 个通孔件 |
| [主控手册](HM-H743/HM-H743-Guide.pdf) · [原理图](HM-H743/HM-H743.pdf) · [STEP](HM-H743/assembly/HM-H743.step) · [BOM](HM-H743/assembly/BOM.csv) | [编码器手册](HM-ENC4/HM-ENC4-Guide.pdf) · [原理图](HM-ENC4/HM-ENC4.pdf) · [STEP](HM-ENC4/assembly/HM-ENC4.step) · [BOM](HM-ENC4/assembly/BOM.csv) |

### 信号流

```mermaid
flowchart LR
    ROS["ROS 2 Jazzy 上位机"] <-->|"3.3 V UART · 115200"| MCU["HM-H743<br/>200 Hz 速度环"]
    MCU -->|"PWM / DIR / EN"| DRV["HM-DRV4 · 四路全桥"]
    DRV -->|"J4 供电许可与运行许可"| MCU
    DRV -->|"J10 四路模拟电流"| ADC["外部高阻采集"]
    DRV --> MOT["左右轮与双指电机"]
    MOT -->|"四组 A/B"| ENC["HM-ENC4<br/>缓冲与电平转换"]
    ENC -->|"IDC20"| MCU
    SW["双侧全开及内限位"] --> MCU
    ESTOP["常闭急停按钮"] -->|"J3 断开两只继电器线圈供电"| DRV
    RESET["常开复位按钮"] -->|"J5 两步许可"| DRV
```

- 主控 J1 直连编码器板 J5。两端的 1 脚接排线红边。偶数脚全部为 GND，1 脚为 +5 V，19 脚为 +3.3 V。接线前切断电源。
- ROS 2 在 Linux 主机运行，桥接节点通过串口收发二进制帧。主控执行差速解算、速度 PI、双侧归零、夹爪同步、超时与故障锁存。详见[接口文档](HM-H743/PROTOCOL.md)和[固件](HM-H743/firmware/)。
- 主控与驱动板的 J4、J6、J7、J8、J9 各自同号直连，1 脚对 1 脚。主控 J10 接限位开关，驱动板 J10 为模拟输出，**两板的 J10 禁止互接**。编码器信号仍只接 HM-ENC4。
- 仅驱动板 J1 和 J2 接收 24 V 和 12 V 电机电源。主控 J2 单独供 5 V。驱动板 J3 接 24 V 常闭急停回路，J5 接 3.3 V 常开复位按钮，两者均使用无源触点。两次手动许可和主控使能独立完成。详见[端子与安全边界](HM-DRV4/README.md)和[外部物料](HM-DRV4/assembly/external.csv)。
- 本版只覆盖底盘与双指夹爪。六自由度机械臂仍使用项目原有的 MoveIt 2 和仿真链路。

### 验证范围

三板均通过 KiCad 9.0.2 ERC、DRC、原理图一致性和导出文件检查。完成了 Arm 固件交叉编译、主机 C 代码闭环仿真和 ROS 2 虚拟串口联调。[原始数据、实验方法与局限](HM-H743/validation/README.md)包含 60 组参数扫描和故障注入。**尚未打样或实机验证。**

驱动板额外完成了 19 个接口针脚比对、12 种联锁故障注入和 ngspice 等效仿真。见[验证范围与原始数据](HM-DRV4/validation/README.md)。独立急停为单通道样板，未获安全认证。

在本目录执行。需 Python 3、C 编译器及 Make。加上 `--kicad` 可在 KiCad 9 环境重跑规则检查并重新导出网表。最后一条命令需安装 ngspice。

```bash
python3 HM-H743/validation/verify.py
python3 HM-ENC4/validation/verify.py
python3 HM-DRV4/validation/verify.py
cc -std=c99 -Wall -Wextra -Werror -pedantic HM-ENC4/firmware/test_enc4.c -o /tmp/homemate-enc4-test
/tmp/homemate-enc4-test
make -C HM-H743/firmware check
python3 HM-DRV4/simulation/analyze.py --out /tmp/hm-drv4-results
```

打开工程时保留各板的 `HomeMate.pretty` 和 `fp-lib-table`，以及 HM-H743 与 HM-DRV4 的 `HomeMate.kicad_sym` 和 `sym-lib-table`。各 `fabrication` 目录是独立的试制评审资料，切勿混用钻孔或铜层文件。保留 HM-DRV4 的 `models` 目录，以便加载补充的继电器和全桥外形。
