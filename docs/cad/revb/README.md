# HomeMate Rev B 机械设计

[中文设计计算书](HM-B-Design.pdf) · [六张接口图](HM-B-Drawings.pdf) · [选型、校核与首件检验表](HM-B-Spec.xlsx) · [完整图包](HomeMate-RevB.zip)

本版供样机评审和询价。按室内停车操作、总载荷 0.40 kg 设计，保留大臂 340 mm、前臂 320 mm、肩高 394 mm、工具中心偏置 152 mm 和轮距 308 mm。底板扩大到 394 × 394 mm，四个支腿中心位于 X、Y 各 ±171 mm。装上驱动后，空载机械部分估重 21.39 kg，未计电池、驱动器、线束及护罩。装配和加工尚未通过实物验证。

## 结构有限元校核

[结构分析与七组云图](../../fea/README.md) · [10 页有限元报告](../../fea/HomeMate-FEA.pdf) · [各工况记录](../../fea/cases.csv)

![L02 大臂在近水平伸臂时的应力与位移](../../fea/L02.png)

回转支筒、五个臂件和右夹指均使用本版实体几何。大臂在近水平伸臂工况的最大位移约 0.378 mm。原肩座的底脚与立板过渡处有应力集中。

[肩座优化对比](../../shoulder/README.md)保留 Rev B 法兰和孔位，在 L01 两侧各增加一片 4 mm 筋，按 18 颗预紧螺栓和两处摩擦接触复算。可单独下载 [L01-S4R 零件](../../shoulder/L01-S4R.step?raw=true)和[持杯总装](../../shoulder/HM-S4R-Lift.step?raw=true)。本目录的图纸、BOM 和 STEP 仍对应原 Rev B，S4R 的筋端加工、工具可达性和公差叠加需要首件复核。

## 查看装配

[持杯 STEP](HM-B-Lift.step?raw=true) · [几何 BOM](BOM.csv) · [选型与自制](选型与自制.csv) · [紧固件明细](紧固件.csv) · [首件检验](首件检验.csv) · [校核记录](validation.txt)

下图是同一套 CAD 零件的两种装配姿态，材质和灯光由 Blender 渲染。

![收纳与持杯效果图](../../images/revb-studio.jpg)

下面四张为 FreeCAD 的 STEP 导入截图。点击图片可放大查看装配细节。

| 整机收纳 | 持杯姿态 |
| --- | --- |
| [![收纳装配](HM-B-Home-view.png)](HM-B-Home-view.png) | [![持杯装配](HM-B-Lift-view.png)](HM-B-Lift-view.png) |
| **双指夹爪** | **轮端剖面** |
| [![夹爪传动](HM-B-Hand-view.png)](HM-B-Hand-view.png) | [![双轴承支承](HM-B-Section-view.png)](HM-B-Section-view.png) |

[夹爪细节图](B-Gripper.png) · [夹持效果图](../../images/revb-grip.jpg)

- 先用 PDF 查看尺寸和校核结论。图包中的 HM-B-Home.step 和 HM-B-Lift.step 为毫米制带颜色的 STEP AP214 整机，SolidWorks 可按装配体导入。没有经 SolidWorks 实机验证的原生装配约束及特征树。
- HM-B-Wheel.step 为轮驱模块，HM-B-Section.step 沿轮轴剖切，HM-B-Hand.step 为夹口 84 mm 的夹爪。parts 文件夹包含 65 个主模型，其中 R01、R02 仅表示参考杯体和内容物。相机为外形占位。
- AutoCAD 打开相应 DWG 或 DXF。模型空间所有视图均按毫米原尺寸建立。HM-B01 按 A1 横向 1∶2 打印，HM-B02 至 HM-B06 按 A2 横向 1∶1 打印。DXF、DWG 使用英文标记，便于跨平台查看，PDF 带中文说明。
- Excel 中的“选型与自制”已把同一采购总成的多个外形实体合并计数。BOM.csv 逐个列出几何实体。D 系列的 M、G、F 表示同一伺服的电机、减速与输出端，采购时按整套计数。封装件内部齿形、滚动体和绕组由厂家负责。
- “首件检验”页黄色栏供录入实测值与附加检验记录。尺寸判定由公式生成，形位、粗糙度及装配要求须另外签核。极限尺寸按 20 °C 成品状态执行。模型为公称尺寸，未画真实牙形、压配过盈、选配垫片、固持胶层和全部刀具圆角。螺纹孔须按表中标注的牙型与有效深度加工。
- 两张整机 CSV 位姿表先列组号、零件号和颜色，再按 SolidWorks IMathTransform 顺序列出 16 个值，平移用米。旧版 Rev A 的 VBA 宏无法读取本版的列顺序。

