"""Use a neighbouring series as necessary corroboration for short runs.

The fifth number in each group is withheld from the lookup. Neither a single
five-point fit nor repeated constant columns can trigger a lead.
"""
from functools import lru_cache
import numpy as np
from scipy.spatial import cKDTree
from field_index import get_bank
from field_series import ols,corr
from linkage import coord

def keyed(v):
    a=v[:,:4];b=v[:,5:9]
    def norm(x):
        d=x-x.mean(axis=1,keepdims=True)
        return d/np.maximum(np.linalg.norm(d,axis=1,keepdims=True),1.e-50)
    return np.column_stack((norm(a),norm(b)))

@lru_cache(maxsize=1)
def signatures():
    bank=get_bank()
    starts=[]
    for record in bank.refs:
        if record['tier']=='deep':continue
        first=record['start']+np.arange(len(record['keys']))*record['length']
        depth=1 if record['tier']=='calendar'else 512
        starts.append((first[:,None]+np.arange(depth)).ravel())
    start=np.concatenate(starts)
    z=np.lib.stride_tricks.sliding_window_view(bank.values,10)[start]
    return cKDTree(keyed(z)),start

def piece(z,y):
    a,b=ols(z[:4],y[:4])
    eps=np.ptp(y)*1.e-6
    err=abs(y-a-b*z)
    if max(err)>eps or b<=0 or corr(y,z)<.99999999999:return
    return dict(intercept=a,scale=b,tolerance=float(eps),max_error=float(max(err)),
                holdout_error=float(err[4]),r=corr(y,z),shifted_r=corr(y,np.roll(z,1)))

def pairs(v):
    d={(u.path,u.sheet,u.axis,u.line,u.start):u for u in v}
    for (p,t,a,i,s),x in d.items():
        y=d.get((p,t,a,i+1,s))
        if y is None:continue
        if any(len(np.unique(r.y))!=5 or np.ptp(r.y)<1.e-24 for r in (x,y)):continue
        # A copy or rescaled repeat of a row is not independent support.
        if abs(corr(x.y,y.y))>.999999:continue
        yield x,y
        yield y,x

def search(series):
    eligible=list(pairs(series))
    scope=dict(available=len(series),possible=len(eligible),tested=min(12000,len(eligible)))
    if not eligible:return [],scope
    bank=get_bank();tree,starts=signatures();kept=[];seen=set()
    todo=eligible[:12000]
    queries=keyed(np.stack([np.r_[x.y,y.y]for x,y in todo]))
    for (x,y),pool in zip(todo,tree.query_ball_point(queries,2e-6,workers=1,return_sorted=True)):
        for choice in pool:
            family,seed,offset,ref=bank.identify(starts[choice])
            key=(x.path,x.sheet,x.axis,min(x.line,y.line),x.start)
            if key in seen:continue
            z=ref[offset:offset+10]
            l=piece(z[:5],x.y);r=piece(z[5:],y.y)
            if not l or not r:continue
            seen.add(key)
            kept.append(dict(**x.ref(),partner=y.ref()['cells'],model=family,seed=seed,offset=offset,
                             n=10,matched=10,grade='linked short series',parameters=[l,r],r=min(l['r'],r['r']),
                             method='two adjacent series, last observation of each withheld, one contiguous reference'))
    return kept,scope
