"""Create a portable, network-free Simulink demo from a native MATLAB run."""

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def kit(source, target):
    code = Path(__file__).resolve().parent
    demo = code.parent / "docs" / "matlab" / "HomeMateDemo.m"
    specs = [
        (file, "matlab/" + file.relative_to(code).as_posix())
        for file in sorted([*code.glob("*.m"), *code.glob("parameters/*.csv")])
    ]
    specs.append((demo, demo.name))
    for folder, names in [
        (source, ("HomeMateServo.slx", "MPC_3.csv", "Simulink.png")),
        (target, ("HomeMate-MATLAB.pdf", "HomeMate-MPC.mp4")),
    ]:
        specs.extend((folder / name, name) for name in names)
    with ZipFile(target / "HomeMate-demo.zip", "w") as z:
        for file, name in specs:
            z.writestr(ZipInfo(name), file.read_bytes(), compress_type=ZIP_DEFLATED)
        z.writestr(
            ZipInfo("README.txt"),
            """HomeMate / S4R

完整解压后，在 MATLAB R2025b 中打开并运行 HomeMateDemo.m。
需要 Simulink，回放无需 ROS Toolbox。请保留 matlab 子目录及所有配套文件。
程序使用 400 g 与 MPC，逐点核对 43 个通道。请先关闭任何已打开的同名模型。
若未安装 MATLAB，可直接打开 HomeMate-MATLAB.pdf、HomeMate-MPC.mp4 和 Simulink.png。

完整中文说明和数据
https://github.com/Alex-Xi-Chen/HomeMate-AI-Robotis-Project/tree/main/docs/matlab
""".encode("utf-8-sig"),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    kit(args.source, args.target)
