"""Find short repeated columns supported by an independently matching neighbour."""
from collections import Counter,defaultdict
from math import isfinite
from openpyxl.utils import get_column_letter as col


def search(rows,scope):
    # Compare disjoint, nearly identical small blocks, including rounded data.
    # Ordinary triplets alone, constant controls and ordinal indices are insufficient.
    if sum(map(len,rows))>250000:
        scope['skipped']+=1
        return
    cells={(i,j):x for i,row in enumerate(rows) for j,x in enumerate(row)
           if type(x) in (int,float) and isfinite(x)}
    if len(cells)>50000:
        scope['skipped']+=1
        return
    count=Counter(cells.values())
    used=set()
    for transpose in (False,True):
        def point(i,j):
            return (j,i) if transpose else (i,j)
        def loc(i,j,h,w):
            y,x=point(i,j)
            v,u=point(i+h-1,j+w-1)
            return f'{col(x+1)}{y+1}:{col(u+1)}{v+1}'
        index=defaultdict(list)
        for pos,val in cells.items():
            if count[val]!=2 or val==int(val):continue
            i,j=point(*pos)
            triplet=tuple(cells.get(point(i+r,j)) for r in range(3))
            if None in triplet or len(set(triplet))<3:continue
            if abs(triplet[0]+triplet[2]-2*triplet[1])<1.e-10:continue
            for u,v in index[triplet]:
                if abs(i-u)<3 and abs(j-v)<3:continue
                for offset in (0,1,2):
                    if scope['tested']>=20000 or scope['emitted']>=40:
                        scope['limited']=True
                        return
                    scope['tested']+=1
                    l,b=j-offset,v-offset
                    first=[point(u+r,b+c) for r in range(3) for c in range(3)]
                    second=[point(i+r,l+c) for r in range(3) for c in range(3)]
                    if any(p not in cells or p in used for p in first+second):continue
                    matches=[cells[p]==cells[q] for p,q in zip(first,second)]
                    if sum(matches)!=8:continue
                    shared=[cells[p] for p,ok in zip(first,matches) if ok]
                    if len(set(shared))<7 or sum(count[x]==2 and x!=int(x) for x in shared)<5:continue
                    # A continuing full-width copy belongs to the longer-run checks.
                    if any(all(point(i+r,l+c) in cells and cells[point(i+r,l+c)]==cells.get(point(u+r,b+c))
                               for c in range(3)) for r in (-1,3)):continue
                    used.update(first+second)
                    blocks=[loc(u,b,3,3),loc(i,l,3,3)]
                    r,c=divmod(matches.index(False),3)
                    exceptions=[loc(u+r,b+c,1,1),loc(i+r,l+c,1,1)]
                    for k in range(3):
                        if scope["emitted"]>=40:scope["limited"]=True;return
                        if k==c:continue
                        values=[cells[point(u+r,b+k)] for r in range(3)]
                        if len(set(values))!=3 or abs(values[0]+values[2]-2*values[1])<1.e-10:continue
                        scope['emitted']+=1
                        yield [loc(u,b+k,3,1),loc(i,l+k,3,1)],dict(
                            n=3,distinct=3,occurrences=2,shape=[1,3] if transpose else [3,1],
                            first_values=values,axes=['rectangle']*2,support_blocks=blocks,
                            unequal_cells=exceptions,check='Eight of nine cells agree in order. Only the listed triplet is exact. Check shared controls and rounding.')
                    break
            index[triplet].append((i,j))
