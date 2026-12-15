"""Render the actual 248-body assembly driven by the recorded MPC joint states."""

import argparse
import subprocess
from collections import defaultdict
from pathlib import Path

import cadquery as cq
import matplotlib
import numpy as np
import vtk
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy

matplotlib.use("Agg")
from matplotlib import pyplot as plt

from homemate.cad.assembly import LIFT, frames
from homemate.cad.revb.loads import level
from homemate.cad.revb.model import robot
from homemate.fea.cases import transform
from homemate.fea.charts import BLUE, GOLD, GRAY, NAVY, TEAL, fonts
from homemate.manipulation.model import NAMES

BG = "#f4f7fa"


def transforms(q):
    result = [np.eye(4), np.eye(4)]
    joints = frames(q)
    for key in NAMES:
        frame = joints[key]
        matrix = np.eye(4)
        matrix[:3, :3], matrix[:3, 3] = transform(frame)
        result.append(matrix)
    return result


def actor(renderer, source, color):
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputConnection(source.GetOutputPort())
    item = vtk.vtkActor()
    item.SetMapper(mapper)
    prop = item.GetProperty()
    prop.SetColor(*matplotlib.colors.to_rgb(color))
    prop.SetInterpolationToPhong()
    prop.SetAmbient(0.26)
    prop.SetDiffuse(0.76)
    prop.SetSpecular(0.15)
    prop.SetSpecularPower(22)
    renderer.AddActor(item)
    return item


def path(renderer, xyz):
    pts = vtk.vtkPoints()
    pts.SetData(numpy_to_vtk(np.ascontiguousarray(xyz), deep=True))
    data = vtk.vtkPolyData()
    data.SetPoints(pts)
    lines = vtk.vtkCellArray()
    lines.InsertNextCell(len(xyz))
    for i in range(len(xyz)):
        lines.InsertCellPoint(i)
    data.SetLines(lines)
    tube = vtk.vtkTubeFilter()
    tube.SetInputData(data)
    tube.SetRadius(2.5)
    tube.SetNumberOfSides(10)
    actor(renderer, tube, "#059c94")
    for point in xyz[::720]:
        sphere = vtk.vtkSphereSource()
        sphere.SetCenter(*point)
        sphere.SetRadius(6)
        actor(renderer, sphere, GOLD)


def assembly(renderer):
    parts = robot(LIFT, 84, True)
    assert len(parts) == 248
    shoulder = cq.importers.importStep("docs/shoulder/L01-S4R.step").val()
    groups = defaultdict(list)
    mesh = {}
    inverse = np.linalg.inv(transforms(LIFT))
    for part in parts:
        group = level(part)
        if part.code not in mesh:
            body = shoulder if part.code == "L01" else part.solid
            points, tri = body.tessellate(0.18, 0.22)
            mesh[part.code] = (np.array([v.toTuple() for v in points]), np.asarray(tri))
        vertices, tri = mesh[part.code]
        rot, pos = transform(part.loc)
        pts = (vertices @ rot.T + pos) @ inverse[group, :3, :3].T + inverse[group, :3, 3]
        color = {"L01": "#0ba69a", "R01": "#eea354", "R02": "#ba7130"}.get(part.code, part.color)
        groups[group, color].append((pts, tri))
    actors = defaultdict(list)
    for (group, color), items in groups.items():
        points = []
        indices = []
        n = 0
        for coords, tri in items:
            points.append(coords)
            indices.append(tri + n)
            n += len(coords)
        pts = vtk.vtkPoints()
        pts.SetData(numpy_to_vtk(np.vstack(points), deep=True))
        cells = vtk.vtkCellArray()
        cells.SetData(
            3, numpy_to_vtkIdTypeArray(np.vstack(indices).astype(np.int64).ravel(), deep=True)
        )
        data = vtk.vtkPolyData()
        data.SetPoints(pts)
        data.SetPolys(cells)
        normals = vtk.vtkPolyDataNormals()
        normals.SetInputData(data)
        normals.SetFeatureAngle(38)
        normals.Update()
        actors[group].append(actor(renderer, normals, color))
    return actors


class Camera:
    def __init__(self, xyz):
        renderer = vtk.vtkRenderer()
        renderer.SetBackground(*matplotlib.colors.to_rgb(BG))
        self.actors = assembly(renderer)
        path(renderer, xyz * 1000)
        cam = renderer.GetActiveCamera()
        cam.ParallelProjectionOn()
        cam.SetFocalPoint(245, 65, 380)
        cam.SetPosition(1320, -2420, 1390)
        cam.SetViewUp(0, 0, 1)
        cam.SetParallelScale(500)
        self.window = vtk.vtkEGLRenderWindow()
        self.window.SetOffScreenRendering(True)
        self.window.SetSize(960, 840)
        self.window.SetMultiSamples(4)
        self.window.AddRenderer(renderer)
        self.renderer = renderer
        self.image = vtk.vtkWindowToImageFilter()
        self.image.SetInput(self.window)
        self.image.ReadFrontBufferOff()

    def frame(self, q):
        for k, m in enumerate(transforms(q)):
            mat = vtk.vtkMatrix4x4()
            mat.DeepCopy(m.ravel())
            for obj in self.actors[k]:
                obj.SetUserMatrix(mat)
        self.renderer.ResetCameraClippingRange()
        self.window.Render()
        self.image.Modified()
        self.image.Update()
        pix = vtk_to_numpy(self.image.GetOutput().GetPointData().GetScalars())
        return pix.reshape(840, 960, 3)[::-1].copy()


