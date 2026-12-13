#!/usr/bin/env python3
"""Build Woodfield Mall blockout in Blender from normalized JSON.
Run inside Blender: exec(open('/home/jeremyckahn/.hermes/cache/scratch/woodfield/build_blender.py').read())
"""
import bpy, bmesh, json, math, os
from mathutils import Vector

DATA_PATH = "/home/jeremyckahn/.hermes/cache/scratch/woodfield/woodfield_normalized.json"
OUT_BLEND = "/home/jeremyckahn/woodfield-mall/woodfield_blockout.blend"
DATA = json.load(open(DATA_PATH))

FLOOR_H = 4.5          # floor-to-floor, m
WALL_H = 3.4           # wall height, m
WALL_T = 0.3           # wall thickness, m
LEVEL_Z = {"lower": 0.0, "intermediate": FLOOR_H, "upper": 2*FLOOR_H}
Z_ORDER = ["lower", "intermediate", "upper"]

# ---------- scene reset ----------
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
for block_list in (bpy.data.meshes, bpy.data.curves, bpy.data.materials):
    for b in list(block_list):
        if b.users == 0: block_list.remove(b)

def hex_to_rgb(h):
    h = (h or "#cccccc").lstrip("#")
    if len(h) == 3: h = "".join(c*2 for c in h)
    try:
        r, g, b = int(h[0:2], 16)/255, int(h[2:4], 16)/255, int(h[4:6], 16)/255
    except ValueError:
        r = g = b = 0.7
    # sRGB -> linear approx
    def lin(c): return c/12.92 if c <= 0.04045 else ((c+0.055)/1.055)**2.4
    return (lin(r), lin(g), lin(b), 1.0)

_mat_cache = {}
def get_mat(name, hexcolor):
    if name in _mat_cache: return _mat_cache[name]
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = hex_to_rgb(hexcolor)
        bsdf.inputs["Roughness"].default_value = 0.85
    _mat_cache[name] = m
    return m

MARK_COLORS = [("restroom", "#3d85c6"), ("nursing", "#3d85c6"),
               ("escalator", "#e69138"), ("elevator", "#8e7cc3"),
               ("stairs", "#6aa84f"), ("info", "#f1c232")]
def marker_color(owner):
    o = (owner or "").lower()
    for k, c in MARK_COLORS:
        if k in o: return c
    return "#f6b26b"

