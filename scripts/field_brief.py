"""Verify an exceptionally precise series after one leading or trailing exception.

Only screen short blocks. The lookup uses six entries, with at least one more
value to check. Parameters are fixed using five before any check. Related
measurements, reference tables and intentional simulations require review.
"""
import numpy as np
from field_quantize import grain,feasible
from field_series import corr
from field_index import get_bank
from discovery import round_robin

def fixed(x,y,radius):
    # Prefer a simple, positive slope when its intercept has a nonempty
    # rounding interval in the original units. The last values must still fit.
    match=feasible(x,y,radius)
    if match is None:return
    a,b=match
    for digits in range(-int(np.floor(np.log10(b))),-int(np.floor(np.log10(b)))+4):
        s=round(b,digits)
        v=y-s*x
        if s>0 and np.ptp(v)<=2*radius:return float((v.max()+v.min())*.5),s
    return a,b

def verify(r,p,n,family,seed,offset,ref):
    x=ref[offset:offset+n]
    y=r.y[p:p+n]
    if len(x)!=n or len(np.unique(y))!=n or corr(x,y)<.999999999:return
    u,dp,kind=grain(r.y)
    eps=max(u*.500001,np.ptp(y)*1.e-11,np.max(abs(np.spacing(y)))*16)
    if eps>np.ptp(y)*1.e-5:return
    params=fixed(x[:5],y[:5],eps)
    if not params:return
    a,b=params
    err=abs(y-a-b*x)
    if max(err)>eps or abs(corr(y,np.roll(x,1)))>.82:return
    n0=len(r.y)
    other=[i for i in range(n0)if not p<=i<p+n]
    if other:
        j=offset+other[0]-p
        if 0<=j<len(ref)and abs(r.y[other[0]]-a-b*ref[j])<=eps:return
    return dict(**r.ref(0,n0),model=family,seed=int(seed),offset=int(offset),n=n0,matched=n,
                exceptions=other,compared_cells=r.ref(p,n)['cells'],lookup_cells=r.ref(p,6)['cells'],
                grade='precise short interval',r=corr(y,x),shifted_r=corr(y,np.roll(x,1)),
                decimal_places=dp,resolution=kind,tolerance=float(eps),residual_max=float(max(err)),
                intercept=a,scale=b,check_error=float(max(err[6:])),
                method='Short block, fit first five, retrieve on six, verify remaining with fixed parameters. Offset refers to first compared cell.')

def search(seq):
    def choices(r):
        n=len(r.y)
        if 7<=n<=12:
            yield r,0,n
            if n>7:
                yield r,1,n-1
                yield r,0,n-1
    bank=get_bank();batch=[];out=[];seen=set()
    scope=dict(tested=0,limit=False,nominations=0,reference_depth=1024)
    def process():
        if not batch:return
        windows=np.array([r.y[p:p+6]for r,p,n in batch])
        for i,pos,c in bank.matches(windows,6,.999999998):
            r,p,n=batch[i]
            family,seed,index,ref=bank.identify(pos)
            k=(id(r),family,seed)
            if k in seen:continue
            scope['nominations']+=1
            hit=verify(r,p,n,family,seed,index,ref)
            if hit:
                seen.add(k)
                out.append(hit)
        batch.clear()
    for rec in round_robin([choices(r)for r in seq]):
        if scope['tested']>=30000:
            scope['limit']=True
            break
        batch.append(rec);scope['tested']+=1
        if len(batch)>=4096:process()
    process()
    return out,scope
