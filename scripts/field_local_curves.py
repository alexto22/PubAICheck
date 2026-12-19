"""Detect a localized disturbance inside a long visible numeric trace.

Use separate, nonoverlapping differences to remove the slow baseline.
Nominate on 20 differences, then predict another 16 at a fixed gain and
offset. A positive comparison applies only to the reported interval.
"""
from functools import lru_cache
import numpy as np
from scipy.spatial import cKDTree
from field_index import get_bank
from field_series import corr,ols
from discovery import round_robin

def unit(rows):
    d=rows-rows.mean(1,keepdims=True)
    return d/np.maximum(1.e-90,np.linalg.norm(d,axis=1,keepdims=True))

@lru_cache(maxsize=1)
def grid():
    bank=get_bank();ids=[]
    for rec in bank.refs:
        if rec['tier']not in ('core','deep'):continue
        if rec['model']not in ('numpy.RandomState.normal','numpy.RandomState.uniform','MT19937.ziggurat256'):continue
        for i,_ in enumerate(rec['keys']):
            ids.append(rec['start']+i*rec['length']+np.arange(512))
    offsets=np.concatenate(ids)
    q=np.lib.stride_tricks.sliding_window_view(bank.values,40)[offsets]
    return cKDTree(unit(q[:,1::2]-q[:,::2])),offsets

def verify(r,j,pos):
    fam,seed,k,ref=get_bank().identify(pos)
    y=r.y[j:j+72];x=ref[k:k+72]
    a,b=y[1::2]-y[::2],x[1::2]-x[::2]
    m,s=ols(b[:20],a[:20])
    e=a[20:]-m-s*b[20:];c=corr(a[20:],b[20:]);decoy=corr(a[20:],np.roll(b[20:],1))
    ratio=float(np.linalg.norm(e)/max(1.e-24,np.linalg.norm(a[20:]-a[20:].mean())))
    if s<=0 or c<.94 or ratio>.5 or abs(decoy)>.65 or corr(a,b)<.95:return
    return dict(**r.ref(j,72),model=fam,seed=seed,offset=int(k),grade='local fluctuation',
                intercept=m,scale=s,training_r=corr(a[:20],b[:20]),r=c,shifted_r=decoy,
                training_cells=r.ref(j,40)['cells'],test_cells=r.ref(j+40,32)['cells'],relative_error=ratio,
                method='Nonoverlapping differences, 20 pairs for discovery and gain, 16 new pairs to verify the same gain. No absolute level is reproduced.')

def search(seq):
    def windows(r):
        if not 72<=len(r.y)<=65536:return
        for j in range(0,min(len(r.y)-71,16384),14):yield r,j
    todo=[];hits=[];covered={}
    scope=dict(tested=0,nominations=0,limit=False,depth=512)
    def batch():
        if not todo:return
        tree,offsets=grid()
        y=np.stack([r.y[j:j+40]for r,j in todo])
        d=y[:,1::2]-y[:,::2]
        s=unit(d)
        for (r,j),near in zip(todo,tree.query_ball_point(s,np.sqrt(.07),workers=1,return_sorted=True)):
            if j<covered.get(id(r),0):continue
            for k in near:
                scope['nominations']+=1
                res=verify(r,j,int(offsets[k]))
                if not res:continue
                hits.append(res);covered[id(r)]=j+72
                break
        todo.clear()
    for r,j in round_robin([windows(r)for r in seq]):
        if scope['tested']>=20000:scope['limit']=True;break
        if j<covered.get(id(r),0):continue
        todo.append((r,j));scope['tested']+=1
        if len(todo)>=2048:batch()
    batch()
    return hits,scope
