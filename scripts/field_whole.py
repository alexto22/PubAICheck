"""Validate rounded observations against short references without requiring exact decimal agreement.

Compare groups of at least 28 values. Retrieve using 12 observations, then
test a simple decimal rule fixed on the training portion against the remaining
observations, including every rounding interval. This is a bounded search.
"""
from functools import lru_cache
import shutil,os
import numpy as np
from scipy.spatial import cKDTree
from field_index import rmat,R_MODELS
from field_quantize import grain,check
from field_series import corr
from discovery import round_robin
LIMIT=10000
DEPTH=256
STEP=16
N=12

def signature(rows):
    d=rows-rows.mean(1,keepdims=True)
    return d/np.maximum(1.e-80,np.linalg.norm(d,axis=1,keepdims=True))

@lru_cache(maxsize=1)
def refs():
    x=rmat(list(range(LIMIT)),DEPTH)
    windows=x.reshape(-1,STEP)[:,:N]
    return cKDTree(signature(windows)),x

def verify(r,j,ix,table):
    row,k=divmod(int(ix),DEPTH//STEP)
    seed,kind=divmod(row,3);off=k*STEP-j
    if off<0 or off+len(r.y)>DEPTH:return
    x=table[seed,kind,off:off+len(r.y)]
    n=len(x);cut=max(18,n*2//3)
    if j+N>cut:return
    fit=check(r.y[:cut],x[:cut],R_MODELS[kind],seed,off)
    if not fit or not fit['simple']:return
    a,b,tol=fit['intercept'],fit['scale'],fit['tolerance']
    err=abs(r.y-a-b*x)
    if max(err)>tol or corr(x[cut:],r.y[cut:])<.99:return
    fit.update(n=n,matched=n,r=corr(r.y,x),shifted_r=corr(r.y,np.roll(x,1)),
               residual_max=float(max(err)),grade='rounded block',lookup_cells=r.ref(j,N)['cells'],
               training_cells=r.ref(0,cut)['cells'],check_cells=r.ref(cut,n-cut)['cells'],
               check_error=float(max(err[cut:])),
               method='All rounding intervals, simple coefficients fixed with held-out tail. No omissions.')
    return dict(**r.ref(),**fit)

def search(seq):
    scope=dict(initializers=LIMIT,draws=DEPTH,spacing=STEP,windows=0,limit=False,proposals=0)
    if os.environ.get('PUBPEERCHECK_EXTENDED_R','1')=='0' or not shutil.which('Rscript'):
        scope['omitted']='Extended R search disabled or Rscript unavailable'
        return [],scope
    def spans(r):
        n=len(r.y)
        if not 28<=n<=DEPTH:return
        y=r.y
        if len(set(y))<12 or min((np.diff(y)>0).sum(),(np.diff(y)<0).sum())<5:return
        u,dp,res=grain(y)
        if dp is None or dp>6 or u<=0 or u>np.ptp(y)*.06:return
        cut=max(18,n*2//3)
        for j in range(min(STEP,cut-N+1)):
            if len(set(y[j:j+N]))>=7:yield r,j
    todo=[];seen=set();out=[]
    def scan():
        if not todo:return
        tree,mat=refs()
        sig=signature(np.stack([r.y[j:j+N]for r,j in todo]))
        for (r,j),ids in zip(todo,tree.query_ball_point(sig,.062,workers=1,return_sorted=True)):
            if id(r)in seen:continue
            for ix in ids:
                scope['proposals']+=1
                h=verify(r,j,ix,mat)
                if h:seen.add(id(r));out.append(h);break
        todo.clear()
    for r,j in round_robin([spans(r)for r in seq]):
        if id(r)in seen:continue
        todo.append((r,j));scope['windows']+=1
        if len(todo)>=2048:scan()
        if scope['windows']>=24000:scope['limit']=True;break
    scan()
    return out,scope
