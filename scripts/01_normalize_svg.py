#!/usr/bin/env python3
"""Normalize Woodfield Mall level SVGs into aligned, metric polylines.

Output JSON per level:
  shapes: [{owner, kind, closed, fill, pts:[[x,y(z-flipped meters)]]}]
Alignment: similarity transform per level via shared anchor centroids,
reference frame = Upper Level. Y is flipped (SVG down -> Blender up=north).
Scale: upper level long axis mapped to ASSUMED_LONG_AXIS_M meters.
"""
import json, math, re, sys
import xml.etree.ElementTree as ET

D = "/home/jeremyckahn/woodfield-mall/"
OUT = "/home/jeremyckahn/.hermes/cache/scratch/woodfield/"
SVGNS = "{http://www.w3.org/2000/svg}"
ASSUMED_LONG_AXIS_M = 640.0

LEVELS = {
    "upper": D + "woodfield_upper_level.svg",
    "lower": D + "woodfield_lower_level.svg",
    "intermediate": D + "woodfield_intermediate_level.svg",
}
ANCHOR_KEYS = ["macys", "jcp", "penney", "nordstrom", "primark", "apple"]

# ---------- 2D affine helpers ----------
def mat_mul(m1, m2):
    a1,b1,c1,d1,e1,f1 = m1; a2,b2,c2,d2,e2,f2 = m2
    return (a1*a2+c1*b1, b1*a2+d1*b1, a1*c2+c1*d2, b1*c2+d1*d2,
            a1*e2+c1*f2+e1, b1*e2+d1*f2+f1)

def apply_pt(m, x, y):
    a,b,c,d,e,f = m
    return (a*x + c*y + e, b*x + d*y + f)

def parse_transform(s):
    if not s: return (1,0,0,1,0,0)
    m = (1,0,0,1,0,0)
    for name, args in re.findall(r'(translate|scale|matrix|rotate)\s*\(([^)]*)\)', s):
        nums = [float(x) for x in re.findall(r'-?\d*\.?\d+(?:[eE][-+]?\d+)?', args)]
        if name == "translate":
            t = (1,0,0,1, nums[0], nums[1] if len(nums)>1 else 0)
        elif name == "scale":
            sx = nums[0]; sy = nums[1] if len(nums)>1 else sx
            t = (sx,0,0,sy,0,0)
        elif name == "matrix" and len(nums) >= 6:
            t = tuple(nums[:6])
        elif name == "rotate":
            r = math.radians(nums[0]); sx = math.cos(r); sy = math.sin(r)
            t = (sx, sy, -sy, sx, 0, 0)
            if len(nums) == 3:  # rotate about point
                cx, cy = nums[1], nums[2]
                t = mat_mul((1,0,0,1,cx,cy), mat_mul(t, (1,0,0,1,-cx,-cy)))
        else:
            continue
        m = mat_mul(m, t)
    return m