| 图号 | 内容 | 主要零件 |
| --- | --- | --- |
| HM-B01 | 承力板坐标孔表、轮距、支筒与支腿 | B01–B05 |
| HM-B02 | 轮端剖视、电机偏心安装、独立双支承 | W01–W11 |
| HM-B03 | 法兰轴、轴承座及装配尺寸链 | W04–W10 |
| HM-B04 | 大臂、前臂及腕部轴线偏置 | L01–L05 |
| HM-B05 | 伺服止口、固定侧和输出侧的孔系 | J1–J6 |
| HM-B06 | 夹爪双路丝杠传动、导轨与夹指 | G01–G12 |

## 选型依据

| 部位 | 候选配置 | 数量 | 说明 |
| --- | --- | --- | --- |
| J1 底座 | FHA-14C-100-D200-E | 1 | 100∶1，集成交叉滚子轴承 |
| J2、J3 肩肘 | BHA-17A-100-DB-LA-SZB-B-1 | 2 | 100∶1，24 V 保持制动器，单圈 BiSS-C |
| J4、J5 滚转与俯仰 | FHA-11C-100-D200-E | 2 | 100∶1，D200，侧出线 |
| J6 腕端 | FHA-8C-100-D200-E | 1 | 100∶1，D200，侧出线 |
| 轮驱 | Pololu #4694 | 2 | 24 V，70∶1，每侧另装两只 6001-2RS/C3 |
| 双指 | Pololu #5218 | 2 | 12 V，150.58∶1，每侧用 Tr6×1 丝杠及两只 MR125 |

