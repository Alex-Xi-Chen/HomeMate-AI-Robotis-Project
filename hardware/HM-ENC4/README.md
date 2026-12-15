# HomeMate HM-ENC4 四路正交编码器接口板 · A0

[中文接线和测试手册](HM-ENC4-Guide.pdf) · [原理图 PDF](HM-ENC4.pdf) · [板正面](views/top.png) · [板背面](views/back.png) · [STEP 装配](assembly/HM-ENC4.step) · [物料表](assembly/BOM.csv) · [逐针定义](assembly/Pinout.csv)

这是用于 HomeMate Rev B / S4R 的**低压台架原型设计**。左右驱动轮各一组 A/B，双指夹爪各一组 A/B。板上有 8 条信号通道和 11 个测点。主控提供两路稳压电源并完成计数。此板不含 MCU、电机功率级、隔离、降压、反接保护或六轴伺服接口。**红、黑电机线直接接各自的外部驱动器，禁止把 12 V、24 V 或机械臂电源接上本板。**

![KiCad 的 3D 装配渲染](views/side.png)

配套的 [HM-H743 机器人主控板](../HM-H743/README.md) 从 J1 向本板 J5 提供 5 V、3.3 V 和地，并用四组定时器直接读取 A/B。两板 20 针线序已从 [KiCad 网表逐脚核对](../HM-H743/validation/hardware.txt)。上电前仍需核对实物排线方向、通断与电压。

## 使用条件

- 用 KiCad 9 打开 [HM-ENC4.kicad_pro](HM-ENC4.kicad_pro)。同目录保留 [原理图](HM-ENC4.kicad_sch)、[PCB](HM-ENC4.kicad_pcb)、`HomeMate.pretty` 及 `fp-lib-table`。重建三维视图需要 KiCad 9 对应的官方模型库，成品 STEP 可单独在机械 CAD 中打开。
- J5 接带防呆槽的 2×10、2.54 mm 排线座，红边朝 1 脚。1 脚为外部稳压 **+5 V**，19 脚为外部稳压 **+3.3 V**，10 个偶数脚全部接主控信号地。推荐仅接短线、共地的 3.3 V MCU。接线前断电，禁止热插拔。主控 GPIO 设为输入，避免主机未上电时驱动其输入。
- 两路电源均由同一受控电源系统提供，外部应有限流和防反接。建议台架分别按 5 V ±5% 和 3.3 V ±5% 供电并检查压降。F1 只串在 5 V 编码器支路，150 mA 为参考保持电流，实际按厂家温度曲线降额。它不能阻止电机电压误接。先在空板测电源电流，再逐个接编码器，确认最坏工作电流低于降额后的保持电流。
- 轮驱的原厂霍尔编码器可用 3.5 至 20 V，夹爪的为 2.7 至 18 V。本板限定两类传感器均取板上 5 V。远端输入为单端霍尔信号，不支持 RS-422、BiSS-C 或其他差分编码器。若线束较长或与电机线并行，应在实测后考虑差分传输。
- PCB 外形 78 × 80 mm，2 层，建议 FR-4、1.6 mm、外层成品铜厚约 35 μm。四角 2 mm 倒角。安装孔相对左上角坐标为 (5,5)、(73,5)、(73,75)、(5,75) mm，中心距 68 × 70 mm，孔径 3.2 mm，采用绝缘支柱。板形和孔位是首版设计选择，实际车载安装、插头高度和弯曲半径尚未校核。

## 接线

J1 至 J4 为板端 JST XH 2.50 mm，配 XHP-4 外壳与线规匹配的压接端子。需制作转接线，将六芯线分为编码器 4 线和电机 2 线。以下颜色只对应原厂匹配线束，转接前应按针号和万用表通断复核。

| 功能 | 轮驱 Pololu #4694 线色 | 夹爪 Pololu #5218 原插头 | 板端 J1 至 J4 |
| --- | --- | --- | --- |
| GND | 绿 | 1 绿 | 1 |
| 编码器 B | 白 | 2 白 | 2 |
| 编码器 A | 黄 | 3 黄 | 3 |
| 编码器 VCC | 蓝 | 4 蓝 | 4，5 V 输出 |
| 电机两端 | 红、黑 | 6 红、5 黑 | 均不接板，另接对应电机驱动器 |

| 来源 | 位置 | B 相至 J5 | A 相至 J5 | B、A 输出测点 |
| --- | --- | ---: | ---: | --- |
| J1 / WL | 左轮 | 3 | 5 | TP1、TP2 |
| J2 / WR | 右轮 | 7 | 9 | TP3、TP4 |
| J3 / GL | 左夹指 | 11 | 13 | TP5、TP6 |
| J4 / GR | 右夹指 | 15 | 17 | TP7、TP8 |

TP9 对应 F1 后端的编码器电源，TP10 对应 3.3 V 主控逻辑电源，TP11 为测量地。D5 与 D6 分别指示上述两路供电。板上只输入 A/B 信号，两相同时保留原极性。测试点接高阻探头，避免给输出增加重负载。

## 电路和计数

