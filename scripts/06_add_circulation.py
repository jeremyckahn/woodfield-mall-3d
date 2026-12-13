#!/usr/bin/env python3
"""Add vertical circulation (escalators, stairs, elevators) to the
Woodfield Mall blockout at marker-derived cores. Idempotent."""
import bpy, bmesh, math
from mathutils import Matrix, Vector

# name, x, y, axis ("X"=run east-west, "Y"=run north-south), types
CORES = [
    ("west_bank",    -98,  22, "X", ["esc", "stairs"]),
    ("west_central", -57,  20, "X", ["esc", "stairs"]),
    ("northwest",    -95, 145, "Y", ["esc", "stairs"]),
    ("southwest",    -94, -156, "Y", ["esc", "stairs"]),
    ("south_bank",  -110, -25, "X", ["esc", "stairs"]),
    ("east_end",     195, -30, "X", ["esc", "stairs"]),
    ("central_east",  25,  28, "X", ["esc", "stairs", "elev"]),
    ("northwest_elev", -94, 86, "Y", ["elev"]),
]
FLOOR_TOP = {"lower": 0.12, "intermediate": 4.62, "upper": 9.12}
RISE = 4.5
ANGLE = math.radians(30)
LRUN = RISE / math.tan(ANGLE)          # 7.79 m per flight
LAND = 1.6                              # landing length
ESC_W = 1.1                             # escalator width
STAIR_W = 1.8
STEPS = 25
RISER = RISE / STEPS
TREAD = 0.28

# remove old circulation
for ob in list(bpy.data.objects):
    if ob.name.startswith("Circ"):
        bpy.data.objects.remove(ob, do_unlink=True)

def get_mat(name, hexcolor):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    if b:
        r, g, bl = int(hexcolor[1:3],16)/255, int(hexcolor[3:5],16)/255, int(hexcolor[5:7],16)/255
        def lin(c): return c/12.92 if c <= 0.04045 else ((c+0.055)/1.055)**2.4
        b.inputs["Base Color"].default_value = (lin(r), lin(g), lin(bl), 1)
        b.inputs["Roughness"].default_value = 0.6
    return m

MAT_ESC = get_mat("circ_esc", "#e69138")
MAT_ST = get_mat("circ_stairs", "#6aa84f")
MAT_EL = get_mat("circ_elev", "#8e7cc3")

def add_box(bm, center, size, rot=None):
    """Axis-aligned (or rotated) box into bmesh. size=(sx,sy,sz)."""
    res = bmesh.ops.create_cube(bm, size=1.0)
    verts = res["verts"]
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal(Vector(size).to_4d())
    bmesh.ops.transform(bm, matrix=M, verts=verts)

def incline_matrix(d, rise_sign=1):
    """Rotation lifting along horizontal dir d (unit, z=0) by +ANGLE."""
    if d == "X":
        return Matrix.Rotation(-ANGLE if rise_sign > 0 else ANGLE, 4, "Y")
    else:
        return Matrix.Rotation(ANGLE if rise_sign > 0 else -ANGLE, 4, "X")

def new_obj(name, bm, mat):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh); bm.free()
    mesh.materials.append(mat)
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(ob)
    return ob

report = []
for cname, cx, cy, axis, types in CORES:
    d = Vector((1, 0, 0)) if axis == "X" else Vector((0, 1, 0))
    p = Vector((0, 1, 0)) if axis == "X" else Vector((1, 0, 0))
    C = Vector((cx, cy, 0))

    def pos(along, perp, z):
        v = C + d*along + p*perp
        return (v.x, v.y, z)

    # ---- escalators: two parallel inclined slabs + landings ----
    if "esc" in types:
        bm = bmesh.new()
        for flight, (z0, a0, a1) in enumerate([
                (FLOOR_TOP["lower"], -LRUN-0.8, -0.8),
                (FLOOR_TOP["intermediate"], 0.8, LRUN+0.8)]):
            mid_along = (a0+a1)/2
            mid_z = z0 + RISE/2
            length = math.hypot(a1-a0, RISE)
            for side in (-0.75, 0.75):
                rot = incline_matrix(axis)
                add_box(bm, pos(mid_along, side, mid_z),
                        (length if axis == "X" else ESC_W,
                         ESC_W if axis == "X" else length,
                         0.35), rot)
            # landing at the foot of each flight
            add_box(bm, pos(a0-0.4, 0, z0-0.175),
                    (0.8 if axis == "X" else 3.1, 3.1 if axis == "X" else 0.8, 0.35))
        # middle landing between flights
        add_box(bm, pos(0, 0, FLOOR_TOP["intermediate"]-0.175),
                (1.6 if axis == "X" else 3.1, 3.1 if axis == "X" else 1.6, 0.35))
        # top landing
        add_box(bm, pos(LRUN+1.6, 0, FLOOR_TOP["upper"]-0.175),
                (1.6 if axis == "X" else 3.1, 3.1 if axis == "X" else 1.6, 0.35))
        new_obj(f"CircEsc_{cname}", bm, MAT_ESC)

    # ---- stairs: straight run per flight, 25 steps ----
    if "stairs" in types:
        bm = bmesh.new()
        perp_off = 2.6 if "esc" in types else 0.0
        for z0, a0, a1 in [(FLOOR_TOP["lower"], -LRUN-0.8, -0.8),
                           (FLOOR_TOP["intermediate"], 0.8, LRUN+0.8)]:
            for i in range(STEPS):
                along = a0 + (i+0.5)*TREAD
                z = z0 + (i+0.5)*RISER
                add_box(bm, pos(along, perp_off, z),
                        (TREAD+0.02 if axis == "X" else STAIR_W,
                         STAIR_W if axis == "X" else TREAD+0.02,
                         RISER))
            add_box(bm, pos(a0-0.5, perp_off, z0-0.15),
                    (1.0 if axis == "X" else STAIR_W,
                     STAIR_W if axis == "X" else 1.0, 0.3))
        # middle + top landings for stairs
        add_box(bm, pos(0, perp_off, FLOOR_TOP["intermediate"]-0.15),
                (1.0 if axis == "X" else STAIR_W,
                 STAIR_W if axis == "X" else 1.0, 0.3))
        add_box(bm, pos(LRUN+1.5, perp_off, FLOOR_TOP["upper"]-0.15),
                (1.0 if axis == "X" else STAIR_W,
                 STAIR_W if axis == "X" else 1.0, 0.3))
        new_obj(f"CircStairs_{cname}", bm, MAT_ST)

    # ---- elevator: full-height shaft ----
    if "elev" in types:
        bm = bmesh.new()
        perp_off = -3.6 if "esc" in types else 0.0
        h = FLOOR_TOP["upper"] + 0.6 - (-0.3)
        add_box(bm, pos(0, perp_off, -0.3 + h/2),
                (2.4, 2.4, h))
        new_obj(f"CircElev_{cname}", bm, MAT_EL)

    report.append(f"{cname}: types={types} axis={axis}")

bpy.ops.wm.save_mainfile()
print("\n".join(report))
print("CIRC_DONE")