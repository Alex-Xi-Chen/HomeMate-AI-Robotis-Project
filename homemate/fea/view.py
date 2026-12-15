"""VTK result fields and orthographic views. Uses the actual quadratic connectivity."""

import numpy as np
import vtk
from matplotlib.colors import LinearSegmentedColormap
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy

VIEWS = {
    "L01": ((1, -1.4, 0.95), (0, 0, 1)),
    "L02": ((0.5, -1, 0.6), (0, 0, 1)),
    "L03": ((0.8, -1, 0.6), (0, 0, 1)),
    "L04": ((-1, -1.3, 1), (0, 0, 1)),
    "L05": ((1, -1.3, -0.9), (0, 0, 1)),
    "B04": ((-1, -1, 0.75), (0, 0, 1)),
    "G11": ((-1, 0.55, 0.45), (0, 1, 0)),
}
COLORS = [
    "#23438b",
    "#116fc2",
    "#139ac0",
    "#21b6a2",
    "#8fc964",
    "#f1d34c",
    "#fa9035",
    "#e94d32",
    "#aa213c",
]
MAP = LinearSegmentedColormap.from_list("stress", COLORS)
BACKGROUND = "#f3f7fa"


def make_grid(data, case):
    points, cells = vtk.vtkPoints(), vtk.vtkCellArray()
    points.SetData(numpy_to_vtk(data["xyz"], deep=True))
    elem = data["tet"]
    cells.SetData(10, numpy_to_vtkIdTypeArray(elem.astype(np.int64).ravel(), deep=True))
    grid = vtk.vtkUnstructuredGrid()
    grid.SetPoints(points)
    grid.SetCells(vtk.VTK_QUADRATIC_TETRA, cells)
    mask = np.zeros(len(data["xyz"]), dtype=np.uint8)
    mask[data["fixed"]] = 1
    mask[data["loaded"]] = 2
    disp = data[f"{case}_displacement"]
    for name, values, where in (
        ("U_mm", disp, grid.GetPointData()),
        ("Motion_mm", np.linalg.norm(disp, axis=1), grid.GetPointData()),
        ("Region", mask, grid.GetPointData()),
        ("VM_centroid_MPa", data[f"{case}_mises"], grid.GetCellData()),
        ("VM_max_Gauss_MPa", data[f"{case}_peak"], grid.GetCellData()),
    ):
        array = numpy_to_vtk(values.astype(np.float32) if name != "Region" else values, deep=True)
        array.SetName(name)
        where.AddArray(array)
    grid.GetPointData().SetActiveVectors("U_mm")
    return grid


def write_vtu(grid, target):
    writer = vtk.vtkXMLUnstructuredGridWriter()
    writer.SetFileName(str(target))
    writer.SetInputData(grid)
    writer.SetCompressorTypeToZLib()
    writer.SetDataModeToAppended()
    writer.EncodeAppendedDataOff()
    if writer.Write() != 1:
        raise OSError(f"Failed to write {target}")


def surface(grid):
    skin = vtk.vtkDataSetSurfaceFilter()
    skin.SetInputData(grid)
    skin.SetNonlinearSubdivisionLevel(1)
    skin.Update()
    return skin.GetOutput()


def outline(poly):
    edges = vtk.vtkFeatureEdges()
    edges.SetInputData(poly)
    edges.BoundaryEdgesOn()
    edges.FeatureEdgesOn()
    edges.SetFeatureAngle(35)
    edges.NonManifoldEdgesOff()
    edges.ManifoldEdgesOff()
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputConnection(edges.GetOutputPort())
    mapper.ScalarVisibilityOff()
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    actor.GetProperty().SetColor(0.19, 0.28, 0.39)
    actor.GetProperty().SetLineWidth(1.5)
    actor.GetProperty().SetOpacity(0.65)
    return actor


def render(grid, code, scale, limit, *, cell_field="VM_centroid_MPa"):
    """A cell scalar on the mesh or nodal displacement on an amplified shape."""
    renderer = vtk.vtkRenderer()
    renderer.SetBackground(243 / 255, 247 / 255, 250 / 255)
    window = vtk.vtkEGLRenderWindow() if hasattr(vtk, "vtkEGLRenderWindow") else vtk.vtkRenderWindow()
    window.SetOffScreenRendering(True)
    window.SetMultiSamples(4)
    width, height = 1300, 1000
    window.SetSize(width, height)
    window.AddRenderer(renderer)
    mapper = vtk.vtkPolyDataMapper()
    if scale:
        renderer.AddActor(outline(surface(grid)))
        warp = vtk.vtkWarpVector()
        warp.SetInputData(grid)
        warp.SetScaleFactor(scale)
        warp.Update()
        skin = surface(warp.GetOutput())
        mapper.SetScalarModeToUsePointFieldData()
        mapper.SelectColorArray("Motion_mm")
        mapper.InterpolateScalarsBeforeMappingOn()
    else:
        skin = surface(grid)
        mapper.SetScalarModeToUseCellFieldData()
        mapper.SelectColorArray(cell_field)
    mapper.SetInputData(skin)
    lut = vtk.vtkLookupTable()
    lut.SetNumberOfTableValues(256)
    lut.Build()
    for i, color in enumerate(MAP(np.linspace(0, 1, 256))):
        lut.SetTableValue(i, *color)
    mapper.SetLookupTable(lut)
    mapper.SetScalarRange(0, limit)
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    prop = actor.GetProperty()
    prop.SetAmbient(0.63)
    prop.SetDiffuse(0.37)
    prop.SetInterpolationToFlat()
    renderer.AddActor(actor)

    # Use the projected mesh bounds instead of the model-space bounding sphere.
    direction, up = (np.asarray(v, dtype=float) for v in VIEWS[code])
    direction /= np.linalg.norm(direction)
    right = np.cross(up, direction)
    right /= np.linalg.norm(right)
    up = np.cross(direction, right)
    axes = np.stack([right, up, direction])
    xyz = vtk_to_numpy(skin.GetPoints().GetData())
    if scale:
        xyz = np.vstack((xyz, vtk_to_numpy(grid.GetPoints().GetData())))
    projected = xyz @ axes.T
    extent = np.ptp(projected, axis=0)
    center = ((projected.min(axis=0) + projected.max(axis=0)) / 2) @ axes
    camera = renderer.GetActiveCamera()
    camera.ParallelProjectionOn()
    camera.SetFocalPoint(*center)
    camera.SetPosition(*(center + direction * np.linalg.norm(extent) * 2))
    camera.SetViewUp(*up)
    camera.SetParallelScale(0.55 * max(extent[1], extent[0] * height / width))
    renderer.ResetCameraClippingRange()
    window.Render()
    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(window)
    grab.ReadFrontBufferOff()
    grab.Update()
    pixels = vtk_to_numpy(grab.GetOutput().GetPointData().GetScalars())
    rgb = pixels.reshape(height, width, 3)[::-1].copy()
    window.Finalize()
    return rgb
