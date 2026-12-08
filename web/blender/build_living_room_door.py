"""Build the living room door asset (door leaf, casing, lever handle) and export it as one GLB.

Run from the repository root with the official Blender 5.x distribution:

    blender -b --python web/blender/build_living_room_door.py

Coordinate convention (Blender is Z-up; the glTF exporter converts to Y-up):
- Units: metres, scene unit scale 1.0.
- X runs along the wall, Z is height, Y is wall thickness.
- Origin: bottom centre of the opening, on the wall's centre line.
- Dimensions match web/src/twin/layout.ts (DOOR_WIDTH 0.9 m, WALL_THICKNESS 0.14 m) and
  web/src/twin/Apartment.tsx (DOOR_HEAD 2.1 m).

Outputs:
- web/public/models/experiments/door_living_room.glb (runtime asset, with no textures)
- web/blender/source/door_living_room.blend (editable source)

Materials are named Leaf, Trim and Hardware. The Three.js code replaces their colours with the
existing palette, so the .blend colours are only a preview.
"""

from __future__ import annotations

from pathlib import Path

import bpy

REPO_ROOT = Path(__file__).resolve().parents[2]
GLB_OUT = REPO_ROOT / "web" / "public" / "models" / "experiments" / "door_living_room.glb"
BLEND_OUT = REPO_ROOT / "web" / "blender" / "source" / "door_living_room.blend"

DOOR_WIDTH = 0.9
DOOR_HEAD = 2.1
WALL_THICKNESS = 0.14
LEAF_THICKNESS = 0.04
LEAF_INSET = 0.03  # clearance between leaf and opening, matches the procedural door
CASING_WIDTH = 0.07
CASING_PROUD = 0.012  # how far the casing stands out from the wall face
HANDLE_HEIGHT = 1.0
HANDLE_OFFSET_FROM_EDGE = 0.12


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0


def material(
    name: str, colour: tuple[float, float, float, float], roughness: float, metallic: float
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = colour
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    return mat


def box(
    name: str,
    centre: tuple[float, float, float],
    size: tuple[float, float, float],
    mat: bpy.types.Material,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=centre)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    return obj


def cylinder(
    name: str,
    centre: tuple[float, float, float],
    radius: float,
    depth: float,
    axis_along_y: bool,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=radius, depth=depth, location=centre)
    obj = bpy.context.active_object
    obj.name = name
    if axis_along_y:
        obj.rotation_euler = (1.5707963, 0.0, 0.0)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    obj.data.materials.append(mat)
    return obj


def build() -> list[bpy.types.Object]:
    leaf_mat = material("Leaf", (0.604, 0.463, 0.337, 1.0), 0.55, 0.0)
    trim_mat = material("Trim", (0.91, 0.88, 0.84, 1.0), 0.6, 0.0)
    hardware_mat = material("Hardware", (0.79, 0.63, 0.40, 1.0), 0.3, 1.0)

    leaf_width = DOOR_WIDTH - 2 * LEAF_INSET
    leaf_height = DOOR_HEAD - LEAF_INSET
    leaf = box(
        "Leaf",
        (0.0, 0.0, leaf_height / 2 + LEAF_INSET / 2),
        (leaf_width, LEAF_THICKNESS, leaf_height),
        leaf_mat,
    )

    # Casing stands outside the opening and fills the wall thickness, so no gap shows at the jambs.
    jamb_x = DOOR_WIDTH / 2 + CASING_WIDTH / 2
    jamb_depth = WALL_THICKNESS
    jambs = [
        box(
            "Casing_Left",
            (-jamb_x, 0.0, DOOR_HEAD / 2),
            (CASING_WIDTH, jamb_depth, DOOR_HEAD),
            trim_mat,
        ),
        box(
            "Casing_Right",
            (jamb_x, 0.0, DOOR_HEAD / 2),
            (CASING_WIDTH, jamb_depth, DOOR_HEAD),
            trim_mat,
        ),
    ]
    # The head casing exists only on full-height walls. Runtime code hides it on cut walls.
    head = box(
        "Casing_Head",
        (0.0, 0.0, DOOR_HEAD + CASING_WIDTH / 2),
        (DOOR_WIDTH + 2 * CASING_WIDTH, jamb_depth, CASING_WIDTH),
        trim_mat,
    )

    handle_x = leaf_width / 2 - HANDLE_OFFSET_FROM_EDGE
    rosette = cylinder(
        "Handle_Rosette",
        (handle_x, LEAF_THICKNESS / 2 + 0.005, HANDLE_HEIGHT),
        0.025,
        0.01,
        True,
        hardware_mat,
    )
    lever = box(
        "Handle_Lever",
        (handle_x - 0.06, LEAF_THICKNESS / 2 + 0.03, HANDLE_HEIGHT),
        (0.12, 0.02, 0.022),
        hardware_mat,
    )

    return [leaf, *jambs, head, rosette, lever]


def export(objects: list[bpy.types.Object]) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    GLB_OUT.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(GLB_OUT),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
    )
    BLEND_OUT.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_OUT))


if __name__ == "__main__":
    reset_scene()
    export(build())
    print(f"exported {GLB_OUT}")
