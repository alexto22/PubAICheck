"""Exact disjoint spreadsheet patches. Review shared controls and formula provenance."""
from collections import Counter
from math import isfinite
from openpyxl.utils import get_column_letter as col

LIMIT=50000
SHAPES=((3,3),(3,2),(2,3),(3,1),(1,3))

def search(rows,scope):
    # Index rare decimal anchors only. Never compare rounded values.
    if sum(len(r) for r in rows)>2000000:
        scope['large_sheets']+=1
        return
    cells={(i,j):float(x) for i,row in enumerate(rows) for j,x in enumerate(row)
           if isinstance(x,(int,float)) and isfinite(x)}
    if len(cells)>LIMIT:
        scope["large_sheets"]+=1
        return
    counts=Counter(cells.values())
    pairs={}
    for pos,x in cells.items():
        if counts[x]==2 and x!=round(x,4):
            pairs.setdefault(x,[]).append(pos)
    seen=set()
    kept=[]
    for places in pairs.values():
        for h,w in SHAPES:
            (a,b),(c,d)=places
            if abs(a-c)<h and abs(b-d)<w:continue
            for di in range(h):
                for dj in range(w):
                    i,j,u,v=a-di,b-dj,c-di,d-dj
                    key=(i,j,u,v,h,w)
                    if key in seen:continue
                    if scope['tested']>=120000:
                        scope['truncated']=True
                        return
                    seen.add(key)
                    scope['tested']+=1
                    values=[]
                    for r in range(h*w):
                        y,z=divmod(r,w)
                        x=cells.get((i+y,j+z))
                        if x is None or cells.get((u+y,v+z))!=x:break
                        values.append(x)
                    if len(values)!=h*w or len(set(values))<min(5,h*w):continue
                    if sum(counts[x]==2 and x!=round(x,4) for x in values)<(2 if h*w==3 else 4):continue
                    if max(values)-min(values)<=max(map(abs,values))*1e-11:continue
                    def same(dy,dx):
                        val=cells.get((i+dy,j+dx))
                        return val is not None and val==cells.get((u+dy,v+dx))
                    # Leave larger copies to existing detectors. Do not fragment
                    # repeated columns or whole matrices into dozens of triples.
                    if any(all(same(y,x) for x in range(w)) for y in (-1,h)):continue
                    if any(all(same(y,x) for y in range(h)) for x in (-1,w)):continue
                    if h*w==3:
                        if abs(values[0]+values[2]-2*values[1])<=max(map(abs,values))*1e-11:continue
                    patch={(i+r,j+s) for r in range(h) for s in range(w)}
                    if any(patch & prev for prev in kept):continue
                    kept.append(patch)
                    def loc(y,z):
                        return f'{col(z+1)}{y+1}:{col(z+w)}{y+h}'
                    yield [loc(i,j),loc(u,v)],values,[h,w]
                    if len(kept)>=30:
                        scope['truncated']=True
                        return
