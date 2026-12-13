#!/usr/bin/env python3
"""Add building shell: facade walls (with entrance gaps), roof slab,
support columns. Reads game_ready.json."""
import bpy, bmesh, json, math
from mathutils import Matrix, Vector

D = "/home/jeremyckahn/woodfield-mall/"
gr = json.load(open(D + "game_ready.json"))

for pre in ("Facade", "Roof", "Columns"):
    for ob in list(bpy.data.objects):
        if ob.name.startswith(pre):
            bpy.data.objects.remove(ob, do_unlink=True)

def get_mat(name, hexcolor):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    if b:
        r, g, bl = int(hexcolor[1:3],16)/255, int(hexcolor[3:5],16)/255, int(hexcolor[5:7],16)/255
        def lin(c): return c/12.92 if c <= 0.04045 else ((c+0.055)/1.055)**2.4
        b.inputs["Base Color"].default_value = (lin(r), lin(g), lin(bl), 1)
        b.inputs["Roughness"].default_value = 0.85
    return m

MAT_FAC = get_mat("facade", "#cfc9bd")
MAT_ROOF = get_mat("roof", "#9a958a")
MAT_COL = get_mat("columns", "#7d786d")

def box(bm, cx, cy, cz, sx, sy, sz, rot_z=0.0):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector((cx, cy, cz)))
    if rot_z: M = M @ Matrix.Rotation(rot_z, 4, "Z")
    M = M @ Matrix.Diagonal(Vector((sx, sy, sz)).to_4d())
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])

def finish(name, bm, mat):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh); bm.free()
    mesh.materials.append(mat)
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(ob)
    return ob

report = []
# ---- facade ----
FAC_H = 13.7
FAC_T = 0.5
bm = bmesh.new()
n_seg = 0
for x1, y1, x2, y2, gap in gr["facade_segs"]:
    if gap: continue
    dx, dy = x2-x1, y2-y1
    L = math.hypot(dx, dy)
    if L < 0.1: continue
    ang = math.atan2(dy, dx)
    # overlap ends by wall thickness so corner joints stay watertight
    box(bm, (x1+x2)/2, (y1+y2)/2, FAC_H/2, L+FAC_T, FAC_T, FAC_H, ang)
    n_seg += 1
finish("Facade", bm, MAT_FAC)
report.append(f"Facade: {n_seg} segments")

# ---- roof ----
bm = bmesh.new()
n_r = 0
for x0, y0, x1, y1 in gr["roof_rects"]:
    sx, sy = x1-x0, y1-y0
    if sx <= 0 or sy <= 0: continue
    box(bm, (x0+x1)/2, (y0+y1)/2, 13.725, sx, sy, 0.25)
    n_r += 1
finish("Roof", bm, MAT_ROOF)
report.append(f"Roof: {n_r} rects")

# ---- columns ----
bm = bmesh.new()
n_c = 0
for x, y, z0, z1 in gr["columns"]:
    h = z1 - z0
    if h <= 0: continue
    box(bm, x, y, (z0+z1)/2, 0.5, 0.5, h)
    n_c += 1
finish("Columns", bm, MAT_COL)
report.append(f"Columns: {n_c}")

bpy.ops.wm.save_mainfile()
print("\n".join(report))
print("SHELL_DONE")