#!/usr/bin/env python3
"""Walkability audit + game-shell geometry generation.

1. Rebuild suite masks (S), plate masks P8 (closing R=8) and P2 (R=2).
2. Audit: corridor connectivity per level, suite frontage coverage,
   entrance mouths (D = P8 & ~P2 components touching plate exterior).
3. Generate: facade segments (lower plate boundary, gaps at entrances),
   roof rects, column positions under elevated plates + core-pad corners.
Writes game_ready.json + prints report.
"""
import json, math, time
from collections import deque

D = "/home/jeremyckahn/woodfield-mall/"
OUT = D + "game_ready.json"
CELL = 2.0
MARGIN = 12.0
R_PLATE = 12
R_SMALL = 2
GRID_STEP = 30.0     # column grid under elevated plates
GAP_RADIUS = 7.0     # facade opening half-width at entrance mouths

data = json.load(open(D + "woodfield_normalized.json"))
slabs = json.load(open(D + "corridor_slabs.json"))
levels = ["lower", "intermediate", "upper"]

gx0 = gy0 = gx1 = gy1 = None
for lvl in levels:
    for w in data["levels"][lvl]["walls"]:
        for x, y in w["pts"]:
            gx0 = x if gx0 is None else min(gx0, x)
            gy0 = y if gy0 is None else min(gy0, y)
            gx1 = x if gx1 is None else max(gx1, x)
            gy1 = y if gy1 is None else max(gy1, y)
gx0 -= MARGIN; gy0 -= MARGIN; gx1 += MARGIN; gy1 += MARGIN
COLS = int((gx1-gx0)/CELL)+1
ROWS = int((gy1-gy0)/CELL)+1
N = COLS*ROWS
print(f"grid {COLS}x{ROWS}")

def pip(px, py, pts):
    inside = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]; x2, y2 = pts[(i+1) % n]
        if (y1 > py) != (y2 > py):
            xin = x1 + (py-y1)*(x2-x1)/(y2-y1)
            if px < xin:
                inside = not inside
    return inside

def win_max(src, dst, r, horizontal):
    n_row = COLS if horizontal else ROWS
    n_col = ROWS if horizontal else COLS
    for a in range(n_col):
        pre = [0]*(n_row+1)
        for b in range(n_row):
            i = (a*n_row+b) if horizontal else (b*n_col+a)
            pre[b+1] = pre[b] + (1 if src[i] else 0)
        for b in range(n_row):
            lo = max(0, b-r); hi = min(n_row-1, b+r)
            i = (a*n_row+b) if horizontal else (b*n_col+a)
            dst[i] = 1 if pre[hi+1]-pre[lo] > 0 else 0

def win_min(src, dst, r, horizontal):
    n_row = COLS if horizontal else ROWS
    n_col = ROWS if horizontal else COLS
    for a in range(n_col):
        pre = [0]*(n_row+1)
        for b in range(n_row):
            i = (a*n_row+b) if horizontal else (b*n_col+a)
            pre[b+1] = pre[b] + (1 if src[i] else 0)
        for b in range(n_row):
            lo = max(0, b-r); hi = min(n_row-1, b+r)
            i = (a*n_row+b) if horizontal else (b*n_col+a)
            span = hi-lo+1
            dst[i] = 1 if pre[hi+1]-pre[lo] == span else 0

def closing(src, r):
    dil = bytearray(N); er = bytearray(N)
    win_max(src, dil, r, True); win_max(dil, dil, r, False)
    win_min(dil, er, r, True); win_min(er, er, r, False)
    return er

def suite_mask(walls):
    m = bytearray(N)
    for w in walls:
        # region-label polygons (e.g. the Dining_Pavilion outline) are open
        # floor, not walled suites — exclude from the suite mask
        if (w.get("owner") or "") == "Dining_Pavilion-Upper_Level":
            continue
        pts = w["pts"]
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        c0 = max(0, int((min(xs)-gx0)/CELL)); c1 = min(COLS-1, int((max(xs)-gx0)/CELL))
        r0 = max(0, int((min(ys)-gy0)/CELL)); r1 = min(ROWS-1, int((max(ys)-gy0)/CELL))
        for r in range(r0, r1+1):
            py = gy0 + (r+0.5)*CELL
            base = r*COLS
            for c in range(c0, c1+1):
                if pip(gx0+(c+0.5)*CELL, py, pts):
                    m[base+c] = 1
    return m