report = []
DP = "Dining_Pavilion-Upper_Level"   # region label, not a walled suite
for lvl in Z_ORDER:
    ld = DATA["levels"][lvl]
    zbase = LEVEL_Z[lvl]
    walls = [w for w in ld["walls"] if w.get("owner") != DP]
    markers = ld["markers"]

    # ---- walls: one curve object, poly splines, bevel+extrude ----
    cu = bpy.data.curves.new(f"Walls_{lvl}", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = WALL_T/2
    cu.bevel_resolution = 1
    cu.extrude = WALL_H/2
    cu.materials.append(get_mat(f"wall_{lvl}", "#4a463c"))
    n_pts = 0
    for w in walls:
        pts = w["pts"]
        if len(pts) < 3: continue
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts)-1)
        flat = []
        for x, y in pts: flat += [x, y, 0.0, 1.0]
        sp.points.foreach_set("co", flat)
        sp.use_cyclic_u = True
        n_pts += len(pts)
    ob = bpy.data.objects.new(f"Walls_{lvl}", cu)
    ob.location = (0, 0, zbase + 0.15 + WALL_H/2)
    bpy.context.collection.objects.link(ob)

    # ---- floor pads: one ngon face per suite loop, colored by SVG fill ----
    bm = bmesh.new()
    filled = 0
    pairs = []  # (face, fill-key) in creation order
    for w in walls:
        pts = w["pts"]
        if len(pts) < 3: continue
        try:
            verts = [bm.verts.new((x, y, 0)) for x, y in pts]
            face = bm.faces.new(verts)
            pairs.append((face, (w.get("fill") or "#c9c5bb").lower()))
            filled += 1
        except ValueError:
            for v in verts: bm.verts.remove(v)
    mesh = bpy.data.meshes.new(f"Pads_{lvl}")
    bm.to_mesh(mesh); bm.free()
    pad = bpy.data.objects.new(f"Pads_{lvl}", mesh)
    pad.location = (0, 0, zbase + 0.12)
    bpy.context.collection.objects.link(pad)
    mats_ordered = []
    for _, key in pairs:
        if key not in mats_ordered: mats_ordered.append(key)
    for key in mats_ordered:
        mesh.materials.append(get_mat("fill_" + key.replace("#", ""), key))
    idx_map = {key: i for i, key in enumerate(mats_ordered)}
    for i, (_, key) in enumerate(pairs):
        if i < len(mesh.polygons):
            mesh.polygons[i].material_index = idx_map[key]

    # ---- markers: cluster shapes by owner -> cylinder instances ----
    clusters = {}
    for m in markers:
        clusters.setdefault(m.get("owner") or "icon", []).extend(m["pts"])
    by_color = {}
    for owner, pts in clusters.items():
        cx = sum(p[0] for p in pts)/len(pts)
        cy = sum(p[1] for p in pts)/len(pts)
        by_color.setdefault(marker_color(owner), []).append((cx, cy))
    n_mark = 0
    for color, positions in by_color.items():
        mesh = bpy.data.meshes.new(f"MarkMesh_{lvl}_{color[1:]}")
        bm2 = bmesh.new()
        bmesh.ops.create_circle(bm2, cap_ends=True, radius=1.4, segments=12)
        bmesh.ops.translate(bm2, verts=bm2.verts, vec=(0, 0, 0.25))
        bm2.to_mesh(mesh); bm2.free()
        mesh.materials.append(get_mat("mark_" + color, color))
        for cx, cy in positions:
            obm = bpy.data.objects.new(f"Mark_{lvl}_{n_mark}", mesh)
            obm.location = (cx, cy, zbase + 0.15)
            bpy.context.collection.objects.link(obm)
            n_mark += 1
    report.append(f"{lvl}: {len(walls)} wall loops ({n_pts} pts), "
                  f"{filled} pad tris, {n_mark} markers, z={zbase}")

# ---------- ground ----------
bpy.ops.mesh.primitive_plane_add(size=1400, location=(0, 0, -0.6))
gnd = bpy.context.active_object
gnd.name = "Ground"
gnd.data.materials.append(get_mat("ground", "#4a4a48"))

# ---------- light + world ----------
sun_data = bpy.data.lights.new("Sun", "SUN")
sun_data.energy = 3.0
sun_data.angle = math.radians(2)
sun = bpy.data.objects.new("Sun", sun_data)
sun.rotation_euler = (math.radians(48), 0, math.radians(35))
bpy.context.collection.objects.link(sun)
world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
bpy.context.scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
if bg:
    bg.inputs[0].default_value = (0.45, 0.62, 0.85, 1)
    bg.inputs[1].default_value = 0.7

# ---------- camera ----------
cam_data = bpy.data.cameras.new("Cam")
cam_data.lens = 38
cam = bpy.data.objects.new("Cam", cam_data)
cam.location = (560, -620, 430)
bpy.context.collection.objects.link(cam)
bpy.context.scene.camera = cam
tgt = bpy.data.objects.new("CamTarget", None)
tgt.location = (0, 0, 4)
bpy.context.collection.objects.link(tgt)
con = cam.constraints.new("TRACK_TO")
con.target = tgt
con.track_axis = "TRACK_NEGATIVE_Z"
con.up_axis = "UP_Y"

# ---------- render settings + save ----------
scn = bpy.context.scene
for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "GREASE_PENCIL"):
    try:
        scn.render.engine = eng; break
    except Exception:
        continue
scn.render.resolution_x = 1600
scn.render.resolution_y = 1000
scn.render.filepath = "/home/jeremyckahn/woodfield-mall/render_persp.png"
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
report.append("engine=" + scn.render.engine)
report.append("saved " + OUT_BLEND)
print("\n".join(report))
print("DONE_BUILD")