1. 每对入口接一只 TI TPD2E2U06DCKR，提供两线静电保护。每路有 1 kΩ 串阻、100 kΩ 下拉和 100 pF C0G 电容。空闲断线后趋向低电平，单凭低电平无法区分断线与静止。
2. U1 至 U4 使用 TI SN74LVC2G17DBVR 双非反相施密特缓冲器。电源 3.3 V，推荐输入不高于 5.5 V，输出经 33 Ω 串阻到 J5。每个芯片与每个传感器供电口分别放置 100 nF，电源各配 4.7 μF。背面整层铺地，信号和电源在正面布线。
3. #5218 通过 10 kΩ 上拉输出高电平。按 5 V、1 kΩ 串阻和 100 kΩ 下拉估算，缓冲器输入高电平约 4.50 V，板上 100 pF 对应充电时间常数约 0.99 μs。线缆电容、器件容差和干扰需实测。建议用示波器对比连接器输入和输出测点，确认最短边沿间隔及相位余量。
4. #4694 按 64 × 70 = 4,480 计数/输出轴转，140 rpm 时每侧约 10,453 次边沿/秒。按轮径 140 mm、无滑动计算，理论行程约 0.0982 mm/计数。#5218 按 12 × 150.58 ≈ 1,807 计数/输出轴转，220 rpm 时每侧约 6,626 次边沿/秒。原厂 CPR 已包含四倍频。Tr6×1 丝杠每转 1 mm，夹爪双侧仍需分别归零、检测不同步与超程。
5. 优先使用主控的四组硬件正交计数外设。若采用 [C99 参考实现](firmware/enc4.h)，将 J5 的 3、5、7、9、11、13、15、17 脚同步打包为 bit 0 至 7，每组是低位 B、高位 A。信号稳定后调用 `enc4_start`，采样时调用 `enc4_sample`。按 AB 顺序 `00 → 10 → 11 → 01 → 00` 为 +4，右侧镜像安装可能需要在驱动层翻转符号。两位同时变化时跳过该次计数并记录异常。跳过完整周期可能无法识别。若在中断中更新，主循环应以临界区取得一致快照。仅在台架确认采样裕量后使用软件解码。

## 验证和试制

使用 KiCad 9.0.2 检查了 [ERC](validation/erc.txt)、[DRC 与原理图一致性](validation/drc.txt)，错误、警告及未连接焊盘均为 0。校验脚本对照 38 个网络的 177 个电气引脚、8 个 Gerber 图层、钻孔数量、BOM 及贴片位号。3D STEP 使用通用封装模型，不能代替采购件的原厂极限尺寸检查。工程检查不覆盖实板 EMC、温升、电气耐受、运动控制或整机安全。

```bash
python3 validation/verify.py
python3 validation/verify.py --kicad
cc -std=c99 -O2 -Wall -Wextra -Werror -pedantic firmware/test_enc4.c -o /tmp/homemate-enc4-test
/tmp/homemate-enc4-test
```

第一条命令仅需 Python 标准库。第二条需 KiCad 9 及其符号和封装库。C 程序已通过四路全部 64 种状态转移和 100 万个同步模拟采样点，见[运行记录](validation/counting.txt)。该测试使用等效 100 kHz 的理想输入，未测实际 MCU 运算时间。

- `fabrication/` 为试制评审用 Gerber X2、Gerber Job 与分离的 PTH/NPTH Excellon 钻孔。板框按 Edge.Cuts 中心线计，Gerber Job 外包框包含 0.05 mm 线宽。最小设计间距 0.20 mm，信号线宽 0.25 mm。29 个 Ø0.35 mm 过孔、16 个 Ø0.95 mm 插座孔、20 个 Ø1.10 mm 主控座孔和 4 个非金属化安装孔。
- `assembly/` 包含 60 个待装器件的参考 BOM、55 个正面 SMD 的 KiCad 贴片坐标、逐针定义和 STEP。另有 5 个通孔连接器，11 个裸铜测点和 4 个安装孔不采购。坐标采用 KiCad 绝对原点，焊盘 1 和机器旋转零点需与贴装厂核对。BOM 是样板候选料，采购前复查料号、极性、封装和额定值。
- 首次上电遵循[中文手册](HM-ENC4-Guide.pdf)第 3 页。先验证电源，再接模拟方波，再接真实传感器并在电机运行时测噪声、线束压降及计数误差。实际电路尚未制板、焊接或通电。

## 依据与库文件

- [HomeMate 机械选型](https://github.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/blob/main/docs/cad/revb/README.md) · [Pololu 4694](https://www.pololu.com/product/4694) · [Pololu 5218](https://www.pololu.com/product/5218)
- [TI SN74LVC2G17](https://www.ti.com/lit/ds/symlink/sn74lvc2g17.pdf) · [TI TPD2E2U06](https://www.ti.com/lit/ds/symlink/tpd2e2u06.pdf) · [Würth 61202021621](https://www.we-online.com/components/products/datasheet/61202021621.pdf)
- 符号、封装与三维模型取自 KiCad 官方 9.0.2 库。`HomeMate.pretty` 中 J5 由 `Connector_IDC:IDC-Header_2x10_P2.54mm_Vertical` 修改，成品孔 1.10 mm、焊盘 1.80 mm。该派生封装沿用 [KiCad 库许可及例外](https://www.kicad.org/libraries/license/)（CC BY-SA 4.0 with KiCad exception）。[原始封装库](https://gitlab.com/kicad/libraries/kicad-footprints) · [三维模型库](https://gitlab.com/kicad/libraries/kicad-packages3D)
