"""Chinese design record generated from the same numbers as the editable schedules."""

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from ..sheet import register_fonts
from .arm import AXES, B17
from .loads import gear_screen
from .schedules import FASTENERS, joint_summary
from .spec import ARM_FITS, HAND_FITS, SEATS

INK = "#17354a"
TEAL = "#006e67"
SUB = "#446375"
ALERT = "#984317"
PAPER = "#eef5f7"


class Record:
    def __init__(self, path, font):
        self.c = Canvas(str(path), pagesize=A4)
        self.font = register_fonts(font)
        self.c.setTitle("HomeMate Rev B | 机械设计与校核")
        self.page = 0

    def text(self, x, y, value, size=10, color=INK, width=515):
        t = str(value)
        actual = min(size, size * width / max(stringWidth(t, self.font, size), 0.01))
        if actual < 7:
            raise ValueError(f"Text too wide: {t} > {width}")
        self.c.setFillColor(HexColor(color))
        self.c.setFont(self.font, actual)
        self.c.drawString(x, A4[1] - y, t)

    def bar(self, x, y, w, h, color):
        self.c.setFillColor(HexColor(color))
        self.c.rect(x, A4[1] - y - h, w, h, fill=True, stroke=False)

    def start(self, title, subtitle):
        if self.page:
            self.done()
        self.page += 1
        self.c.bookmarkPage(str(self.page))
        self.c.addOutlineEntry(title, str(self.page))
        self.bar(40, 33, 28, 4, TEAL)
        self.text(78, 40, "HomeMate    /    MECHANICAL DESIGN      +      REV B", 10, TEAL)
        self.text(468, 40, "样机设计评审用", 11, ALERT)
        self.text(40, 82, title, 24)
        self.text(40, 105, subtitle, 10, SUB)
        self.y = 127

    def done(self):
        if self.y > 790:
            raise ValueError(f"Overflow page {self.page} ends at {self.y}")
        self.bar(40, 799, 515, 0.65, "#97afb9")
        self.text(
            40, 818, "HM-B     /     长度 mm     ·     力 N     ·     转矩 N·m     ·     温度 20 °C", 9, SUB
        )
        self.text(522, 818, f"{self.page:02}   /   09", 9, TEAL)
        self.c.showPage()

    def head(self, value):
        self.y += 18
        self.text(40, self.y, value, 13, TEAL)
        self.y += 10

    def lines(self, *lines, warning=False):
        for line in lines:
            self.y += 15
            self.text(40, self.y, line, 10.3, ALERT if warning else INK)
            self.y += 3
        self.y += 6

    def grid(self, widths, header, rows, h=22, size=9.5):
        if sum(widths) != 515:
            raise ValueError(widths)
        for i, row in enumerate([header, *rows]):
            self.bar(40, self.y, 515, h, INK if i == 0 else (PAPER if i % 2 else "#f9fbfc"))
            x = 40
            for j, (value, width) in enumerate(zip(row, widths, strict=True)):
                self.text(
                    x + 5,
                    self.y + 0.5 * h + 0.34 * size,
                    value,
                    size,
                    "#ffffff" if i == 0 else (TEAL if j == 0 else INK),
                    width - 9,
                )
                x += width
            self.y += h
        self.y += 8

    def save(self):
        self.done()
        self.c.save()