- [Harmonic Drive Mechatronics 1053524](https://www.harmonicdrive.de/fileadmin/Downloads/Produkte/Kataloge/Harmonic_Drive_Mechatronics_EN_1053524.pdf) 的 BHA 与 FHA-C Mini 章节给出电气、机械及输出轴承数据。参考表 1.2.7、1.2.11、1.5.6、1.5.7、1.5.10，图 1.2.17、1.5.10、1.5.14、1.5.18，式 5.8、5.26、5.29、5.30。
- [Pololu 4694](https://www.pololu.com/product/4694) 和 [37D 数据表](https://www.pololu.com/file/0J1736/pololu-37d-metal-gearmotors-rev-1-2.pdf) 第 1、2、33 页给出端面安装孔、轴线偏心和性能。
- [Pololu 5218](https://www.pololu.com/product/5218) 和 [Micro Metal Gearmotors 数据表](https://www.pololu.com/file/0J1487/pololu-micro-metal-gearmotors-rev-6-2.pdf) 第 4、5、61 页给出微电机尺寸与性能。

## 样机限制

1. 四组静态算例采用单轴 1 rad/s² 加速、10% 转矩余量。肩轴最大需求 36.69 N·m，超过原 MuJoCo 肩轴 32 N·m 的仿真参数。零速转矩、转速上限和峰值转矩适用条件不同。紧固转矩为试验建议，尚未验证接触摩擦、螺纹拔出、耐久及松弛。
2. 腕部向内翻会撞到前臂。固定 J2 = −1.2、J3 = 1.5、J4 = J6 = 0，开口 84 mm，在 J5 = +0.40 rad 时掌座已接触滚转驱动。Rev B 生成器仅接受 J5 在 −1.90 至 +0.20 rad 的评审姿态。TILT 使用向外翻转的固定假载荷。实际限位、碰撞余量、线束、掉电行为与热降额须结合供方模型重新验证。
3. 伸臂算例重心距最近边界约 27.94 mm，要求四个支腿同时有效。实测轮载和配重前不应据此承诺动态稳定性。控制代码、MuJoCo 及 MoveIt 模型仍使用原仿真参数，未把本版机械评审范围写入控制器。
4. 订货前核对原厂有效孔深、插头、散热面及安装尺寸。BHA 的 M3 旋入深度与夹爪端盖的微型螺纹需样件确认。夹爪的 12 N 单指压力为设计目标，预计从 126 mm 合到 84 mm 约需 6.31 秒。先以冷态假载荷验证夹持、急停和失电，再决定能否使用实杯。

## 从源码生成

在仓库根目录或下载包的 source 目录执行以下命令。需要 Python 3.12 和独立 CAD 依赖。仿真无需安装这些包。

```bash
python3.12 -m venv runs/cad
runs/cad/bin/python -m pip install -r requirements-cad.txt pytest
runs/cad/bin/python -m homemate.cad.revb --out runs/revb --sweep
runs/cad/bin/python -m pytest -q tests/test_cad.py tests/test_cad_revb.py
```

- 添加 `--font /path/to/chinese.ttf` 可嵌入静态中文 TrueType 字体。发布 PDF 嵌入 Noto Sans SC 子集。省略时需要阅读器支持 STSong-Light。
- 添加 `--dwg` 前须在 PATH 中提供 GNU LibreDWG 0.15 的 dxf2dwg 与 dwg2dxf。默认仍生成 DXF。LibreDWG 可能报告默认句柄 0x1F 找不到。程序以回读的单位、图元、尺寸、标注和图层作为检查依据，发布文件另用 LibreCAD 的 libdxfrw 核对了全部 41 个尺寸。
- 每次导出都会回读所有 STEP 并核对数量、实体有效性、质心与体积。两个整机姿态检查实体交叠，体积阈值 0.0001 mm³。`--sweep` 另查伸臂、向外翻转与收纳至持杯之间的 9 个插值姿态，并检查夹口 52、84、105、126、132 mm。离散检查无法保证连续路径无碰撞。
- 代码位于 homemate/cad/revb。修改尺寸后需重审装配窗口、文字标注、尺寸链和载荷假设。截图由 FreeCAD 1.0 从 STEP 打开后采集，命令行生成器不会自动截屏。

## 复现产品效果图

[网格导出程序](../../../homemate/cad/revb/mesh.py) 从收纳、持杯两组装配中读取实体、位置与方向，每类零件只剖分一次。顶点和位移由毫米转为米。[渲染脚本](render.py) 用 Blender Cycles 在 CPU 上布光、渲染和降噪。金属颜色、边缘高光、参考液面及灯光用于表达外观，尺寸以 STEP 和工程图为准。

下面的命令从仓库根目录执行。先按上文准备 Python 3.12 CAD 环境。渲染使用单独的 Python 3.13 环境，测试版本为 bpy 5.3.1。

```bash
runs/cad/bin/python -m homemate.cad.revb.mesh
python3.13 -m venv runs/blender
runs/blender/bin/python -m pip install bpy==5.3.1
runs/blender/bin/python docs/cad/revb/render.py pair 1840
runs/blender/bin/python docs/cad/revb/render.py grip 1440
```

输出保存在 `runs/studio/`。可先把宽度设为 512 生成低采样预览。渲染程序在独立进程建立空场景，使用上面的 Python 命令即可。