# ---------- path flattening ----------
def flatten_path(d, m, step=10):
    """Return list of polylines [[(x,y),...],...] with transforms applied."""
    toks = re.findall(r'[MmLlHhVvZzCcSsQqTtAa]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?', d)
    polys = []; cur = []; i = 0
    px = py = 0.0          # current point
    sx = sy = 0.0          # subpath start
    lcx = lcy = 0.0        # last cubic ctrl (for S)
    lqx = lqy = 0.0        # last quad ctrl (for T)
    cmd = None
    def A(x, y):  # absolute apply
        return apply_pt(m, x, y)
    def num():
        nonlocal i
        v = float(toks[i]); i += 1; return v
    while i < len(toks):
        t = toks[i]
        if re.match(r'[A-Za-z]', t):
            cmd = t; i += 1
        if cmd is None: break
        c = cmd
        if c == 'Z' or c == 'z':
            if len(cur) > 1:
                cur.append(cur[0])
                polys.append(cur)
            cur = []
            px, py = sx, sy
            continue
        if c in 'Mm':
            x, y = num(), num()
            if c == 'm': x += px; y += py
            if cur: polys.append(cur)
            cur = [A(x, y)]; px, py = x, y; sx, sy = x, y
            c = 'L' if c == 'M' else 'l'
            cmd = c
            continue
        if c in 'Ll':
            x, y = num(), num()
            if c == 'l': x += px; y += py
            cur.append(A(x, y)); px, py = x, y; continue
        if c in 'Hh':
            x = num()
            if c == 'h': x += px
            cur.append(A(x, py)); px = x; continue
        if c in 'Vv':
            y = num()
            if c == 'v': y += py
            cur.append(A(px, y)); py = y; continue
        if c in 'CcSs':
            if c in 'Cc':
                x1, y1 = num(), num(); x2, y2 = num(), num()
            else:
                x1 = 2*px - lcx; y1 = 2*py - lcy
                x2, y2 = num(), num()
            x, y = num(), num()
            if c in 'cs': x1 += px; y1 += py; x2 += px; y2 += py; x += px; y += py
            for k in range(1, step+1):
                tt = k/step
                bx = ((1-tt)**3)*px + 3*((1-tt)**2)*tt*x1 + 3*(1-tt)*(tt**2)*x2 + (tt**3)*x
                by = ((1-tt)**3)*py + 3*((1-tt)**2)*tt*y1 + 3*(1-tt)*(tt**2)*y2 + (tt**3)*y
                cur.append(A(bx, by))
            lcx, lcy = x2, y2; px, py = x, y; continue
        if c in 'QqTt':
            if c in 'Qq':
                x1, y1 = num(), num()
            else:
                x1 = 2*px - lqx; y1 = 2*py - lqy
            x, y = num(), num()
            if c in 'qt': x1 += px; y1 += py; x += px; y += py
            for k in range(1, step+1):
                tt = k/step
                bx = ((1-tt)**2)*px + 2*(1-tt)*tt*x1 + (tt**2)*x
                by = ((1-tt)**2)*py + 2*(1-tt)*tt*y1 + (tt**2)*y
                cur.append(A(bx, by))
            lqx, lqy = x1, y1; px, py = x, y; continue
        if c in 'Aa':
            rx, ry = num(), num(); rot = num(); laf = num(); sf = num()
            x, y = num(), num()
            if c == 'a': x += px; y += py
            cur.extend(arc_to_points(px, py, rx, ry, rot, laf, sf, x, y, m, step))
            px, py = x, y; continue
        i += 1  # unknown token
    if len(cur) > 1: polys.append(cur)
    return polys

def arc_to_points(x1, y1, rx, ry, rot_deg, laf, sf, x2, y2, m, step):
    """Endpoint->center arc conversion, sampled to polyline (absolute pts)."""
    if rx == 0 or ry == 0:
        return [apply_pt(m, x2, y2)]
    rot = math.radians(rot_deg % 360)
    cos_r, sin_r = math.cos(rot), math.sin(rot)
    dx2, dy2 = (x1-x2)/2, (y1-y2)/2
    x1p = cos_r*dx2 + sin_r*dy2
    y1p = -sin_r*dx2 + cos_r*dy2
    lam = (x1p*x1p)/(rx*rx) + (y1p*y1p)/(ry*ry)
    if lam > 1:
        s = math.sqrt(lam); rx *= s; ry *= s
    num = rx*rx*ry*ry - rx*rx*y1p*y1p - ry*ry*x1p*x1p
    den = rx*rx*y1p*y1p + ry*ry*x1p*x1p
    co = 0.0 if den == 0 else max(0.0, num/den)
    sq = math.sqrt(co)
    if laf == sf: sq = -sq
    cxp = sq * rx * y1p / ry
    cyp = -sq * ry * x1p / rx
    cx = cos_r*cxp - sin_r*cyp + (x1+x2)/2
    cy = sin_r*cxp + cos_r*cyp + (y1+y2)/2
    def ang(ux, uy, vx, vy):
        dp = ux*vx + uy*vy
        ln = math.sqrt((ux*ux+uy*uy)*(vx*vx+vy*vy))
        if ln == 0: return 0.0
        d = max(-1.0, min(1.0, dp/ln))
        a = math.acos(d)
        return -a if (ux*vy - uy*vx) < 0 else a
    th1 = ang(1, 0, (x1p-cxp)/rx, (y1p-cyp)/ry)
    dth = ang((x1p-cxp)/rx, (y1p-cyp)/ry, (-x1p-cxp)/rx, (-y1p-cyp)/ry)
    if not sf and dth > 0: dth -= 2*math.pi
    if sf and dth < 0: dth += 2*math.pi
    pts = []
    n = max(4, step)
    for k in range(1, n+1):
        th = th1 + dth*k/n
        ux = cx + rx*math.cos(th)*cos_r - ry*math.sin(th)*sin_r
        uy = cy + rx*math.cos(th)*sin_r + ry*math.sin(th)*cos_r
        pts.append(apply_pt(m, ux, uy))
    return pts