def report(out, font, results):
    axes, tips, screws, w, g = results
    d = Record(out / "HM-B-Design.pdf", font)
    joints = list(joint_summary(axes))
    screw_count = sum(row["n"] for row in screws)
    d.start("机械设计与选型校核", "01   /   设计依据、质量预算与静态支承边界")
    d.lines(
        "目标为室内低速移动、停车取杯与递送。按杯体 0.16 kg 加内容物 0.24 kg，取总载荷 0.40 kg。",
        "六个关节、两套轮驱、两套夹爪传动共十套电机减速装置。采购总成按外形、止口和孔系建模。",
        "厂家内部齿形、绕组和滚动体由供方负责。外部支承、法兰、轴、支架、导向与紧固件另行设计。",
    )
    d.head("01    几何基准")
    d.grid(
        [116, 182, 217],
        ["部位", "Rev B 名义尺寸", "设计说明"],
        [
            ["底盘 B01", "394 × 394 × 10", "原概念底盘外径 286，支承范围扩大"],
            ["移动系统", "轮径 140，轮距 308", "四个支腿中心 X、Y 均为 ±171"],
            ["机械臂", "肩高 394，大臂 340，前臂 320", "J4 输出面在腕心后 100，三腕轴相交"],
            ["末端工具", "腕心至工具中心 152", "指面中心低于腕心 159，开口 52 至 132"],
            ["持杯姿态", "工具中心 (510, 44, 575)", "杯径 84，两垫面按名义相切装配"],
        ],
        24,
    )
    d.head("02    估算质量、重心与最近支承边距")
    d.grid(
        [88, 81, 79, 79, 80, 108],
        ["工况", "质量 kg", "X", "Y", "Z", "最近边距"],
        [[r["case"], *(f"{r[k]:.2f}" for k in ("mass", "x", "y", "z", "edge"))] for r in tips],
        24,
    )
    d.lines(
        "坐标原点为两轮轴线中点在地面的投影。对实体用体积乘密度，采购件用目录质量或工程估重。",
        "HOME 为空爪，其余工况含载荷。REACH 近水平伸臂，TILT 采用相同质量且固定的假载荷向外翻转。",
        "边距 = 171 − max(|X|, |Y|)，假定平地四支腿全部有效。该值未计惯性、地面起伏与轮胎变形。",
    )
    d.head("03    使用边界")
    d.lines(
        "模型未计入电池、驱动器、急停组件、护罩与线束。26 kg 为轮驱计算预算，配重位置尚未确定。",
        "测得整机重量和重心后重新校核。停车操作手臂，移动时使用收纳姿态，整机动态稳定性仍需测试。",
        "本版可用于样机评审与询价。正式下料前需冻结原厂接口、执行器热设计、装配工艺和试验验收条件。",
        warning=True,
    )
    d.start("六轴电机与谐波减速器", "02   /   所有臂轴取 100∶1，正向和反向由安装及编码器标定确认")
    d.grid(
        [32, 164, 65, 64, 58, 62, 70],
        ["轴", "候选配置简码", "最重工况", "需求", "零速连续", "峰值", "占零速比"],
        [
            [j, name, case, f"{t:.3f}", f"{stall:g}", f"{peak:g}", f"{t / stall:.1%}"]
            for j, name, case, t, stall, peak, *_ in joints
        ],
        24,
    )
    d.lines(
        "工况按单轴角加速度 1 rad/s²、目标输出角速度 0.60 rad/s 即 5.73 rpm，电机约 573 rpm。",
        "转矩需求 = 1.10 × [重力矩绝对值 + (负载惯量 + 厂家输出折算惯量) × 角加速度]。",
        "逐件质心、惯性张量及平行轴项按相应姿态计算，详见逐轴校核表。未覆盖多轴耦合、冲击和全轨迹峰值。",
    )
    d.head("01    电机与反馈接口")
    d.grid(
        [77, 102, 104, 94, 138],
        ["配置", "减速元件", "零速 / 峰值 A", "质量 kg", "反馈及制动"],
        [
            [
                key,
                "CSG-2A" if m.bha else "HFUC-2A",
                f"{m.current:g} / {m.peak_current:g}",
                f"{m.mass:.1f}",
                "SZB 单圈，带制动" if m.bha else "D200 增量，无制动",
            ]
            for key, m in [(j, AXES[j]) for j in ("J1", "J2", "J4", "J6")]
        ],
        22,
    )
    d.lines(
        "J3 同 J2，J5 同 J4。表中为相电流有效值。四种规格均按最高稳态直流母线 48 V、最高输出 60 rpm。",
        "BHA 用 24 V 保持制动器，每只 9.6 W，静态保持 70 N·m。制动器仅用于静态保持，断电下垂需验证。",
        "SZB 选 BiSS-C，D200 为 2000 脉冲 / 转增量反馈。驱动器、归零方式和连接器选项须与厂家确认。",
    )
    d.head("02    减速器寿命与热限制")
    _, _, _, ceiling = gear_screen(B17)
    d.lines(
        "按厂家式 5.8，用 10 000 h 作为比较目标。波发生器 L10 = Ln × (2000 / 输入转速) × (TN / 等效转矩)³。",
        f"BHA 的 Ln 为 10 000 h，TN 为 31 N·m。以 573 rpm 恒速折算，等效转矩上限约 {ceiling:.1f} N·m。",
        "FHA 的 Ln 为 7000 h，8C、11C、14C 的 TN 分别为 2.4、5、7.8 N·m。实际寿命须按速度和载荷谱重算。",
    )
    d.lines(
        "零速值要求规定的散热条件。现有连接件小于目录基准散热板，需测温并按连续运行曲线降额。", warning=True
    )
    d.start("轴承与支承载荷", "03   /   轴向力 Fa、径向力 Fr 与倾覆力矩 M 分列，各列最大值可能来自不同姿态")
    d.grid(
        [42, 65, 65, 70, 65, 65, 66, 77],
        ["轴", "Fr", "Fa", "M", "C / kN", "C0 / kN", "最小 fs", "组合比"],
        [
            [
                j,
                f"{fr:.1f}",
                f"{fa:.1f}",
                f"{m:.2f}",
                f"{AXES[j].dynamic / 1000:g}",
                f"{AXES[j].static / 1000:g}",
                f"{fs:.2f}",
                f"{comb:.3f}",
            ]
            for j, _, _, _, _, _, fr, fa, m, fs, comb in joints
        ],
        23,
    )
    d.head("01    关节集成交叉滚子轴承")
    d.lines(
        "以厂家轴承中心平面计算载荷，重力反力和倾覆矩乘 1.30。设 R = Fr + 2M / dp，dp 为滚子节圆直径。",
        "按厂家式 5.29、5.30，静当量载荷 P0 = R + 0.44Fa，静载系数 fs = C0 / P0。",
        "动当量载荷 Pc = xR + yFa。Fa > 1.5R 时取 x = 1、y = 0.45，其余情况取 x = y = 0.67。",
        "组合比采用 Fr / Fr限 + Fa / Fa限 + M / M限 做筛选。厂家给出的是单项限值，组合承载需厂商复核。",
        "J1 最敏感。伸臂时该轴主要承受倾覆矩，即使驱动转矩较低，也要保留对应承载等级。",
    )
    d.head("02    轮端双支承与法兰轴")
    d.lines(
        "每侧两只 6001-2RS/C3，12 × 28 × 8。要求 C≥5.0 kN，C0≥2.3 kN，实物核对密封和挡肩尺寸。",
        "按单轮承重占整机一半并取冲击系数 2，载荷约 255 N。两轴承跨距 21，轮载中心悬距 28。",
        f"内端反力反向 {w['Fr_in']:.1f} N，外端 {w['Fr_out']:.1f} N。静载系数 {w['fs']:.2f}，纯径向理论 L10 约 {w['life'] / 1e4:.1f} 万小时。",
        "按 ISO 281 基本式 L10h = 10⁶ × (C / P)³ / (60n)，n 取需求转速。润滑老化、污染与冲击另行评估。",
        f"轴按 Ø12 / Ø6.14 空心截面估算，弯矩 7.14 N·m，扭矩 1.20 N·m，取应力集中 2，等效 {w['stress']:.1f} MPa。",
        "42CrMo4 调质后屈服目标≥650 MPa。轴槽、D 孔棱边与轮毂过渡圆角还需疲劳与接触校核。",
    )
    d.head("03    夹爪推力支承")
    d.lines(
        f"每根丝杠用两只 MR125，一只承受单方向推力。单只许用轴向力须≥60 N，设计推力 {g['Fa']:.1f} N。",
        "核对轴肩和隔套仅接触内圈。微型轴承型号相同也可能有不同轴向能力，采购前索取额定数据。",
    )
    d.start("轮驱与夹持传动", "04   /   电流与转速由直流电机端点线性插值得到，待实测温升、电阻和效率")
    d.head("01    左右轮各用一台 Pololu #4694")
    d.lines(
        "24 V，70∶1 金属齿轮箱，64 CPR 编码器，空载 140 rpm、0.10 A。堵转外推 3.0 A、3.04 N·m。",
        "预算 26 kg，坡度 1°，滚阻系数 0.020，加速度 0.15 m/s²，轮端效率 0.94，余量系数 1.20。",
        "总阻力 F = m[a + g(滚阻系数 × cosθ + sinθ)]。单侧需求 T = 1.20 × F × 0.07 / (2 × 0.94)。",
    )
    d.grid(
        [106, 113, 122, 174],
        ["项目", "需求或估算", "比较值", "条件"],
        [
            ["单轮转矩", f"{w['T']:.3f} N·m", "持续上限 0.981 N·m", "瞬时上限 2.45 N·m"],
            [
                "负载转速",
                f"{w['rpm']:.1f} rpm",
                f"需求 {w['rpm_need']:.1f} rpm",
                "0.35 m/s 与 1.4 rad/s 叠加",
            ],
            ["单轮电流", f"{w['I']:.3f} A", "参考上限 0.750 A", "厂家建议≤堵转电流的 25%"],
            ["驱动轮附着", "两轮合计≥32.3 N", "法向反力下限", "假定地面摩擦系数 0.50"],
        ],
        24,
    )
    d.lines(
        "调平四角支腿后称量两驱动轮反力。实际滚阻或坡度增大时需重算，堵转转矩不可作额定转矩。", warning=True
    )
    d.head("02    夹爪每侧用一台 Pololu #5218")
    d.lines(
        "12 V HPCB，150.58∶1，12 CPR 编码器。空载 220 rpm、0.080 A，堵转外推 0.750 A、0.177 N·m。",
        "每侧独立驱动一根 Tr6 × 1 右旋丝杠。两导杆防转，双编码器须分别归零，并检测不同步与超程。",
        "按单指正压力 12 N，干态摩擦系数 0.50，垂直加速度 1 m/s²。湿杯需另测摩擦及允许夹紧力。",
        "导向摩擦系数假设 0.075，力臂 98，有效支距 12，附加阻力 2 N。丝杠效率假设 0.28。",
    )
    d.grid(
        [110, 122, 283],
        ["单侧计算", "结果", "计算方法"],
        [
            ["防滑倍数", f"{g['safety']:.2f}", "2 × 0.50 × 12 / [0.40 × (9.80665 + 1)]"],
            ["轴向推力", f"{g['Fa']:.2f} N", "12 × (1 + 2 × 0.075 × 98 / 12) + 2"],
            ["丝杠输入", f"{g['T']:.4f} N·m", "推力 × 0.001 / (2π × 0.28)"],
            ["电流与转速", f"{g['I']:.3f} A，{g['rpm']:.1f} rpm", "电流低于 0.188 A 参考值，需实测夹持力"],
            ["两侧同步合拢", f"{g['close_s']:.2f} s", "由 126 至 84，每侧 21 圈，未含起停时间"],
        ],
        23,
    )
    d.lines(
        "胶垫、导向摩擦和电机离散性会改变夹力。未验证自锁能力及断电防掉落，不应直接夹持热液体。", warning=True
    )
    d.start(
        "紧固件与预紧力",
        "05   /   23 个连接组，合计 "
        + str(screw_count)
        + " 件。表中转矩为样件试验起点，须以原厂上限和实测预紧力复核",
    )

    def row(r):
        ident = r["code"].split("_")[0].replace("S", "M").replace("x", "×")
        return [
            r["group"],
            FASTENERS[r["group"]],
            ident,
            r["n"],
            r["grade"],
            f"{r['torque']:g}",
            f"{r['f0']:.0f}",
            f"{r['proof_use']:.1%}",
            f"{r['slip']:.1f}" if r["slip"] else "—",
        ]

    d.grid(
        [40, 101, 67, 34, 45, 55, 60, 55, 58],
        ["组", "连接部位", "螺钉", "总数", "等级", "试验矩", "预紧 N", "保证比", "抗滑矩"],
        [row(r) for r in screws],
        18,
        9,
    )
    d.lines(
        "J 轴的 S 表示固定侧，O 表示输出侧。ISO 4762 头型，螺距取粗牙。模型孔以螺纹大径表达。",
        "单颗预紧 F = T / (K d)，d 取米。K 名义 0.20，范围 0.16 至 0.24。保证比 = 最大估计拉力 / 保证载荷。",
        "10.9、12.9、A2-70 分别按 830、970、450 MPa 初筛。螺母材料的拔出强度须独立试验。",
        "关节附加拉力取 (Fa + 2M / r) / n。按摩擦系数 0.14，抗滑矩取 0.14 × n × (最小预紧 − 附加拉力) × r。",
        "GJ 每颗附加拉力按 12 × 98 / (2 × 6.5) 取 90.5 N。其他非关节组仅计预紧，横向冲击与疲劳待验证。",
    )
    d.lines(
        "先复核夹厚、有效牙长、盲孔余量和工具可达性。深度见紧固件表，非标短螺钉须定尺检验。",
        "金属法兰分三级交叉紧固并作标记。螺纹胶和涂层会改变摩擦，POM 夹指座需验证蠕变及防松。",
        warning=True,
    )

    pages = [
        (
            "轮端加工与选配",
            SEATS,
            [
                "W06 名义内径与 k5 轴配合的直径过盈为 1 至 17 μm，H7 座孔与外圈的直径间隙为 0 至 30 μm。",
                "按正常级平均尺寸初算。C3 仅作候选游隙组，实测原始游隙及配合过盈，压装后须保留工作游隙。",
                "W07 长度 = 槽肩距 − 挡圈实厚 − 两内圈实宽之和 − 0.15。名义值 30.15 − 1 − 8 − 8 − 0.15 = 13。",
                "W09 选垫厚度 = 外座深 + 压盖避空深 − 外圈实宽 − 目标端隙。计算为负时重选配组，不得强压。",
                "先把压盖从轴的电机端套入，再装定位端轴承、隔套、游动端轴承与挡圈。压装力只经过配合圈。",
            ],
        ),
        (
            "底盘与机械臂公差",
            ARM_FITS,
            [
                "自制止口极限按厂家名义 h7 外径预留。以 Ø88 为例，88.020 至 88.040 配 87.965 至 88.000。",
                "直径间隙为 0.020 至 0.075。输出盘另用定心工装找正，孔隙不能代替定位基准。",
                "固定端以安装平面为主基准，止口轴为次基准，首孔径向为角向基准。输出端以工装轴线定位。",
                "L01 至 L05 用 7075-T651。先粗加工释放应力，再精加工基准面和孔系。内角按刀具可达性复查。",
                "普通机加工面 Ra 3.2 μm，配合面按表。表面处理遮蔽配合面与螺纹，全部公差按处理后检验。",
                "ISO 286 配合，ISO 1101 形位要求。ISO 2768-1 m 仅适用于未单独标出的常规线性尺寸。",
            ],
        ),
        (
            "夹爪与微型传动公差",
            HAND_FITS,
            [
                "G02 装电机与轴承时检查扳手空间。通过端板 Ø13 让位孔装丝杠，先与 G10 旋合，再装两导杆。",
                "G09 与滑座孔的直径间隙为 0.030 至 0.058。导杆定位后固定两端，推过全程确认无卡滞。",
                "G05 与 G06 采用金属圆柱固持胶，粘接直径 5、长度 5。按最大推力和扭矩估计合成剪应力约 0.38 MPa。",
                "固化后用样件验证老化剪切强度≥3 MPa，并做轴向拉脱试验。胶液不得进入轴承及导向面。",
                "G10 内螺纹用量规验证，复测回差、双指同步和受载挠度。胶垫用实际杯材测试干湿两种摩擦。",
                "M 制内螺纹按 6H，外螺纹按 6g。微型电机安装孔可用深度按 1.15 暂估，须实测短螺钉与端盖。",
            ],
        ),
    ]
    for index, (title, features, info) in enumerate(pages, 6):
        d.start(
            title, f"0{index}   /   首件检验，表内为成品上下限。量具、实测记录与尺寸判定见 Excel 首件检验页"
        )
        d.grid(
            [60, 134, 54, 54, 213],
            ["编号", "被检特征", "下限", "上限", "补充要求"],
            [[code, name, f"{lo:.3f}", f"{hi:.3f}", note] for code, name, lo, hi, note, _ in features],
            24,
            9.2,
        )
        d.head("工艺与检验要点")
        d.lines(*info)
    d.start("装配复核与验证计划", "09   /   交付范围为样机机械方案。以下试验须在采购、首件和联调阶段完成")
    d.head("01    接口冻结前")
    d.lines(
        "向 Harmonic Drive 索取带完整后缀的尺寸图和三维文件，核对止口、螺纹深度、回零及线束方向。",
        "BHA 固定端 M3 可用深度按 8 暂估。接插件径向可达约 87，当前简化模型不含接插件与弯曲半径。",
        "按供方热条件核算。BHA 参考散热板 300 × 300 × 15，FHA 8C、11C 为 150 × 150 × 6，14C 为 200 × 200 × 6。",
        "用真实外壳复查装配顺序、工具空间及电缆扫掠。内角、刀具退让、螺纹底孔与倒角由工艺评审冻结。",
    )
    d.head("02    运动与控制的限制")
    d.lines(
        "腕部内折会自碰。J2 = −1.2、J3 = 1.5、J5 = +1.271 rad，其他轴为零时，杯体与夹指侵入前臂。",
        "Rev B 模型将 J5 暂限于 −1.90 至 +0.20 rad。TILT 取 −1.871 rad，只用于固定假载荷。",
        "Rev B 的形状、质量和惯量与仿真不同。肩关节算例 36.69 N·m 已超过仿真 32 N·m 的设置。",
        "控制软件未随机械图更改。实机须重建碰撞体、软限位、惯量和驱动限制，完成全路径规划与低速验证。",
        warning=True,
    )
    d.head("03    样机验收顺序")
    d.grid(
        [90, 232, 193],
        ["阶段", "验证内容", "放行依据"],
        [
            ["首件", "47 项尺寸和附加形位要求，材料与硬度", "检验记录、轴承残余游隙和配组号"],
            ["空载台架", "各轴方向、归零、制动、过流和失电行为", "无意外下落，温度及电流不超厂限"],
            ["分级加载", "先固定假载荷，0.10、0.20、0.40 kg", "核实刚度、制动保持及预紧保持"],
            ["夹爪", "干湿冷杯、开口、回差与左右同步", "横向偏心≤0.30，夹持无滑移或损伤"],
            ["底盘", "实际轮载、地面附着、重心与启停", "所有接触点有效，按实测复算稳定性"],
            ["整机", "热稳态、急停、线束、重复作业与磨损", "寿命、风险与全轨迹验证通过后再放行"],
        ],
        25,
        9.3,
    )
    d.head("04    资料索引")
    d.lines(
        "Harmonic Drive Mechatronics EN 1053524，表 1.2.7、1.2.11、1.5.6、1.5.10，式 5.8、5.26、5.29、5.30。",
        "Pololu 37D Metal Gearmotors Rev 1.2 与 Micro Metal Gearmotors Rev 6.2。链接及复现命令见 README。",
        "轴承参考 ISO 492、ISO 76、ISO 281。所有选项以签字确认的供方文件及样机验证为准。",
    )
    d.save()
