"""Build the Living House sofa and indoor plant in Blender and export each one as a GLB.

Run from the repository root with the official Blender 5.x distribution (background mode, no GUI):

    blender -b --factory-startup --python web/blender/build_living_assets.py

Coordinate convention:
- The positions and sizes are the ones in web/src/twin/livingFurniture.ts, so the GLB needs no
  transform in the renderer. House plan (x, z) and height (y) map to Blender (x, -z, y): Blender is
  Z-up, and the glTF exporter converts Blender (x, y, z) to glTF (x, z, -y). The round trip gives
  glTF
  (x, y, z) again.
- Units: metres, scene scale 1.0.

Outputs (runtime assets, one file each):
- web/public/models/living/sofa-l-silver.glb
- web/public/models/living/plant-indoor.glb
Editable sources (kept with the scripts):
- web/blender/source/living_sofa_l.blend
- web/blender/source/living_plant_indoor.blend

Object names are stable and descriptive. The Three.js registry (web/src/twin/livingAssets.ts)
relies on
the material names Upholstery, Cushion, Piping, Metal, Stem, Leaf, Pot and Soil.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

REPO_ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = REPO_ROOT / "web" / "public" / "models" / "living"
SOURCE_DIR = REPO_ROOT / "web" / "blender" / "source"

# Palette values from web/src/twin/livingPalette.ts (sRGB hex). Converted to linear for Blender.
PALETTE = {
    "ceiling_white": "#ECEDEB",
    "textile_grey": "#A9AEB0",
    "stone_grey": "#C9CBCA",
    "upholstery_grey": "#989D9F",
    "wall_grey": "#C3C7C7",
    "dark_grey": "#6B6F71",
    "graphite": "#343638",
    "plant_green": "#717C64",
}


def hex_to_linear(hex_colour: str) -> tuple[float, float, float, float]:
    """sRGB hex to linear RGBA, the space Blender's Principled BSDF expects."""
    values = [int(hex_colour[i : i + 2], 16) / 255.0 for i in (1, 3, 5)]
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in values]
    return (*linear, 1.0)


def house_to_blender(x: float, height: float, z: float) -> tuple[float, float, float]:
    """House plan (x, z) and height to Blender Z-up coordinates."""
    return (x, -z, height)


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0


def make_material(
    name: str, palette_key: str, roughness: float, metallic: float = 0.0
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = hex_to_linear(PALETTE[palette_key])
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    return mat


def select_only(obj: bpy.types.Object) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)


def link(obj: bpy.types.Object) -> bpy.types.Object:
    bpy.context.collection.objects.link(obj)
    return obj


def apply_modifier(obj: bpy.types.Object, modifier: bpy.types.Modifier) -> None:
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=modifier.name)


def unwrap(obj: bpy.types.Object) -> None:
    """Smart UV project, so the fabric maps in the renderer tile across each piece."""
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.02)
    bpy.ops.object.mode_set(mode="OBJECT")


def superellipse_loop(
    half_x: float, half_y: float, exponent: float, points: int, scale: float
) -> list[tuple[float, float]]:
    """Closed loop around a rounded rectangle. Exponent below 1 squares the corners."""
    loop = []
    for i in range(points):
        angle = 2 * math.pi * i / points
        c, s = math.cos(angle), math.sin(angle)
        x = half_x * scale * math.copysign(abs(c) ** exponent, c)
        y = half_y * scale * math.copysign(abs(s) ** exponent, s)
        loop.append((x, y))
    return loop


def soft_block(
    name: str,
    centre: tuple[float, float, float],
    size: tuple[float, float, float],
    mat: bpy.types.Material,
    *,
    crown: float = 0.0,
    lean: float = 0.0,
    round_radius: float = 0.05,
    bevel_segments: int = 3,
    subdivisions: int = 1,
    noise: float = 0.0025,
    seed: int = 0,
) -> bpy.types.Object:
    """A rounded upholstery block.

    size is (width along x, depth along z, height) in house terms. crown domes the top face, lean
    moves
    the top toward -x (a backrest leaning on the wall), and noise adds a small seeded deformation
    so that
    no two cushions are identical.
    """
    width, depth, height = size
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = (width, depth, height)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    location = Vector(house_to_blender(*centre))

    bevel = obj.modifiers.new("Bevel", "BEVEL")
    bevel.width = round_radius
    bevel.segments = bevel_segments
    bevel.limit_method = "NONE"
    subsurf = obj.modifiers.new("Subsurf", "SUBSURF")
    subsurf.levels = subdivisions
    subsurf.render_levels = subdivisions
    apply_modifier(obj, bevel)
    apply_modifier(obj, subsurf)

    rng = random.Random(seed)
    half_w, half_d, half_h = width / 2, depth / 2, height / 2
    # Work in the object's local space: Blender y is the house depth (z) and the object is at its
    # centre.
    for vertex in obj.data.vertices:
        local = Vector(vertex.co)
        # Blender local axes: x = width, y = depth, z = height.
        nx = max(-1.0, min(1.0, local.x / half_w))
        ny = max(-1.0, min(1.0, local.y / half_d))
        rise = max(0.0, local.z / half_h)
        dome = crown * rise * (1 - nx * nx) * (1 - ny * ny)
        shift = lean * (local.z + half_h) / (2 * half_h) if lean else 0.0
        local.z += dome
        local.x += shift
        if noise:
            local.x += rng.uniform(-noise, noise)
            local.y += rng.uniform(-noise, noise)
            local.z += rng.uniform(-noise, noise)
        vertex.co = local

    # Bake the position into the vertices so the exported node has no offset of its own.
    obj.data.transform(Matrix.Translation(location))
    obj.location = (0.0, 0.0, 0.0)
    obj.data.materials.append(mat)
    unwrap(obj)
    return obj