# ---------- element parsing ----------
def get_fill(el):
    f = el.get("fill")
    if f and f != "none": return f
    st = el.get("style", "")
    mm = re.search(r'fill:\s*([^;"\s]+)', st)
    if mm and mm.group(1) != "none": return mm.group(1)
    return None

def parse_level(path, level):
    tree = ET.parse(path)
    root = tree.getroot()
    shapes = []
    def walk(el, mat, owner):
        tag = el.tag.replace(SVGNS, "")
        if tag == "g":
            mat = mat_mul(mat, parse_transform(el.get("transform")))
            gid = el.get("id", "")
            new_owner = owner
            if gid and not gid.startswith("g-POLY") and gid != "Background_map":
                if not re.search(r'-(name|logo)-', gid):
                    new_owner = gid
            for ch in el: walk(ch, mat, new_owner)
            return
        if tag == "svg":
            for ch in el: walk(ch, mat, owner)
            return
        pts = None; closed = True; kind = "tenant"
        if tag in ("polygon", "polyline"):
            nums = [float(x) for x in re.findall(r'-?\d*\.?\d+(?:[eE][-+]?\d+)?', el.get("points", ""))]
            pts = [apply_pt(mat, nums[i], nums[i+1]) for i in range(0, len(nums)-1, 2)]
            closed = (tag == "polygon")
        elif tag == "rect":
            try:
                x = float(el.get("x", 0)); y = float(el.get("y", 0))
                w = float(el.get("width", 0)); h = float(el.get("height", 0))
            except ValueError:
                return
            if w <= 0 or h <= 0: return
            pts = [apply_pt(mat, x, y), apply_pt(mat, x+w, y),
                   apply_pt(mat, x+w, y+h), apply_pt(mat, x, y+h)]
        elif tag == "circle":
            cx = float(el.get("cx", 0)); cy = float(el.get("cy", 0)); r = float(el.get("r", 0))
            if r <= 0: return
            pts = [apply_pt(mat, cx + r*math.cos(t*math.pi/8), cy + r*math.sin(t*math.pi/8))
                   for t in range(16)]
            kind = "icon" if (owner or "").lower().find("icon") >= 0 or r < 12 else "marker"
        elif tag == "path":
            polys = flatten_path(el.get("d", ""), mat)
            for p in polys:
                shapes.append(dict(owner=owner, kind=kind, closed=True,
                                   fill=get_fill(el), pts=p))
            return
        else:
            return
        if pts and len(pts) >= 3:
            shapes.append(dict(owner=owner, kind=kind, closed=closed,
                               fill=get_fill(el), pts=pts))
    for ch in root: walk(ch, (1,0,0,1,0,0), None)
    return shapes

def anchor_of(owner):
    if not owner: return None
    o = owner.lower()
    for a in ANCHOR_KEYS:
        if a in o: return a
    return None

def centroid(pts):
    n = len(pts)
    return (sum(p[0] for p in pts)/n, sum(p[1] for p in pts)/n)

# ---------- run ----------
data = {}
for lvl, path in LEVELS.items():
    shapes = parse_level(path, lvl)
    data[lvl] = shapes
    xs = [p[0] for s in shapes for p in s["pts"]]
    ys = [p[1] for s in shapes for p in s["pts"]]
    owners = {}
    for s in shapes:
        a = anchor_of(s["owner"])
        if a: owners.setdefault(a, []).extend(s["pts"])
    print(f"{lvl}: {len(shapes)} shapes, bbox x[{min(xs):.0f},{max(xs):.0f}] y[{min(ys):.0f},{max(ys):.0f}]")
    for a, pts in sorted(owners.items()):
        c = centroid(pts)
        xs2 = [p[0] for p in pts]; ys2 = [p[1] for p in pts]
        print(f"   anchor {a}: n={len(pts)} centroid=({c[0]:.0f},{c[1]:.0f}) "
              f"ext=({max(xs2)-min(xs2):.0f}x{max(ys2)-min(ys2):.0f})")

json.dump({k: v for k, v in data.items()}, open(OUT + "levels_raw.json", "w"))
print("saved levels_raw.json")