def cell_xy(i):
    r, c = divmod(i, COLS)
    return (gx0+(c+0.5)*CELL, gy0+(r+0.5)*CELL)

t0 = time.time()
masks = {}
for lvl in levels:
    S = suite_mask(data["levels"][lvl]["walls"])
    P8 = closing(S, R_PLATE)
    P2 = closing(S, R_SMALL)
    masks[lvl] = (S, P8, P2)
    print(f"{lvl}: masks built {time.time()-t0:.1f}s")

# intermediate level is a real floor but source data only mapped its
# anchors -> use the upper-level plate as footprint proxy
S_i, _, P2_i = masks["intermediate"]
P8_up = masks["upper"][1]
masks["intermediate"] = (S_i, P8_up, P2_i)
print("intermediate: using upper-level plate as footprint proxy")

# keep original lower outline for facade tracing (before dining-court pad)
P8_LO_ORIG = bytearray(masks["lower"][1])

# The NW-wing dining court (two restaurant rows facing a food-court aisle,
# x[-206,-95] y[148,198]) opens onto the wing-tip void, so morphological
# closing can't plate it. Pad it explicitly on upper+lower.
DC = (-208, 146, -95, 200)
for lvl in ("upper", "lower"):
    Sx, Px, P2x = masks[lvl]
    Px2 = bytearray(Px)
    c0 = int((DC[0]-gx0)/CELL); c1 = int((DC[2]-gx0)/CELL)
    r0 = int((DC[1]-gy0)/CELL); r1 = int((DC[3]-gy0)/CELL)
    for r in range(max(0,r0), min(ROWS,r1+1)):
        for c in range(max(0,c0), min(COLS,c1+1)):
            Px2[r*COLS+c] = 1
    masks[lvl] = (Sx, Px2, P2x)
print("dining court padded:", DC)

# verify intermediate anchors sit inside the proxy plate
for w in data["levels"]["intermediate"]["walls"]:
    xs = [p[0] for p in w["pts"]]; ys = [p[1] for p in w["pts"]]
    cx = (min(xs)+max(xs))/2; cy = (min(ys)+max(ys))/2
    c = int((cx-gx0)/CELL); r = int((cy-gy0)/CELL)
    inside = P8_up[r*COLS+c] if 0 <= c < COLS and 0 <= r < ROWS else 0
    if not inside:
        print(f"  WARNING: intermediate anchor outside proxy plate: "
              f"{w.get('owner')} @ ({cx:.0f},{cy:.0f})")

# ---------- audit 1: corridor connectivity (on pinch-bridged corridor mask) ----------
report = {}
corr_comps = {}
corr_masks = {}
for lvl in levels:
    S, P8, P2 = masks[lvl]
    raw = bytearray(N)
    for i in range(N):
        raw[i] = 1 if (P8[i] and not S[i]) else 0
    C = closing(raw, 1)          # bridge pinches <= 4 m
    corr_masks[lvl] = C
    corr = [i for i in range(N) if C[i]]
    seen = bytearray(N)
    comps = []
    comp_id = [-1]*N
    for start in corr:
        if not seen[start]:
            cid = len(comps)
            dq = deque([start]); seen[start] = 1; n = 0
            while dq:
                i = dq.popleft(); n += 1; comp_id[i] = cid
                r, c = divmod(i, COLS)
                for nr in range(max(0,r-1), min(ROWS,r+2)):
                    for nc in range(max(0,c-1), min(COLS,c+2)):
                        if nr == r and nc == c: continue
                        j = nr*COLS+nc
                        if C[j] and not seen[j]:
                            seen[j] = 1; dq.append(j)
            comps.append(n)
    corr_comps[lvl] = comp_id
    comps_sorted = sorted(comps, reverse=True)
    total = len(corr)
    report[lvl] = {"corridor_cells": total, "components": len(comps),
                   "largest_pct": round(100*comps_sorted[0]/total, 1) if total else 0}
    print(f"{lvl}: corridor cells {total}, components {len(comps)}, "
          f"largest {report[lvl]['largest_pct']}%")

