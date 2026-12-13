#!/usr/bin/env python3
"""ASCII debug map of upper-level masks around the dining court."""
import json, math
from collections import deque

D = "/home/jeremyckahn/woodfield-mall/"
data = json.load(open(D + "woodfield_normalized.json"))
CELL = 2.0; MARGIN = 12.0; R_PLATE = 12

gx0 = gy0 = gx1 = gy1 = None
for lvl in ["lower","intermediate","upper"]:
    for w in data["levels"][lvl]["walls"]:
        for x,y in w["pts"]:
            gx0 = x if gx0 is None else min(gx0,x)
            gy0 = y if gy0 is None else min(gy0,y)
            gx1 = x if gx1 is None else max(gx1,x)
            gy1 = y if gy1 is None else max(gy1,y)
gx0-=MARGIN; gy0-=MARGIN; gx1+=MARGIN; gy1+=MARGIN
COLS=int((gx1-gx0)/CELL)+1; ROWS=int((gy1-gy0)/CELL)+1; N=COLS*ROWS
print(f"grid origin ({gx0:.0f},{gy0:.0f}) {COLS}x{ROWS}")

def pip(px,py,pts):
    inside=False; n=len(pts)
    for i in range(n):
        x1,y1=pts[i]; x2,y2=pts[(i+1)%n]
        if (y1>py)!=(y2>py):
            xin=x1+(py-y1)*(x2-x1)/(y2-y1)
            if px<xin: inside=not inside
    return inside

def win_max(src,dst,r,h):
    n_row=COLS if h else ROWS; n_col=ROWS if h else COLS
    for a in range(n_col):
        pre=[0]*(n_row+1)
        for b in range(n_row):
            i=(a*n_row+b) if h else (b*n_col+a)
            pre[b+1]=pre[b]+(1 if src[i] else 0)
        for b in range(n_row):
            lo=max(0,b-r); hi=min(n_row-1,b+r)
            i=(a*n_row+b) if h else (b*n_col+a)
            dst[i]=1 if pre[hi+1]-pre[lo]>0 else 0

def win_min(src,dst,r,h):
    n_row=COLS if h else ROWS; n_col=ROWS if h else COLS
    for a in range(n_col):
        pre=[0]*(n_row+1)
        for b in range(n_row):
            i=(a*n_row+b) if h else (b*n_col+a)
            pre[b+1]=pre[b]+(1 if src[i] else 0)
        for b in range(n_row):
            lo=max(0,b-r); hi=min(n_row-1,b+r)
            i=(a*n_row+b) if h else (b*n_col+a)
            dst[i]=1 if pre[hi+1]-pre[lo]==hi-lo+1 else 0

def closing(src,r):
    dil=bytearray(N); er=bytearray(N)
    win_max(src,dil,r,True); win_max(dil,dil,r,False)
    win_min(dil,er,r,True); win_min(er,er,r,False)
    return er

S=bytearray(N)
for w in data["levels"]["upper"]["walls"]:
    pts=w["pts"]
    xs=[p[0] for p in pts]; ys=[p[1] for p in pts]
    c0=max(0,int((min(xs)-gx0)/CELL)); c1=min(COLS-1,int((max(xs)-gx0)/CELL))
    r0=max(0,int((min(ys)-gy0)/CELL)); r1=min(ROWS-1,int((max(ys)-gy0)/CELL))
    for r in range(r0,r1+1):
        py=gy0+(r+0.5)*CELL; base=r*COLS
        for c in range(c0,c1+1):
            if pip(gx0+(c+0.5)*CELL,py,pts): S[base+c]=1
P8=closing(S,R_PLATE)
DC=(-208,146,-95,200)
c0=int((DC[0]-gx0)/CELL); c1=int((DC[2]-gx0)/CELL)
r0=int((DC[1]-gy0)/CELL); r1=int((DC[3]-gy0)/CELL)
for r in range(r0,r1+1):
    for c in range(c0,c1+1): P8[r*COLS+c]=1
raw=bytearray(N)
for i in range(N): raw[i]=1 if (P8[i] and not S[i]) else 0
C=closing(raw,1)

# map window: x -230..-80, y 130..290
x0m,x1m,y0m,y1m=-230,-80,130,290
cm0=int((x0m-gx0)/CELL); cm1=int((x1m-gx0)/CELL)
rm0=int((y0m-gy0)/CELL); rm1=int((y1m-gy0)/CELL)
print("legend: #=suite  .=corridor  o=plate-not-corridor  ' '=void")
hdr="    "+" ".join(str((int((x0m+c*CELL))//10)%10) for c in range(cm0,cm1+1))
print(hdr)
for r in range(rm1,rm0-1,-1):
    line=""
    for c in range(cm0,cm1+1):
        i=r*COLS+c
        if S[i]: line+="#"
        elif C[i]: line+="."
        elif P8[i]: line+="o"
        else: line+=" "
    yv=gy0+r*CELL
    print(f"{yv:5.0f} {line}")