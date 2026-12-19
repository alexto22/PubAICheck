"""Separate a label, or reconstruct a possible integer grid before fitting.
Report compatible representations, not private or necessarily unique raw data.
"""
import numpy as np
from field_quantize import feasible
from field_series import ols,corr,step

def counts(y):
    if len(y)<24 or len(y)>4096 or max(abs(y))>5 or y[0] not in (0.,1.):return
    places=step(y)
    if places is None or not 5<=places<=12:return
    tol=.500001*10.**-places
    levels=np.unique(abs(y))
    levels=levels[(levels>1.e-5)&(levels<.75)]
    if len(levels)<18:return
    limit=min(100000,int(.012/tol))
    # Infer the smallest integer denominator on the entire series, including
    # measurements outside the proposed match. No generator enters this step.
    div=np.arange(20,limit+1)
    for v in levels[:10]:
        div=div[abs(div*v-np.rint(div*v))<=div*tol]
        if not len(div):return
    for d in div[:64]:
        x=y+int(y[0]==0)
        raw=np.rint(x*d)
        if min(raw)<0 or np.ptp(raw)<15 or max(abs(x-raw/d))>tol:continue
        return int(d),raw,places

def normalized(y,off,kind,seed,idx,ref):
    if len(y)<24 or y[0] not in (0.,1.) or idx+8>len(ref):return
    grid=counts(y)
    if not grid:return
    d,raw,places=grid
    start=max(0,off-idx);end=min(len(y),off+len(ref)-idx)
    if end-start<24:return
    # Expand either side of a proposed internal interval. Keep the actual
    # source bounds plus counts of observations outside both ends.
    for l in range(max(start,off-16),off+1):
        left=idx-off+l
        if l+24>end:break
        z=ref[left:left+24];u=raw[l:l+24]
        if corr(z,u)<.9995 or np.std(u)<10:continue
        fit=feasible(z,u,.500000001)
        if not fit:continue
        a,b=l,l+24
        def line(l,r):
            return feasible(ref[idx-off+l:idx-off+r],raw[l:r],.500000001)
        while a>start and b-a<256 and line(a-1,b):a-=1
        while b<end and b-a<256 and line(a,b+1):b+=1
        aa,bb=line(a,b)
        u=raw[a:b];z=ref[idx-off+a:idx-off+b]
        if abs(corr(u,np.roll(z,1)))>.75 or len(np.unique(u))<15:continue
        residual=abs(u-aa-bb*z)
        if max(residual)>.500001:continue
        return a,dict(model=kind,seed=int(seed),offset=int(idx-off+a),intercept=float(aa),scale=float(bb),
                r=corr(u,z),grade='normalized integer replay',n=b-a,matched=b-a,tolerance=.500001,
                decimal_places=places,exceptions=[],residual_max=float(max(residual)),
                shifted_r=corr(u,np.roll(z,1)),method='affine fit in inferred integer units',
                denominator=d,add_before_scaling=int(y[0]==0),outside=[a,len(y)-b],
                caution='Inferred grid and line can be non-unique. Check original units and normalization.')
