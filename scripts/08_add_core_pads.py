#!/usr/bin/env python3
"""Add slab pads under each circulation core at all three levels
(dining-pavilion voids and sparse intermediate level get real floor)."""
import bpy, bmesh, math
from mathutils import Matrix, Vector

D = "/home/jeremyckahn/woodfield-mall/"
LEVEL_Z = {"lower": 0.12, "intermediate": 4.62, "upper": 9.12}
THICK = 0.25
LRUN = 4.5/math.tan(math.radians(30))

CORES = [
    ("west_bank",    -98,  22, "X", False),
    ("west_central", -57,  20, "X", False),
    ("northwest",    -95, 145, "Y", False),
    ("southwest",    -94, -156, "Y", False),
    ("south_bank",  -110, -25, "X", False),
    ("east_end",     195, -30, "X", False),
    ("central_east",  25,  28, "X", False),
    ("northwest_elev", -94, 86, "Y", True),   # elevator-only: small pad
]

for ob in list(bpy.data.objects):
    if ob.name.startswith("CorePads_"):
        bpy.data.objects.remove(ob, do_unlink=True)

m = bpy.data.materials.get("slab")
report = []
for lvl, zt in LEVEL_Z.items():
    zc = zt - 0.02 - THICK/2
    bm = bmesh.new()
    n = 0
    for cname, cx, cy, axis, elev_only in CORES:
        if elev_only:
            hx, hy = 5.0, 5.0
        elif axis == "X":
            hx, hy = LRUN + 3.5, 7.0
        else:
            hx, hy = 7.0, LRUN + 3.5
        res = bmesh.ops.create_cube(bm, size=1.0)
        M = (Matrix.Translation(Vector((cx, cy, zc)))
             @ Matrix.Diagonal(Vector((2*hx, 2*hy, THICK)).to_4d()))
        bmesh.ops.transform(bm, matrix=M, verts=res["verts"])
        n += 1
    mesh = bpy.data.meshes.new(f"CorePads_{lvl}")
    bm.to_mesh(mesh); bm.free()
    mesh.materials.append(m)
    ob = bpy.data.objects.new(f"CorePads_{lvl}", mesh)
    bpy.context.collection.objects.link(ob)
    report.append(f"CorePads_{lvl}: {n} pads")

bpy.ops.wm.save_mainfile()
print("\n".join(report))
print("COREPADS_DONE")