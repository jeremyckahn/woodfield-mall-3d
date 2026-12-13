#!/usr/bin/env python3
"""Add per-level floor plate slabs (from corridor_slabs.json) to the blockout."""
import bpy, bmesh, json
from mathutils import Matrix, Vector

D = "/home/jeremyckahn/woodfield-mall/"
slabs = json.load(open(D + "game_ready.json"))["plates"]
LEVEL_Z = {"lower": 0.12, "intermediate": 4.62, "upper": 9.12}  # pad tops
THICK = 0.25

for ob in list(bpy.data.objects):
    if ob.name.startswith("Slabs_"):
        bpy.data.objects.remove(ob, do_unlink=True)

m = bpy.data.materials.get("slab") or bpy.data.materials.new("slab")
m.use_nodes = True
b = m.node_tree.nodes.get("Principled BSDF")
if b:
    b.inputs["Base Color"].default_value = (0.42, 0.41, 0.38, 1)
    b.inputs["Roughness"].default_value = 0.9

report = []
for lvl, rects in slabs.items():
    if lvl == "meta": continue
    zt = LEVEL_Z[lvl] - 0.02          # slab top just under pad top
    zc = zt - THICK/2
    bm = bmesh.new()
    for x0, y0, x1, y1 in rects:
        sx, sy = x1-x0, y1-y0
        if sx <= 0 or sy <= 0: continue
        res = bmesh.ops.create_cube(bm, size=1.0)
        M = (Matrix.Translation(Vector(((x0+x1)/2, (y0+y1)/2, zc)))
             @ Matrix.Diagonal(Vector((sx, sy, THICK)).to_4d()))
        bmesh.ops.transform(bm, matrix=M, verts=res["verts"])
    mesh = bpy.data.meshes.new(f"Slabs_{lvl}")
    bm.to_mesh(mesh); bm.free()
    mesh.materials.append(m)
    ob = bpy.data.objects.new(f"Slabs_{lvl}", mesh)
    bpy.context.collection.objects.link(ob)
    report.append(f"Slabs_{lvl}: {len(rects)} rects")

bpy.ops.wm.save_mainfile()
print("\n".join(report))
print("SLABS_DONE")