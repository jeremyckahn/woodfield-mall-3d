#!/usr/bin/env python3
"""Phase 2: filter, align levels (Umeyama), scale to meters, emit final JSON."""
import json, math, cmath

OUT = "/home/jeremyckahn/.hermes/cache/scratch/woodfield/"
raw = json.load(open(OUT + "levels_raw.json"))

VIEWBOX = {"upper": (0, 0, 2810.59, 2811.80),
           "lower": (0, 0, 1443.64, 1496.99),
           "intermediate": (0, 0, 2408.57, 2627.86)}
ANCHORS = {"macys": "Macy's", "jcp": "JCPenney", "nordstrom": "Nordstrom",
           "primark": "Primark", "apple": "Apple"}

def anchor_key(owner):
    if not owner: return None
    o = owner.lower()
    for k in ANCHORS:
        if k in o: return k
    return None

def centroid(pts):
    n = len(pts)
    return (sum(p[0] for p in pts)/n, sum(p[1] for p in pts)/n)

def rdp(points, eps):
    """Douglas-Peucker simplify; points list of (x,y), closed loop handled
    by anchoring on point 0 and both halves."""
    if len(points) < 3: return points
    def perp(p, a, b):
        ax, ay = a; bx, by = b; px, py = p
        dx, dy = bx-ax, by-ay
        L = math.hypot(dx, dy)
        if L == 0: return math.hypot(px-ax, py-ay)
        return abs(dy*(px-ax) - dx*(py-ay))/L
    def simp(seg):
        if len(seg) < 3: return seg
        d, idx = 0.0, 0
        for j in range(1, len(seg)-1):
            dd = perp(seg[j], seg[0], seg[-1])
            if dd > d: d, idx = dd, j
        if d > eps:
            return simp(seg[:idx+1])[:-1] + simp(seg[idx:])
        return [seg[0], seg[-1]]
    # split closed loop at farthest pair approximation: use point 0 + midpoint
    half = len(points)//2
    a = simp(points[:half+1])[:-1]
    b = simp(points[half:] + [points[0]])[:-1]
    return a + b

def classify(shapes, vb):
    """Filter outliers/deco; return (walls, markers)."""
    vx, vy, vw, vh = vb
    mx, my = vw*0.25, vh*0.25
    walls, markers = [], []
    for s in shapes:
        owner = s.get("owner") or ""
        pts = s["pts"]
        if len(pts) < 3: continue
        c = centroid(pts)
        if not (vx-mx <= c[0] <= vx+vw+mx and vy-my <= c[1] <= vy+vh+my):
            continue  # outside canvas
        if re_deco(owner): continue
        kind = s.get("kind")
        if "icon" in owner.lower() or kind in ("icon", "marker"):
            markers.append(s); continue
        if kind == "tenant" and s.get("fill") and s.get("closed"):
            walls.append(s)
    return walls, markers

def re_deco(owner):
    if not owner: return False
    return bool(re.search(r'-(name|logo)-', owner)) or "Shop_logo" in owner \
        or "legend" in owner.lower() or owner.startswith("Image1")

import re

def umeyama(ref_pts, tgt_pts):
    """Similarity map tgt->ref. Returns (a_complex, t_complex, rms)."""
    P = [complex(x, y) for x, y in ref_pts]
    Q = [complex(x, y) for x, y in tgt_pts]
    n = len(P)
    muP = sum(P)/n; muQ = sum(Q)/n
    num = sum((p-muP)*( (q-muQ).conjugate() ) for p, q in zip(P, Q))
    den = sum(abs(q-muQ)**2 for q in Q)
    a = num/den
    t = muP - a*muQ
    rms = math.sqrt(sum(abs(p-(a*q+t))**2 for p, q in zip(P, Q))/n)
    return a, t, rms

def apply_sim(a, t, pts):
    out = []
    for x, y in pts:
        w = a*complex(x, y) + t
        out.append((w.real, w.imag))
    return out

# ---- collect anchor centroids per level (walls+markers, filtered) ----
anch = {}
walls_all = {}
markers_all = {}
for lvl, shapes in raw.items():
    w, m = classify(shapes, VIEWBOX[lvl])
    walls_all[lvl], markers_all[lvl] = w, m
    acc = {}
    for s in w + m:
        k = anchor_key(s.get("owner"))
        if k: acc.setdefault(k, []).extend(s["pts"])
    anch[lvl] = {k: centroid(v) for k, v in acc.items()}
    print(lvl, "walls:", len(w), "markers:", len(m), "anchors:", sorted(anch[lvl]))

# ---- align lower & intermediate into upper frame ----
transforms = {"upper": (1+0j, 0j, 0.0)}
for lvl, pairs in [("lower", ["macys", "jcp", "nordstrom"]),
                   ("intermediate", ["macys", "primark"])]:
    ref = [anch["upper"][k] for k in pairs if k in anch["upper"] and k in anch[lvl]]
    tgt = [anch[lvl][k] for k in pairs if k in anch["upper"] and k in anch[lvl]]
    if len(ref) < 2:
        print(lvl, "!! not enough anchor pairs, identity"); continue
    a, t, rms = umeyama(ref, tgt)
    # rms is in target units; express relative to anchor spread
    spread = max(math.dist(ref[0], ref[-1]), 1e-9)
    print(f"{lvl}: scale={abs(a):.4f} rot={math.degrees(cmath.phase(a)):.2f}deg "
          f"rms={rms:.1f}u ({100*rms/spread:.2f}% of anchor spread)")
    transforms[lvl] = (a, t, rms)