# component sizes + main component per level
comp_sizes = {}
for lvl in levels:
    sizes = {}
    for cid in corr_comps[lvl]:
        if cid >= 0:
            sizes[cid] = sizes.get(cid, 0) + 1
    comp_sizes[lvl] = sizes
    report[lvl]["components_detail"] = sorted(sizes.values(), reverse=True)[:8]

# ---------- plate rects per level (for slab rebuild) ----------
def plate_rects(P):
    rects = []
    for r in range(ROWS):
        base = r*COLS
        c = 0
        y0 = gy0 + r*CELL; y1 = y0 + CELL
        while c < COLS:
            if P[base+c]:
                c0 = c
                while c < COLS and P[base+c]:
                    c += 1
                rects.append([round(gx0+c0*CELL,2), round(y0,2),
                              round(gx0+c*CELL,2), round(y1,2)])
            else:
                c += 1
    return rects
report["plates"] = {lvl: plate_rects(masks[lvl][1]) for lvl in levels}
for lvl in levels:
    print(f"{lvl}: plate rects {len(report['plates'][lvl])}")

# ---------- audit 2: suite frontage ----------
for lvl in levels:
    S, P8, P2 = masks[lvl]
    C = corr_masks[lvl]
    nofront = []
    front_cids = {}   # owner -> set of component ids with frontage
    front_pos = {}    # owner -> first frontage cell xy
    for w in data["levels"][lvl]["walls"]:
        pts = w["pts"]
        owner = w.get("owner") or "?"
        # sample along edges every ~3m; collect ALL frontage components
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]; x2, y2 = pts[(i+1) % n]
            seg = math.hypot(x2-x1, y2-y1)
            steps = max(1, int(seg/3))
            for k in range(steps+1):
                px = x1 + (x2-x1)*k/steps; py = y1 + (y2-y1)*k/steps
                c = int((px-gx0)/CELL); r = int((py-gy0)/CELL)
                for rr in range(max(0,r-2), min(ROWS,r+3)):
                    for cc in range(max(0,c-2), min(COLS,c+3)):
                        j = rr*COLS+cc
                        if C[j]:
                            front_cids.setdefault(owner, set()).add(corr_comps[lvl][j])
                            front_pos.setdefault(owner,
                                [round(gx0+(cc+0.5)*CELL,1),
                                 round(gy0+(rr+0.5)*CELL,1)])
        if owner not in front_cids:
            nofront.append(owner)
    report[lvl]["no_frontage"] = nofront
    report[lvl]["front_cids"] = {k: sorted(v) for k, v in front_cids.items()}
    report[lvl]["front_pos"] = front_pos
    print(f"{lvl}: suites without corridor frontage: {len(nofront)} "
          f"{nofront[:6]}")

# ---------- audit 3: entrance mouths (lower level) ----------
S, P8, P2 = masks["lower"]
Dmask = bytearray(N)
for i in range(N):
    Dmask[i] = 1 if (P8[i] and not P2[i]) else 0
seen = bytearray(N)
mouths = []
entrance_comps = 0
for start in range(N):
    if Dmask[start] and not seen[start]:
        dq = deque([start]); seen[start] = 1; cells = []
        while dq:
            i = dq.popleft(); cells.append(i)
            r, c = divmod(i, COLS)
            for nr in range(max(0,r-1), min(ROWS,r+2)):
                for nc in range(max(0,c-1), min(COLS,c+2)):
                    j = nr*COLS+nc
                    if Dmask[j] and not seen[j]:
                        seen[j] = 1; dq.append(j)
        if len(cells) < 10: continue
        # exterior-adjacent cells of this component
        ext = []
        for i in cells:
            r, c = divmod(i, COLS)
            for nr in range(max(0,r-1), min(ROWS,r+2)):
                for nc in range(max(0,c-1), min(COLS,c+2)):
                    j = nr*COLS+nc
                    if not P8[j]:
                        ext.append(i); break
        if ext:
            entrance_comps += 1
            for i in ext:
                mouths.append(cell_xy(i))
print(f"entrance components: {entrance_comps}, mouth cells: {len(mouths)}")
# cluster mouths into entrance points (greedy, 12m)
ents = []
for mxy in mouths:
    placed = False
    for e in ents:
        if math.hypot(e[0]-mxy[0], e[1]-mxy[1]) < 12:
            placed = True; break
    if not placed:
        ents.append(list(mxy))
