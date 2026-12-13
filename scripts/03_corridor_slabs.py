#!/usr/bin/env python3
"""Per-level building floor plates via morphological closing of the suite
mask: dilate by R cells (fills corridors/gaps <= 2R), erode back (keeps
outer boundary). Then keep large components, merge row runs -> rects."""
import json, time
from collections import deque

D = "/home/jeremyckahn/woodfield-mall/"
OUT = D + "corridor_slabs.json"
CELL = 2.0
MARGIN = 12.0
R = 8               # dilation radius in cells (16 m)
MIN_CELLS = 60      # drop components smaller than this (240 m2)

data = json.load(open(D + "woodfield_normalized.json"))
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
print(f"grid {COLS} x {ROWS}")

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
    """Sliding-window OR via prefix counts. O(N)."""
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

result = {"meta": {"cell": CELL, "x0": gx0, "y0": gy0, "R": R}}
t0 = time.time()
for lvl in levels:
    walls = data["levels"][lvl]["walls"]
    suite = bytearray(COLS*ROWS)
    for w in walls:
        pts = w["pts"]
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        c0 = max(0, int((min(xs)-gx0)/CELL)); c1 = min(COLS-1, int((max(xs)-gx0)/CELL))
        r0 = max(0, int((min(ys)-gy0)/CELL)); r1 = min(ROWS-1, int((max(ys)-gy0)/CELL))
        for r in range(r0, r1+1):
            py = gy0 + (r+0.5)*CELL
            base = r*COLS
            for c in range(c0, c1+1):
                if pip(gx0+(c+0.5)*CELL, py, pts):
                    suite[base+c] = 1
    dil = bytearray(COLS*ROWS); er = bytearray(COLS*ROWS)
    win_max(suite, dil, R, True);  win_max(dil, dil, R, False)
    win_min(dil, er, R, True);     win_min(er, er, R, False)
    # component filter
    seen = bytearray(COLS*ROWS)
    rects = []; nplate = 0; ncomp = 0
    for start in range(COLS*ROWS):
        if er[start] and not seen[start]:
            dq = deque([start]); seen[start] = 1
            cells = []
            while dq:
                i = dq.popleft(); cells.append(i)
                r, c = divmod(i, COLS)
                for nr, nc in ((r-1,c),(r+1,c),(r,c-1),(r,c+1)):
                    if 0 <= nr < ROWS and 0 <= nc < COLS:
                        j = nr*COLS+nc
                        if er[j] and not seen[j]:
                            seen[j] = 1; dq.append(j)
            if len(cells) >= MIN_CELLS:
                ncomp += 1; nplate += len(cells)
                # row runs
                byrow = {}
                for i in cells:
                    r, c = divmod(i, COLS)
                    byrow.setdefault(r, []).append(c)
                for r, cs in byrow.items():
                    cs.sort()
                    y0 = gy0+r*CELL; y1 = y0+CELL
                    c0 = cs[0]; prev = cs[0]
                    for c in cs[1:]:
                        if c == prev+1:
                            prev = c; continue
                        rects.append([round(gx0+c0*CELL,2), round(y0,2),
                                      round(gx0+(prev+1)*CELL,2), round(y1,2)])
                        c0 = prev = c
                    rects.append([round(gx0+c0*CELL,2), round(y0,2),
                                  round(gx0+(prev+1)*CELL,2), round(y1,2)])
    result[lvl] = rects
    print(f"{lvl}: plate cells {nplate} ({nplate*CELL*CELL/10000:.1f} ha), "
          f"comps {ncomp}, rects {len(rects)}, {time.time()-t0:.1f}s")

json.dump(result, open(OUT, "w"))
print("saved", OUT)