def render(source, target, still):
    fonts()
    trace = np.loadtxt(source / "MPC_3.csv", delimiter=",", skiprows=1)
    ref = np.loadtxt(source / "inverse_3.csv", delimiter=",", skiprows=1)
    times = trace[:, 0]
    engine = (source / "engine.txt").read_text().split()[0]
    fig = plt.figure(figsize=(12.8, 7.2), dpi=100, facecolor=BG)
    fig.text(
        0.044, 0.923, "HOMEMATE     /     S4R     +     MPC", size=13, color=TEAL, weight="bold"
    )
    fig.text(0.042, 0.839, "六轴机械臂 · 带载跟踪", size=26, color=NAVY, weight="bold")
    fig.text(
        0.044,
        0.783,
        f"{engine} 数值仿真     /     0.40 kg 固定负载     /     绿色曲线为末端轨迹",
        size=11,
        color=GRAY,
    )
    stamp = fig.text(0.455, 0.86, "", size=18, color=NAVY, weight="bold")
    camera = Camera(trace[:, 44:47])
    ax = fig.add_axes([0.00, 0.04, 0.545, 0.713])
    ax.axis("off")
    img = ax.imshow(camera.frame(trace[0, 1:7]))
    markers = []
    for i, (label, unit, y, color) in enumerate(
        [
            ("肩轴角度", "°", np.rad2deg(trace[:, 2]), BLUE),
            ("肩轴力矩", "N·m", trace[:, 14], TEAL),
            ("末端位置误差", "mm", trace[:, 47], GOLD),
        ]
    ):
        top = 0.882 - 0.282 * i
        a = fig.add_axes([0.568, top - 0.164, 0.386, 0.155], facecolor=BG)
        a.axvspan(4.45, 4.70, color="#f7d8b1", alpha=0.86)
        if i == 0:
            a.plot(times, np.rad2deg(ref[:, 2]), ls="--", color=GRAY, lw=1)
        a.plot(times, y, color=color, lw=1.8)
        line = a.axvline(0, color=NAVY, lw=1.0, alpha=0.5)
        (dot,) = a.plot([], [], marker="o", color=color, ms=7, mec="white", mew=1.2)
        a.spines[:].set_visible(False)
        a.set_xlim(0, times[-1])
        a.grid(axis="y", color="#d7e1e9")
        a.tick_params(length=0, labelsize=9, colors=GRAY, pad=5)
        a.set_xticks([0, 1.8, 3.6, 5.4, 7.2, 9, 10.8])
        fig.text(0.568, top + 0.032, label, size=13, weight="bold", color=NAVY)
        readout = fig.text(0.953, top + 0.032, "", size=13, weight="bold", color=color, ha="right")
        markers.append((line, dot, readout, unit, y))
    fig.text(
        0.568, 0.054, "时间  /  s        橙色区间为肩轴额外扰动  −5.5 N·m", size=10, color=GRAY
    )

    def update(k):
        img.set_data(camera.frame(trace[k, 1:7]))
        stamp.set_text(f"{times[k]:05.2f} s")
        for line, dot, readout, unit, y in markers:
            line.set_xdata([times[k]] * 2)
            dot.set_data([times[k]], [y[k]])
            readout.set_text(f"{y[k]:.2f} {unit}")

    update(930)
    fig.savefig(target / "tracking.png", dpi=150)
    if not still:
        args = [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgba",
            "-s",
            "1280x720",
            "-r",
            "20",
            "-i",
            "-",
            "-an",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(target / "HomeMate-MPC.mp4"),
        ]
        with subprocess.Popen(args, stdin=subprocess.PIPE) as enc:
            for k in range(0, len(times) - 1, 10):
                update(k)
                fig.canvas.draw()
                enc.stdin.write(fig.canvas.buffer_rgba())
        if enc.returncode:
            raise RuntimeError("Video encoding failed")
    camera.window.Finalize()
    plt.close(fig)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("target", type=Path)
    ap.add_argument("--still", action="store_true")
    args = ap.parse_args()
    args.target.mkdir(exist_ok=True, parents=True)
    render(args.source, args.target, args.still)