# merge clusters crudely: average nearby
merged = []
for e in ents:
    hit = None
    for m in merged:
        if math.hypot(m[0]-e[0], m[1]-e[1]) < 14:
            hit = m; break
    if hit:
        hit[0] = (hit[0]*(len(merged)-1+1) + e[0])  # rough average below
        # simple running mean
    else:
        merged.append([e[0], e[1], 1])
# redo merging properly
merged = []
for e in ents:
    hit = None
    for m in merged:
        if math.hypot(m[0]-e[0], m[1]-e[1]) < 14:
            hit = m; break
    if hit:
        hit[0] = (hit[0]*(hit[2]-1) + e[0])/hit[2]
        hit[1] = (hit[1]*(hit[2]-1) + e[1])/hit[2]
        hit[2] += 1
    else:
        merged.append([e[0], e[1], 1])
ents = [[round(m[0],1), round(m[1],1), m[2]] for m in merged]
print("entrances:", [(e[0], e[1], e[2]) for e in ents])
report["entrances"] = ents

# ---------- audit 4: network membership (cores & suites) ----------
S_lo, P8_lo, _ = masks["lower"]
C_lo = corr_masks["lower"]
ent_nets = set()
for mxy in mouths:
    c = int((mxy[0]-gx0)/CELL); r = int((mxy[1]-gy0)/CELL)
    for rr in range(max(0,r-3), min(ROWS,r+4)):
        for cc in range(max(0,c-3), min(COLS,c+4)):
            j = rr*COLS+cc
            if C_lo[j]:
                cid = corr_comps["lower"][j]
                if cid >= 0: ent_nets.add(cid)
report["entrance_network_components"] = sorted(ent_nets)
print("entrance network components (lower):", sorted(ent_nets))

LRUN45 = 4.5/math.tan(math.radians(30))
CORES4 = [("west_bank",-98,22,"X",0),("west_central",-57,20,"X",0),
          ("northwest",-95,145,"Y",0),("southwest",-94,-156,"Y",0),
          ("south_bank",-110,-25,"X",0),("east_end",195,-30,"X",0),
          ("central_east",25,28,"X",0),("northwest_elev",-94,86,"Y",1)]

def nearest_cid(lvl, x, y, rad=14):
    Cx = corr_masks[lvl]
    c0 = int((x-gx0)/CELL); r0 = int((y-gy0)/CELL)
    best = None
    for rr in range(max(0,r0-rad), min(ROWS,r0+rad+1)):
        for cc in range(max(0,c0-rad), min(COLS,c0+rad+1)):
            j = rr*COLS+cc
            if Cx[j]:
                d = math.hypot(gx0+(cc+0.5)*CELL-x, gy0+(rr+0.5)*CELL-y)
                if best is None or d < best[0]:
                    best = (d, corr_comps[lvl][j])
    return best

core_cids = {"lower": set(), "intermediate": set(), "upper": set()}
for n_, cx, cy, ax, eo in CORES4:
    d = (1,0) if ax=="X" else (0,1)
    foot = (cx-d[0]*(LRUN45+1.2), cy-d[1]*(LRUN45+1.2))
    top  = (cx+d[0]*(LRUN45+1.6), cy+d[1]*(LRUN45+1.6))
    line = [n_]
    for lvl, pt in (("lower", foot), ("intermediate", (cx,cy)), ("upper", top)):
        nb = nearest_cid(lvl, *pt)
        if nb:
            core_cids[lvl].add(nb[1])
            line.append(f"{lvl}:d={nb[0]:.0f},cid={nb[1]}")
        else:
            line.append(f"{lvl}:NONE")
    print("core", " ".join(line))

# reachable component sets: lower = entrance network + core feet;
# upper levels = components at core positions (reached via stairs)
reachable = {"lower": set(ent_nets) | core_cids["lower"],
             "intermediate": set(core_cids["intermediate"]),
             "upper": set(core_cids["upper"])}
report["reachable_components"] = {k: sorted(v) for k, v in reachable.items()}
for lvl in levels:
    unreach = [o for o, cids in report[lvl]["front_cids"].items()
               if not (set(cids) & reachable[lvl])]
    report[lvl]["unreachable_suites"] = unreach
    print(f"{lvl}: UNREACHABLE suites: {len(unreach)} {unreach[:10]}")
    for o in unreach[:30]:
        cids = report[lvl]["front_cids"][o]
        pos = report[lvl]["front_pos"].get(o)
        sz = [comp_sizes[lvl].get(c, 0) for c in cids]
        print(f"    {o}: cids={cids} sizes={sz} frontage@{pos}")

