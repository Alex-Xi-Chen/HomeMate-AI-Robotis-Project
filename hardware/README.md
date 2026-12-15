# HomeMate · 双板控制系统 A0

这套设计用于 Rev B / S4R 的移动底盘与双指夹爪。主控板向编码器接口板提供 5 V 和 3.3 V，经一根 20 针直通排线接收四路正交信号，输出四组 3.3 V 驱动控制信号。外接电机驱动器、独立急停、限位开关和电源系统需要另外配置。

| [HM-H743 主控板](HM-H743/README.md) | [HM-ENC4 编码器接口板](HM-ENC4/README.md) |
|---|---|
| ![HM-H743 装配](HM-H743/views/side.png) | ![HM-ENC4 装配](HM-ENC4/views/side.png) |
| 四层，100 × 80 mm，46 贴片件和 10 个通孔件 | 双层，78 × 80 mm，55 贴片件和 5 个通孔件 |
| [主控手册](HM-H743/HM-H743-Guide.pdf) · [原理图](HM-H743/HM-H743.pdf) · [STEP](HM-H743/assembly/HM-H743.step) · [BOM](HM-H743/assembly/BOM.csv) | [编码器手册](HM-ENC4/HM-ENC4-Guide.pdf) · [原理图](HM-ENC4/HM-ENC4.pdf) · [STEP](HM-ENC4/assembly/HM-ENC4.step) · [BOM](HM-ENC4/assembly/BOM.csv) |

### 信号流

```mermaid
flowchart LR
    ROS["ROS 2 Jazzy 上位机"] <-->|"3.3 V UART · 115200"| MCU["HM-H743<br/>200 Hz 速度环"]
    MCU -->|"PWM / DIR / EN"| DRV["外部功率驱动器"]
    DRV --> MOT["左右轮与双指电机"]
    MOT -->|"四组 A/B"| ENC["HM-ENC4<br/>缓冲与电平转换"]
    ENC -->|"IDC20"| MCU
    SW["双侧全开及内限位"] --> MCU
    ESTOP["独立急停"] -->|"切断功率"| DRV
```

- 主控 J1 直连编码器板 J5。两端的 1 脚接排线红边。偶数脚全部为 GND，1 脚为 +5 V，19 脚为 +3.3 V。接线前切断电源。
- ROS 2 在 Linux 主机运行，桥接节点通过串口收发二进制帧。主控执行差速解算、速度 PI、双侧归零、夹爪同步、超时与故障锁存。详见[接口文档](HM-H743/PROTOCOL.md)和[固件](HM-H743/firmware/)。
- 本版覆盖四个轴。六自由度机械臂仍使用项目原有的 MoveIt 2 和仿真链路。图中电机驱动器与急停属于外部配套，不在 PCB 包内。

### 验证范围

两板均通过 KiCad 9.0.2 ERC、DRC、原理图一致性和导出文件检查。完成了 Arm 固件交叉编译、主机 C 代码闭环仿真和 ROS 2 虚拟串口联调。[原始数据、实验方法与局限](HM-H743/validation/README.md)包含 60 组参数扫描和故障注入。**尚未打样或实机验证。**

在本目录执行。需 Python 3、C 编译器及 Make。加上 `--kicad` 可在 KiCad 9 环境重跑两板规则检查并重新导出网表。

```bash
python3 HM-H743/validation/verify.py
python3 HM-ENC4/validation/verify.py
cc -std=c99 -Wall -Wextra -Werror -pedantic HM-ENC4/firmware/test_enc4.c -o /tmp/homemate-enc4-test
/tmp/homemate-enc4-test
make -C HM-H743/firmware check
```

打开工程时保留各板的 `HomeMate.pretty` 和 `fp-lib-table`，以及 HM-H743 的 `HomeMate.kicad_sym` 和 `sym-lib-table`。各 `fabrication` 目录是独立的试制评审资料，切勿混用两板钻孔或铜层文件。两板的图像均来自原生 KiCad 模型。
