"""Verify the Living House GLB assets in Blender background mode.

Run from the repository root:
  "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup --python web/blender/verify_living_assets.py

For each GLB it imports the file into an empty scene and reports, per mesh: triangle count, UV layers,
whether UVs are present and inside the 0..1 range, the bounding box in metres and the material names.
The output is plain text so that the report can quote it verbatim.
"""

import math
import pathlib
import sys

import bpy

ROOT = pathlib.Path(__file__).resolve().parents[2]
ASSETS = [
    ROOT / "web" / "public" / "models" / "living" / "sofa-l-silver.glb",
    ROOT / "web" / "public" / "models" / "living" / "plant-indoor.glb",
]


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def triangle_count(mesh: bpy.types.Mesh) -> int:
    mesh.calc_loop_triangles()
    return len(mesh.loop_triangles)


def uv_range(mesh: bpy.types.Mesh) -> tuple[float, float, float, float] | None:
    if not mesh.uv_layers:
        return None
    layer = mesh.uv_layers.active.data
    us = [item.uv[0] for item in layer]
    vs = [item.uv[1] for item in layer]
    return min(us), max(us), min(vs), max(vs)


def report(path: pathlib.Path) -> bool:
    print(f"== {path.relative_to(ROOT).as_posix()}")
    if not path.exists():
        print("  MISSING")
        return False
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(path))
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    total = 0
    for obj in meshes:
        mesh = obj.data
        tris = triangle_count(mesh)
        total += tris
        uv = uv_range(mesh)
        uv_text = "none" if uv is None else f"u[{uv[0]:.3f},{uv[1]:.3f}] v[{uv[2]:.3f},{uv[3]:.3f}]"
        corners = [obj.matrix_world @ v.co for v in mesh.vertices]
        if corners:
            lo = [min(c[i] for c in corners) for i in range(3)]
            hi = [max(c[i] for c in corners) for i in range(3)]
            size = [hi[i] - lo[i] for i in range(3)]
        else:
            size = [0.0, 0.0, 0.0]
        materials = sorted({slot.material.name for slot in obj.material_slots if slot.material})
        print(
            f"  mesh={obj.name} triangles={tris} uv_layers={len(mesh.uv_layers)} uv={uv_text} "
            f"size_m=({size[0]:.3f}, {size[1]:.3f}, {size[2]:.3f}) materials={materials}"
        )
    print(f"  total_meshes={len(meshes)} total_triangles={total}")
    return all(triangle_count(obj.data) > 0 for obj in meshes) and len(meshes) > 0


ok = all(report(path) for path in ASSETS)
print("RESULT", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