# ---------- connector decks (intermediate) + core pad needs ----------
inter_suites = data["levels"]["intermediate"]["walls"]
decks = []
pad_needs = {"lower": [], "intermediate": [], "upper": []}
for n_, cx, cy, ax, eo in CORES4:
    if ax == "X": hx, hy = LRUN45+3.5, 7.0
    else: hx, hy = 7.0, LRUN45+3.5
    for lvl in ("lower", "intermediate", "upper"):
        _, P, _ = masks[lvl]
        tot = hit = 0
        for sx in range(-int(hx/CELL), int(hx/CELL)+1):
            for sy in range(-int(hy/CELL), int(hy/CELL)+1):
                c = int((cx+sx*CELL-gx0)/CELL); r = int((cy+sy*CELL-gy0)/CELL)
                if 0 <= c < COLS and 0 <= r < ROWS:
                    tot += 1
                    if P[r*COLS+c]: hit += 1
        if (hit/tot if tot else 0) < 0.5:
            pad_needs[lvl].append(n_)
    if eo: continue   # elevator-only core: no stair landings
    best = None
    for w in inter_suites:
        for px, py in w["pts"]:
            d = math.hypot(px-cx, py-cy)
            if best is None or d < best[0]:
                best = (d, px, py, w.get("owner"))
    if best and best[0] <= 45.0:
        d, px, py, owner = best
        decks.append({"core": n_, "from": [cx, cy],
                      "to": [round(px,1), round(py,1)], "width": 3.0,
                      "to_suite": owner, "dist": round(d,1)})
    elif best:
        print(f"  deck skipped {n_}: nearest inter suite {best[3]} "
              f"{best[0]:.0f}m away (>45m)")

# walkways between nearby intermediate anchors (chain the cluster)
walkways = []
for i in range(len(inter_suites)):
    for j in range(i+1, len(inter_suites)):
        pa, pb = inter_suites[i]["pts"], inter_suites[j]["pts"]
        best = None
        for ax, ay in pa:
            for bx, by in pb:
                d = math.hypot(bx-ax, by-ay)
                if best is None or d < best[0]:
                    best = (d, ax, ay, bx, by)
        d, ax, ay, bx, by = best
        if 6.0 <= d <= 40.0:
            walkways.append({"from": [round(ax,1), round(ay,1)],
                             "to": [round(bx,1), round(by,1)],
                             "width": 3.0, "dist": round(d,1),
                             "a": inter_suites[i].get("owner"),
                             "b": inter_suites[j].get("owner")})
report["walkways"] = walkways
report["decks"] = decks
report["pad_needs"] = pad_needs
print("pad needs:", pad_needs)
print("decks:", [(d["core"], d["to_suite"], d["dist"]) for d in decks])
print("walkways:", [(w["a"], w["b"], w["dist"]) for w in walkways])

# ---------- facade: trace lower plate boundary ----------
def boundary_loops(M):
    """Directed boundary edges of mask; chain into point loops."""
    edges = []
    for r in range(ROWS):
        for c in range(COLS):
            if not M[r*COLS+c]: continue
            x0 = gx0+c*CELL; y0 = gy0+r*CELL
            x1 = x0+CELL; y1 = y0+CELL
            # north neighbor
            if r == 0 or not M[(r-1)*COLS+c]:
                edges.append(((x0,y0),(x1,y0)))
            if r == ROWS-1 or not M[(r+1)*COLS+c]:
                edges.append(((x1,y1),(x0,y1)))
            if c == 0 or not M[r*COLS+c-1]:
                edges.append(((x0,y1),(x0,y0)))
            if c == COLS-1 or not M[r*COLS+c+1]:
                edges.append(((x1,y0),(x1,y1)))
    # chain
    from collections import defaultdict
    adj = defaultdict(list)
    for k, (a, b) in enumerate(edges):
        adj[a].append((b, k)); adj[b].append((a, k))
    used = [False]*len(edges)
    loops = []
    for k in range(len(edges)):
        if used[k]: continue
        a, b = edges[k]
        loop = [a, b]; used[k] = True
        cur = b
        while True:
            nxt = None
            for p, kk in adj[cur]:
                if not used[kk]:
                    nxt = (p, kk); break
            if nxt is None: break
            used[nxt[1]] = True
            loop.append(nxt[0]); cur = nxt[0]
            if cur == loop[0]: break
        if len(loop) >= 4:
            loops.append(loop[:-1])
    return loops