def piping(
    name: str,
    centre: tuple[float, float, float],
    half_width: float,
    half_depth: float,
    mat: bpy.types.Material,
    *,
    exponent: float = 0.36,
    radius: float = 0.007,
) -> bpy.types.Object:
    """A thin cord around the equator of a cushion, following its rounded outline."""
    points = superellipse_loop(half_width, half_depth, exponent, 32, 0.99)
    curve = bpy.data.curves.new(f"{name}_path", "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = radius
    curve.bevel_resolution = 1
    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for point, (x, y) in zip(spline.points, points, strict=False):
        point.co = (x, y, 0.0, 1.0)
    spline.use_cyclic_u = True
    obj = link(bpy.data.objects.new(name, curve))
    obj.location = house_to_blender(*centre)
    select_only(obj)
    bpy.ops.object.convert(target="MESH")
    obj.data.materials.append(mat)
    return obj


def leg(name: str, plan: tuple[float, float], mat: bpy.types.Material) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.018, depth=0.12)
    obj = bpy.context.active_object
    obj.name = name
    obj.location = house_to_blender(plan[0], 0.06, plan[1])
    obj.data.materials.append(mat)
    return obj


# Positions copied from web/src/twin/livingFurniture.ts (SOFA_LEG_POSITIONS and the sofa parts),
# including the
# 0.9 m shift east that keeps both west doors clear. Keep these in step with livingFurniture.ts.
SOFA_LEG_POSITIONS = [
    (4.62, 1.12),
    (5.58, 1.12),
    (4.62, 3.38),
    (5.58, 3.38),
    (4.62, 4.48),
    (5.58, 4.48),
]


def build_sofa() -> list[bpy.types.Object]:
    upholstery = make_material("Upholstery", "textile_grey", roughness=0.92)
    cushion = make_material("Cushion", "stone_grey", roughness=0.92)
    piping_mat = make_material("Piping", "upholstery_grey", roughness=0.9)
    metal = make_material("Metal", "graphite", roughness=0.32, metallic=0.7)

    objects: list[bpy.types.Object] = []
    # Bases and arms: wider rounding, no crown.
    objects.append(
        soft_block(
            "Sofa_Base", (5.1, 0.35, 2.25), (1.1, 2.4, 0.5), upholstery, round_radius=0.07, seed=1
        )
    )
    objects.append(
        soft_block(
            "Sofa_Chaise_Base",
            (5.1, 0.35, 4.0),
            (1.1, 1.1, 0.5),
            upholstery,
            round_radius=0.07,
            seed=2,
        )
    )
    objects.append(
        soft_block(
            "Sofa_Back",
            (4.8, 0.7, 2.25),
            (0.32, 2.4, 0.8),
            upholstery,
            lean=-0.08,
            round_radius=0.06,
            seed=3,
        )
    )
    objects.append(
        soft_block(
            "Sofa_Arm_North",
            (5.1, 0.85, 1.15),
            (1.1, 0.22, 0.3),
            upholstery,
            crown=0.03,
            round_radius=0.09,
            seed=4,
        )
    )
    objects.append(
        soft_block(
            "Sofa_Arm_South",
            (5.1, 0.85, 3.35),
            (1.1, 0.22, 0.3),
            upholstery,
            crown=0.03,
            round_radius=0.09,
            seed=5,
        )
    )

    # Seat cushions: crowned, with piping on their equator.
    seats = [
        ("Sofa_Seat_North", (5.2, 0.7, 1.7), (0.92, 1.05, 0.2)),
        ("Sofa_Seat_South", (5.2, 0.7, 2.85), (0.92, 1.05, 0.2)),
        ("Sofa_Chaise_Seat", (5.2, 0.7, 4.0), (0.92, 1.0, 0.2)),
    ]
    for index, (seat_name, centre, size) in enumerate(seats):
        objects.append(
            soft_block(
                seat_name,
                centre,
                size,
                cushion,
                crown=0.05,
                round_radius=0.05,
                subdivisions=1,
                seed=10 + index,
            )
        )
        objects.append(piping(f"{seat_name}_Piping", centre, size[0] / 2, size[1] / 2, piping_mat))

    # Back cushions: leaning, crowned.
    for index, z in enumerate((1.7, 2.85)):
        objects.append(
            soft_block(
                f"Sofa_Back_Cushion_{index + 1}",
                (4.9, 1.0, z),
                (0.2, 1.0, 0.6),
                cushion,
                crown=0.07,
                lean=-0.1,
                round_radius=0.09,
                bevel_segments=6,
                subdivisions=1,
                seed=20 + index,
            )
        )

    # Decorative pillows.
    for index, (z, tone) in enumerate(((1.3, cushion), (2.25, upholstery), (3.2, cushion))):
        objects.append(
            soft_block(
                f"Sofa_Pillow_{index + 1}",
                (5.1, 1.0, z),
                (0.16, 0.42, 0.42),
                tone,
                crown=0.1,
                round_radius=0.08,
                bevel_segments=6,
                subdivisions=1,
                seed=30 + index,
            )
        )

    for index, plan in enumerate(SOFA_LEG_POSITIONS):
        objects.append(leg(f"Sofa_Leg_{index + 1}", plan, metal))
    return objects


