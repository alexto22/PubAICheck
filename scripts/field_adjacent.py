"""Look for a series of short measurements whose initializers advance together.

Keep the fifth observation of each group out of both search and regression.
Only a full pair with two unused observations reproduced to high precision can
nominate a block. Include mismatches in any adjacent extension.
"""
from functools import lru_cache
import numpy as np
from scipy.spatial import cKDTree
from field_series import corr,ols
from field_pairs import keyed,piece,pairs
from field_index import get_bank

@lru_cache(maxsize=1)
def grid():
    bank=get_bank()
    first={}
    for row in bank.refs:
        for j,k in enumerate(row['keys']):
            first[row['model'],int(k)]=row['start']+j*row['length']
    keys=[(m,k) for m,k in first if (m,k+1)in first]
    pos=np.array([[first[m,k],first[m,k+1]]for m,k in keys])
    win=np.lib.stride_tricks.sliding_window_view(bank.values,5)
    return cKDTree(keyed(win[pos].reshape(-1,10))),keys,first

def search(series):
    pool=list(pairs(series))
    stats=dict(available=len(pool),tested=min(12000,len(pool)),components=0)
    if not pool:return [],stats
    tree,keys,first=grid();bank=get_bank()
    todo=pool[:12000]
    entries={(v.path,v.sheet,v.axis,v.line,v.start):v for v in series}
    queries=keyed(np.stack([np.r_[x.y,y.y]for x,y in todo]))
    hits=[];seen=set()
    for (x,y),near in zip(todo,tree.query_ball_point(queries,2.e-7,workers=1,return_sorted=True)):
        d=y.line-x.line
        for ix in near:
            m,key=keys[ix]
            where=(x.path,x.sheet,x.axis,x.start,m,key-d*x.line,d)
            if where in seen:continue
            valid=True
            for j,r in enumerate((x,y)):
                p=first[m,key+j]
                if not piece(bank.values[p:p+5],r.y):valid=False;break
            if not valid:continue
            seen.add(where);stats['components']+=1
            stopped=set()
            for j in list(range(0,64))+list(range(-1,-65,-1)):
                side=1 if j>=0 else -1
                if side in stopped:continue
                r=entries.get((x.path,x.sheet,x.axis,x.line+j*d,x.start))
                p=first.get((m,key+j))
                if r is None or p is None:stopped.add(side);continue
                u=bank.values[p:p+5]
                if len(set(r.y[:4]))<4 or corr(r.y[:4],u[:4])<.999999999999:stopped.add(side);continue
                a,b=ols(u[:4],r.y[:4])
                tol=float(np.ptp(r.y[:4])*1.e-7)
                err=abs(r.y-a-b*u)
                if b<=0 or max(err[:4])>tol:continue
                match=err[4]<=tol
                hits.append(dict(**r.ref(),model=m,seed=key+j,offset=0,n=5,matched=4+int(match),
                             exceptions=[] if match else [4],grade='adjacent initializers' if match else 'adjacent exception',
                             prefix_r=corr(r.y[:4],u[:4]),r=corr(r.y,u),intercept=a,scale=b,
                             tolerance=tol,check_error=float(err[4]),nominated_by=[x.ref()['cells'],y.ref()['cells']],
                             method='Adjacent groups. Successive initializers. Fit first four, test fifth without refitting. At least two full groups required.'))
    return hits,stats
