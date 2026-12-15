"""Render Rev B using the standalone bpy Python package in a separate process."""

import argparse
import gzip
import json
import math
from pathlib import Path

import bpy

# isort: split
# Importing bpy registers the Blender-specific bmesh and mathutils modules.
import bmesh
from mathutils import Matrix, Vector


def render(shot, width):
    folder = Path("runs/studio")
    with gzip.open(folder / "scene.json.gz", "rt") as f:
        mesh_data, scenes = json.load(f)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8 if width <= 1024 else 20
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 5
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 3
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.04
    scene.render.resolution_x = width
    scene.render.resolution_y = round(width * (0.515 if shot == "pair" else 0.60))
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "JPEG" if width > 1024 else "PNG"
    scene.render.image_settings.quality = 94
    scene.render.image_settings.color_mode = "RGB"
    scene.render.filepath = str(folder / f"{shot}-{width}") + (
        ".jpg" if width > 1024 else ".png"
    )
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -0.25
    world = bpy.data.worlds.new("Studio ambient")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.75, 0.84, 1, 1)
    bg.inputs["Strength"].default_value = 0.30

    def material(title, c, metal, rough, coat=0.1):
        mat = bpy.data.materials.new(title)
        mat.use_nodes = True
        s = mat.node_tree.nodes.get("Principled BSDF")
        s.inputs["Base Color"].default_value = (*c, 1)
        s.inputs["Metallic"].default_value = metal
        s.inputs["Roughness"].default_value = rough
        s.inputs["Coat Weight"].default_value = coat
        return mat

    mats = {
        "ceramic": material("Oyster enamel", (0.86, 0.834, 0.73), 0.03, 0.215, 0.5),
        "anthracite": material("Hard anodized", (0.025, 0.045, 0.067), 0.6, 0.295),
        "dark": material("Graphite", (0.012, 0.022, 0.033), 0.42, 0.245),
        "bright": material("Ceramic white", (0.76, 0.8, 0.83), 0.28, 0.25, 0.27),
        "nickel": material("Brushed nickel", (0.48, 0.565, 0.60), 0.83, 0.30),
        "steel": material("Black chrome", (0.17, 0.212, 0.246), 0.85, 0.21),
        "tire": material("Rubber", (0.015, 0.024, 0.033), 0.05, 0.55, 0.01),
        "gold": material("Bronze", (0.70, 0.323, 0.065), 0.66, 0.31),
        "teal": material("Lagoon anodized", (0.012, 0.333, 0.302), 0.57, 0.248, 0.32),
        "lens": material("Lens", (0.005, 0.014, 0.024), 0.50, 0.08, 0.7),
        "coffee": material("Roast", (0.072, 0.015, 0.0025), 0, 0.135, 0.55),
    }

    def select(code):
        if code.startswith("S"):
            return "steel"
        if code.startswith("D"):
            return {"F": "nickel", "G": "teal", "M": "anthracite"}[code[-1]]
        if code.startswith("C"):
            return {"C03": "teal", "C04": "anthracite", "C05": "lens"}[code[:3]]
        if code.startswith("L"):
            return "bright"
        return {
            "R01": "ceramic",
            "R02": "coffee",
            "W01": "anthracite",
            "W02": "teal",
            "W05": "nickel",
            "W06": "dark",
            "W08": "steel",
            "W10": "teal",
            "W11": "tire",
            "B01": "bright",
            "B02": "anthracite",
            "B03": "steel",
            "B04": "nickel",
            "B05": "steel",
            "G01": "anthracite",
            "G02": "teal",
            "G03": "anthracite",
            "G04": "gold",
            "G07": "dark",
            "G10": "gold",
            "G11": "bright",
            "G12": "tire",
        }.get(code, "nickel")

    masters = {}
    for code, (pts, faces) in mesh_data.items():
        md = bpy.data.meshes.new(code)
        md.from_pydata(pts, [], faces)
        md.update()
        bm = bmesh.new()
        bm.from_mesh(md)
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=0.0000006)
        bm.normal_update()
        for f in bm.faces:
            f.smooth = True
        for edge in bm.edges:
            edge.smooth = edge.is_manifold and edge.calc_face_angle(0) < 0.58
        bm.to_mesh(md)
        bm.free()
        md.materials.append(mats[select(code)])
        masters[code] = md

    def model(index, offset, yaw):
        transform = Matrix.Translation(Vector(offset)) @ Matrix.Rotation(yaw, 4, "Z")
        for code, mat in scenes[index]:
            obj = bpy.data.objects.new(code, masters[code])
            scene.collection.objects.link(obj)
            obj.matrix_world = transform @ Matrix(mat + [[0, 0, 0, 1]])
            if not code.startswith("S"):
                b = obj.modifiers.new("Edge glint", "BEVEL")
                b.width = 0.0008 if code.startswith(("L", "B", "W", "D")) else 0.00038
                b.segments = 3
                b.limit_method = "ANGLE"
                b.angle_limit = 0.56
                b.harden_normals = True
                b.use_clamp_overlap = True
                w = obj.modifiers.new("Normals", "WEIGHTED_NORMAL")
                w.keep_sharp = True

    def look(o, p):
        o.rotation_euler = (Vector(p) - o.location).to_track_quat("-Z", "Y").to_euler()

    def light(name, p, target, color, dimensions, energy):
        area = bpy.data.lights.new(name, "AREA")
        area.shape = "RECTANGLE"
        area.energy = energy
        area.color = color
        area.size, area.size_y = dimensions
        obj = bpy.data.objects.new(name, area)
        scene.collection.objects.link(obj)
        obj.location = Vector(p)
        look(obj, target)

    camera = bpy.data.cameras.new("Precision camera")
    cam = bpy.data.objects.new("Camera", camera)
    scene.collection.objects.link(cam)
    scene.camera = cam
    camera.type = "ORTHO"
    direction = Vector((0.47, -1, 0)).normalized()
    right = Vector((-direction.y, direction.x, 0))
    if shot == "pair":
        model(0, right * (-0.43) - direction * 0.05, math.radians(-138))
        model(1, right * (0.224) + direction * 0.028, math.radians(4))
        focus = Vector((0, 0, 0.365))
        camera.ortho_scale = 2.01
        cam.location = focus + (direction + Vector((0, 0, 0.31))) * 4
    elif shot == "grip":
        model(1, (0, 0, 0), 0)
        focus = Vector((0.418, 0.032, 0.636))
        camera.ortho_scale = 0.535
        cam.location = focus + (direction + Vector((0, 0, 0.285))) * 3
    else:
        model(1, (0, 0, 0), 0)
        focus = Vector((0.16, 0.035, 0.345))
        camera.ortho_scale = 1.72
        cam.location = focus + (direction + Vector((0, 0, 0.37))) * 4
    look(cam, focus)
    bpy.ops.mesh.primitive_plane_add(size=100, location=(0, 0, -0.0003))
    floor = bpy.context.active_object
    floor.data.materials.append(
        material("Studio floor", (0.065, 0.117, 0.142), 0.03, 0.55, 0.04)
    )
    center = (0, 0, 0.32)
    light("Window", (-1.4, -1.7, 2.4), center, (1, 0.931, 0.824), (1.9, 1.6), 127)
    light("Contour", (0.48, 1.2, 1.6), center, (0.70, 0.87, 1), (1.6, 0.38), 104)
    light("Right edge", (1.6, -0.14, 1.05), center, (1, 0.88, 0.70), (0.5, 1.6), 46)
    light("Left edge", (-1.8, 0.3, 1.3), center, (0.65, 0.85, 1), (0.45, 1.8), 74)
    light("Ceiling", (-0.1, 0.25, 2.8), center, (1, 1, 1), (2.25, 1.4), 54)
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shot", choices=["pair", "grip", "lift"])
    parser.add_argument("width", type=int)
    options = parser.parse_args()
    render(options.shot, options.width)