# ---- metric scale from upper level bbox ----
def bbox(shapes):
    xs = [p[0] for s in shapes for p in s["pts"]]
    ys = [p[1] for s in shapes for p in s["pts"]]
    return min(xs), min(ys), max(xs), max(ys)

# transform all shapes into upper frame first
final = {}
for lvl in raw:
    a, t, _ = transforms[lvl]
    out_w, out_m = [], []
    for s in walls_all[lvl]:
        s2 = dict(s); s2["pts"] = apply_sim(a, t, s["pts"]); out_w.append(s2)
    for s in markers_all[lvl]:
        s2 = dict(s); s2["pts"] = apply_sim(a, t, s["pts"]); out_m.append(s2)
    final[lvl] = (out_w, out_m)

# ---- building envelope clip: upper level walls define it; +12% margin ----
ex0, ey0, ex1, ey1 = bbox(final["upper"][0])
mw, mh = (ex1-ex0)*0.12, (ey1-ey0)*0.12
def in_env(pts):
    c = centroid(pts)
    return (ex0-mw <= c[0] <= ex1+mw) and (ey0-mh <= c[1] <= ey1+mh)
for lvl in final:
    w, m = final[lvl]
    kept = [s for s in w if in_env(s["pts"])]
    print(f"{lvl}: envelope clip {len(w)} -> {len(kept)} wall loops")
    final[lvl] = (kept, m)

x0, y0, x1, y1 = bbox(final["upper"][0])
long_u = max(x1-x0, y1-y0)
LONG_M = 640.0
k = LONG_M/long_u
cx, cy = (x0+x1)/2, (y0+y1)/2
print(f"upper bbox {x1-x0:.0f} x {y1-y0:.0f} u -> long axis {LONG_M} m; k={k:.4f} m/u")

result = {"meta": {"long_axis_m": LONG_M, "m_per_unit_upper": k,
                   "align": {lvl: {"scale": abs(transforms[lvl][0]),
                                   "rot_deg": math.degrees(cmath.phase(transforms[lvl][0])),
                                   "rms": transforms[lvl][2]} for lvl in transforms}},
          "levels": {}}
DARK = {"#2d2926", "#231f20", "#1a1a1a", "#000000", "#2d2926ff"}

def dedup(walls):
    """Merge near-identical loops (fill polygon + stroke rings) per owner."""
    by_owner = {}
    for s in walls: by_owner.setdefault(s.get("owner"), []).append(s)
    kept = []
    for owner, shapes in by_owner.items():
        clusters = []
        for s in shapes:
            xs = [p[0] for p in s["pts"]]; ys = [p[1] for p in s["pts"]]
            bb = (min(xs), min(ys), max(xs), max(ys))
            for cl, cbb in clusters:
                if (abs(bb[0]-cbb[0]) < 3 and abs(bb[1]-cbb[1]) < 3
                        and abs(bb[2]-cbb[2]) < 3 and abs(bb[3]-cbb[3]) < 3):
                    cl.append(s); break
            else:
                clusters.append(([s], bb))
        for cl, _ in clusters:
            pick = next((x for x in cl if (x.get("fill") or "").lower() not in DARK), cl[0])
            kept.append(pick)
    return kept
for lvl in ["lower", "intermediate", "upper"]:
    w, m = final[lvl]
    def conv(shapes, kind):
        out = []
        for s in shapes:
            pts = [((x-cx)*k, -(y-cy)*k) for x, y in s["pts"]]  # Y flip, center
            per = sum(math.dist(pts[i], pts[(i+1) % len(pts)]) for i in range(len(pts)))
            if kind == "wall" and per < 5.0:
                continue  # icon-sized junk
            if len(pts) > 300:
                pts = rdp(pts, 0.25)
            out.append({"owner": s.get("owner"), "kind": kind,
                        "fill": s.get("fill"), "pts": [[round(x, 3), round(y, 3)] for x, y in pts]})
        return out
    walls = conv(w, "wall"); marks = conv(m, "marker")
    walls = dedup(walls)
    bx0, by0, bx1, by1 = bbox(walls) if walls else (0, 0, 0, 0)
    result["levels"][lvl] = {"walls": walls, "markers": marks,
                             "bbox_m": [round(bx0, 1), round(by0, 1), round(bx1, 1), round(by1, 1)]}
    print(f"{lvl}: {len(walls)} wall loops, {len(marks)} markers, "
          f"bbox {bx1-bx0:.0f} x {by1-by0:.0f} m")

json.dump(result, open(OUT + "woodfield_normalized.json", "w"))
import os
print("saved woodfield_normalized.json", os.path.getsize(OUT + "woodfield_normalized.json"), "bytes")

# sanity: anchor extents in meters
for lvl in ["upper", "lower", "intermediate"]:
    for s in result["levels"][lvl]["walls"]:
        pass
    acc = {}
    for s in result["levels"][lvl]["walls"]:
        o = (s.get("owner") or "").lower()
        for a in ["macys", "jcp", "nordstrom", "primark", "apple"]:
            if a in o: acc.setdefault(a, []).extend(s["pts"])
    for a, pts in sorted(acc.items()):
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        print(f"  {lvl} {a}: {max(xs)-min(xs):.0f} x {max(ys)-min(ys):.0f} m")