# Plant placement, copied from livingFurniture.ts.
PLANT_CENTRE = (4.9, 0.7)
PLANT_TOP = 2.15
LEAF_BASE_LENGTH = 0.13
LEAF_HALF_WIDTH = 0.011


def leaf_quad(origin: Vector, direction: Vector, bm: bmesh.types.BMesh, rng: random.Random) -> None:
    """A narrow leaf: a quad with a slight fold, pointing along direction, appended to bm."""
    orientation = direction.normalized().to_track_quat("Y", "Z").to_matrix().to_4x4()
    length = LEAF_BASE_LENGTH * rng.uniform(0.8, 1.15)
    fold = rng.uniform(-0.25, 0.25) * LEAF_HALF_WIDTH
    local_points = [
        Vector((0.0, 0.0, 0.0)),
        Vector((-LEAF_HALF_WIDTH, length * 0.5, fold)),
        Vector((0.0, length, 0.0)),
        Vector((LEAF_HALF_WIDTH, length * 0.5, -fold)),
    ]
    matrix = Matrix.Translation(origin) @ orientation
    verts = [bm.verts.new(matrix @ point) for point in local_points]
    bm.faces.new(verts)


def curve_tube(
    name: str,
    points: list[tuple[float, float, float]],
    radii: list[float],
    bevel: float,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    curve = bpy.data.curves.new(f"{name}_path", "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = bevel
    curve.bevel_resolution = 3
    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for point, co, radius in zip(spline.points, points, radii, strict=False):
        point.co = (*co, 1.0)
        point.radius = radius
    obj = link(bpy.data.objects.new(name, curve))
    select_only(obj)
    bpy.ops.object.convert(target="MESH")
    obj.data.materials.append(mat)
    return obj


def build_plant() -> list[bpy.types.Object]:
    pot_mat = make_material("Pot", "wall_grey", roughness=0.85)
    soil_mat = make_material("Soil", "dark_grey", roughness=0.95)
    stem_mat = make_material("Stem", "graphite", roughness=0.7)
    leaf_mat = make_material("Leaf", "plant_green", roughness=0.55)

    cx, cz = PLANT_CENTRE
    objects: list[bpy.types.Object] = []

    # Tapered planter: wider at the rim, like the procedural version.
    bpy.ops.mesh.primitive_cone_add(vertices=40, radius1=0.17, radius2=0.21, depth=0.45)
    pot = bpy.context.active_object
    pot.name = "Plant_Pot"
    pot.location = house_to_blender(cx, 0.225, cz)
    pot.data.materials.append(pot_mat)
    objects.append(pot)

    bpy.ops.mesh.primitive_cylinder_add(vertices=40, radius=0.205, depth=0.01)
    soil = bpy.context.active_object
    soil.name = "Plant_Soil"
    soil.location = house_to_blender(cx, 0.44, cz)
    soil.data.materials.append(soil_mat)
    objects.append(soil)

    # Main stem: a gentle bow, tapering to the top.
    stem_points = [
        house_to_blender(
            cx + 0.01 * t, 0.42 + t * (PLANT_TOP - 0.42), cz - 0.01 * math.sin(math.pi * t)
        )
        for t in [i / 8 for i in range(9)]
    ]
    stem_radii = [1.0 - 0.6 * (i / 8) for i in range(9)]
    objects.append(curve_tube("Plant_Stem", stem_points, stem_radii, 0.011, stem_mat))

    # Branches leave the stem at intervals, arching outward and upward.
    branches = [
        (0.85, 0.0, 0.42),
        (1.05, 2.1, 0.38),
        (1.25, 4.2, 0.4),
        (1.45, 1.0, 0.36),
        (1.65, 3.2, 0.34),
        (1.85, 5.2, 0.3),
        (2.0, 2.6, 0.24),
    ]
    rng = random.Random(7)
    bm = bmesh.new()
    for index, (height, azimuth, reach) in enumerate(branches):
        base = Vector(house_to_blender(cx + 0.01, height, cz))
        # House plan (x, z): the Blender direction is (dx, -dz). Keep it in Blender space.
        outward = Vector((math.cos(azimuth), -math.sin(azimuth), 0.0))
        points = [
            base,
            base + outward * reach * 0.5 + Vector((0, 0, 0.12)),
            base + outward * reach + Vector((0, 0, 0.26)),
        ]
        objects.append(
            curve_tube(f"Plant_Branch_{index + 1:02d}", points, [0.9, 0.6, 0.3], 0.006, stem_mat)
        )
        for step in range(1, 15):
            t = step / 15
            along = points[0].lerp(points[-1], t)
            tangent = (points[-1] - points[0]).normalized()
            for side in (-1, 1):
                if rng.random() < 0.12:
                    continue
                spread = Vector((-outward.y, outward.x, 0.0)) * side * 0.5
                leaf_dir = tangent * 0.5 + outward * 0.35 + Vector((0, 0, 0.7)) + spread
                leaf_dir += Vector(
                    (rng.uniform(-0.15, 0.15), rng.uniform(-0.15, 0.15), rng.uniform(-0.1, 0.1))
                )
                leaf_quad(along, leaf_dir, bm, rng)

    # Leaves at the top of the stem, fanning out.
    for step in range(18):
        t = 0.5 + 0.5 * step / 17
        height = 0.42 + t * (PLANT_TOP - 0.42)
        origin = Vector(house_to_blender(cx, height, cz))
        for side in range(4):
            angle = side * 1.571 + step * 0.9
            leaf_dir = Vector((math.cos(angle) * 0.6, -math.sin(angle) * 0.6, 0.9))
            leaf_quad(origin, leaf_dir, bm, rng)

    mesh = bpy.data.meshes.new("Plant_Leaves_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(leaf_mat)
    leaves = link(bpy.data.objects.new("Plant_Leaves", mesh))
    objects.append(leaves)
    return objects


def bake_transforms(objects: list[bpy.types.Object]) -> None:
    """Bake location, rotation and scale into the vertices and name each mesh after its object.

    The exported accessors then hold world coordinates, so the renderer and the tests can read the
    true
    bounds of each part without following node transforms.
    """
    for obj in objects:
        select_only(obj)
        if obj.type == "MESH":
            obj.data.name = obj.name
            # Primitives are flat-shaded by default; smooth normals make rounded upholstery read as
            # curved.
            for polygon in obj.data.polygons:
                polygon.use_smooth = True
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)


def export(objects: list[bpy.types.Object], glb_path: Path, blend_path: Path) -> None:
    bake_transforms(objects)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    glb_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_image_format="NONE",
        export_materials="EXPORT",
        export_cameras=False,
        export_lights=False,
    )
    blend_path.parent.mkdir(parents=True, exist_ok=True)
    # No .blend1 backup next to the source: the repository keeps one editable source per asset.
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))


def triangle_count(objects: list[bpy.types.Object]) -> int:
    total = 0
    for obj in objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total += len(obj.data.loop_triangles)
    return total


def build_and_export(builder, glb_name: str, blend_name: str) -> None:
    reset_scene()
    objects = builder()
    glb = MODEL_DIR / glb_name
    export(objects, glb, SOURCE_DIR / blend_name)
    print(f"exported {glb} objects={len(objects)} triangles={triangle_count(objects)}")


if __name__ == "__main__":
    build_and_export(build_sofa, "sofa-l-silver.glb", "living_sofa_l.blend")
    build_and_export(build_plant, "plant-indoor.glb", "living_plant_indoor.blend")
