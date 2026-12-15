# HomeMate 机械图纸

[Rev B 机械设计与选型](revb/README.md) 包含电机、减速器、轴承、紧固件、加工公差、计算书和首件检验表。

## Rev A 外形方案

[下载 CAD 图包](HomeMate-CAD.zip) · [查看三页中文图纸](HomeMate.pdf) · [AutoCAD 和 SolidWorks 打开说明](使用说明.txt)

图包包含三张 DWG、对应的 DXF、两套带颜色和零件名称的 STEP AP214 装配、33 个独立 STEP 零件、物料表和可选的 SolidWorks VBA 源码。SolidWorks 原生格式需在本机生成。宏没有经过 SolidWorks 实测。

| 图号 | 内容 | 打印设置 |
| --- | --- | --- |
| HM-01 | 收纳总装，正视、右视及俯视 | A1 横向 1∶2 |
| HM-02 | 平行夹爪，张开、持杯与侧视 | A2 横向 1∶1 |
| HM-03 | 持杯姿态轴测图，零件索引和数量 | A1 横向 1∶2 |

收纳姿态使用项目的 HOME 关节角。持杯姿态通过逆运动学求解，使工具中心位于离地 575 毫米、向前 510 毫米、向左 44 毫米处。两套姿态复用相同的机器人零件。模型的适用范围为静态外形和装配参考。三轴腕部用一个外罩表示，未设计内部传动和制造公差。

### FreeCAD 中的 Rev A 装配截图

| 收纳 | 持杯 | 夹爪 |
| --- | --- | --- |
| [![收纳姿态](HomeMate-FreeCAD-Home.png)](HomeMate-FreeCAD-Home.png) | [![持杯姿态](HomeMate-FreeCAD-Lift.png)](HomeMate-FreeCAD-Lift.png) | [![平行夹爪](HomeMate-FreeCAD-Gripper.png)](HomeMate-FreeCAD-Gripper.png) |

## 从源码生成

在仓库根目录用 Python 3.12 创建独立环境，仿真运行不需要安装 CAD 依赖。

```bash
python3.12 -m venv runs/cad
runs/cad/bin/python -m pip install -r requirements-cad.txt pytest
runs/cad/bin/python -m homemate.cad --out runs/robot-cad
runs/cad/bin/python -m pytest -q tests/test_cad.py
```

默认导出 STEP、DXF、PDF、BOM、装配位姿表与宏。可通过 `--font /path/to/chinese.ttf` 在 PDF 中嵌入支持中文的静态 TrueType 字体，省略时使用阅读器的 STSong-Light 字体支持。发布版 PDF 嵌入了 Noto Sans SC 的子集。

生成 DWG 时在 PATH 中提供 GNU LibreDWG 0.15 的 `dxf2dwg` 和 `dwg2dxf`，再加上 `--dwg` 参数。程序在临时目录将 DWG 转回 DXF，核对图层、几何、文字及尺寸测量值后才写出 DWG。转换时 LibreDWG 可能提示找不到默认模型空间句柄 0x1F，本图使用其他句柄。发布版另用 LibreCAD 的 libdxfrw 独立读取，三张图的图元数量及 25 个尺寸均与 DXF 一致。

## 几何来源及检查

- `homemate/control/base.xml` 定义底盘外形。`homemate/control/mujoco_base.py` 提供轮半径和轮距。离地尺寸按轮胎与地面相切计算。
- `homemate/manipulation/model.py` 提供六轴坐标变换、连杆轴距及工具偏移。`scene.py` 定义夹爪、杯和相机的仿真尺寸。
- `homemate/cad/assembly.py` 建立毫米制实体并放置零件。`projection.py` 使用 Open Cascade 消隐投影。`drawings.py` 设定本版图幅、标注及引线。修改结构尺寸或姿态后应复核标注及视图布局。
- 导出时逐件检查实体有效性、质心和体积，在两个指定姿态检查实体重叠。夹爪接触测试独立检查夹指与杯体之间的距离。持杯标称间距取 84 毫米，未模拟接触软化或形变。
- SolidWorks 坐标表遵循 IMathTransform 的行向量顺序。旋转矩阵之后是以米表示的平移、单位比例和三个保留值。发布版使用 FreeCAD 按坐标表重建了 92 个实例，并核对了装配中的位置、外形范围和体积。