def rdp_open(pts, eps):
    if len(pts) < 3: return pts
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
    return simp(pts)

# facade must enclose ALL levels: trace the union of lower+upper plates
P8_UNION = bytearray(N)
for i in range(N):
    P8_UNION[i] = 1 if (masks["lower"][1][i] or masks["upper"][1][i]) else 0
loops = boundary_loops(P8_UNION)
print("boundary loops:", [len(l) for l in loops][:10])
segs = []
for loop in loops:
    simp = rdp_open(loop + [loop[0]], 4.0)
    if len(simp) < 3: continue
    per = sum(math.hypot(simp[(i+1) % len(simp)][0]-simp[i][0],
                         simp[(i+1) % len(simp)][1]-simp[i][1])
              for i in range(len(simp)))
    if per < 30: continue
    for i in range(len(simp)):
        a = simp[i]; b = simp[(i+1) % len(simp)]
        seglen = math.hypot(b[0]-a[0], b[1]-a[1])
        nsub = max(1, int(seglen/8))
        for k in range(nsub):
            p1 = (a[0]+(b[0]-a[0])*k/nsub, a[1]+(b[1]-a[1])*k/nsub)
            p2 = (a[0]+(b[0]-a[0])*(k+1)/nsub, a[1]+(b[1]-a[1])*(k+1)/nsub)
            mid = ((p1[0]+p2[0])/2, (p1[1]+p2[1])/2)
            gap = any(math.hypot(mid[0]-e[0], mid[1]-e[1]) < GAP_RADIUS
                      for e in ents)
            segs.append([round(p1[0],2), round(p1[1],2),
                         round(p2[0],2), round(p2[1],2), 1 if gap else 0])
n_gap = sum(s[4] for s in segs)
print(f"facade segments: {len(segs)} ({n_gap} gap)")
report["facade_segs"] = segs

# ---------- roof rects (lower + upper plates, R=12) ----------
roof = report["plates"]["lower"] + report["plates"]["upper"]
report["roof_rects"] = roof

# ---------- columns ----------
cols = []
# grid columns under elevated plates, only under suite cells
for lvl in ("intermediate", "upper"):
    S, P8, P2 = masks[lvl]
    ztop = 4.47 if lvl == "intermediate" else 8.97
    x = gx0 + GRID_STEP/2
    while x < gx1:
        y = gy0 + GRID_STEP/2
        while y < gy1:
            c = int((x-gx0)/CELL); r = int((y-gy0)/CELL)
            if 0 <= c < COLS and 0 <= r < ROWS:
                i = r*COLS+c
                if S[i] and P8[i]:
                    cols.append([round(x,1), round(y,1), 0.10, ztop])
            y += GRID_STEP
        x += GRID_STEP
print("grid columns:", len(cols))
# core-pad corner columns
LRUN = 4.5/math.tan(math.radians(30))
CORES = [("west_bank",-98,22,"X",0),("west_central",-57,20,"X",0),
         ("northwest",-95,145,"Y",0),("southwest",-94,-156,"Y",0),
         ("south_bank",-110,-25,"X",0),("east_end",195,-30,"X",0),
         ("central_east",25,28,"X",0),("northwest_elev",-94,86,"Y",1)]
corecols = []
for n_, cx, cy, ax, eo in CORES:
    if eo: hx, hy = 4.0, 4.0
    elif ax == "X": hx, hy = LRUN+2.5, 6.0
    else: hx, hy = 6.0, LRUN+2.5
    for sx in (-1, 1):
        for sy in (-1, 1):
            corecols.append([round(cx+sx*hx,1), round(cy+sy*hy,1), 0.10, 4.47])
            corecols.append([round(cx+sx*hx,1), round(cy+sy*hy,1), 0.10, 8.97])
print("core-pad columns:", len(corecols))
report["columns"] = cols
report["core_columns"] = corecols

json.dump(report, open(OUT, "w"))
print("saved", OUT, f"({time.time()-t0:.1f}s)")