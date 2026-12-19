"""Validate scaled and rounded numerical candidates against the source's resolution.

These fits are descriptive diagnostic checks on observed values. A quantization
grid or a generator match alone does not identify the origin of the observations.
"""
from math import gcd
from functools import reduce
import numpy as np
from replay_fit import step
from field_series import corr,ols

def grain(y):
    """Return a supported resolution and distinguish measured from inferred units."""
    places=step(y)
    if places is None:return 0.,None,'precision'
    unit=10.**-places
    if np.max(abs(y))>1e13*unit:return 0.,None,'precision'
    ints=np.rint(y/unit).astype('int64')
    levels=np.unique(ints)
    delta=np.diff(levels)
    if len(delta)<5:return unit,places,'decimal'
    d=reduce(gcd,map(int,delta))
    if d>1 and len(delta)>=12:return d*unit,places,'common integer grid'
    # A decimal export can round values a second time after a unit change.
    # Require repeated adjacent increments and a single grid for ALL levels.
    if len(delta)>=24 and delta.min()>=5:
        m=delta.min()
        if sum(delta<=m+1)>=len(delta)*.25:
            slots=np.rint((levels-levels[0])/(float(np.median(delta[delta<=m+1]))))
            for _ in range(3):
                origin,scale=ols(slots,levels)
                slots=np.rint((levels-origin)/scale)
            # Fit a positive spacing only if the grid is dense, the index
            # increases, and bin rounding explains each level in export units.
            if np.all(np.diff(slots)>0) and slots[-1]<3*len(levels) and scale>=5:
                result=feasible(slots,levels,.50001)
                if result:
                    return float(result[1]+1)*unit,places,'grid plus export rounding'
    return unit,places,'decimal'

def feasible(z,y,radius):
    """Find a line crossing every rounding interval. Require exact interval overlap."""
    a,b=ols(z,y)
    if b<=0:return
    if np.max(abs(y-a-b*z))<=radius:return a,b
    if len(y)>768:return
    i,j=np.triu_indices(len(z),1)
    dz=z[i]-z[j]
    dy=y[i]-y[j]
    nz=abs(dz)>1e-14
    if not nz.any():return
    ratio=dy[nz]/dz[nz]
    margin=2*radius/abs(dz[nz])
    lo,hi=float(np.max(ratio-margin)),float(np.min(ratio+margin))
    if hi<lo or hi<=0:return
    b=(max(0.,lo)+hi)/2
    offset=y-b*z
    a=float((offset.max()+offset.min())/2)
    if np.max(abs(y-a-b*z))<=radius*1.000002:return a,b

def check(y,z,model,seed,offset):
    if len(y)<14 or len(y)!=len(z) or len(np.unique(y))<9:return
    c=corr(y,z)
    if c<.997 or corr(y,np.roll(z,1))>.82:return
    step_size,dp,mode=grain(y)
    noise=max(np.ptp(y)*1e-11,np.max(abs(np.spacing(y)))*16)
    rad=max(step_size*.500001,noise)
    if rad/np.std(y)>.08 or rad/np.ptp(y)>.026:return
    # For short tests, require a fine grid or a simple rounded transformation.
    # Keep the exact coefficients, all exceptions and the shift check visible.
    fit=feasible(z,y,rad)
    if fit is None:return
    a,b=fit
    simple=False
    for d in range(-2,8):
        m,s=round(a,d),round(b,d)
        if s>0 and np.max(abs(y-m-s*z))<=rad:
            a,b=m,s;simple=True;break
    if len(y)<18 and rad/np.ptp(y)>.002:
        if dp is None:return
        # For coarse short series require a pair on a simple decimal lattice
        # (no more than one extra decimal place) and every entry in its bin.
        step_size=10.**(-dp-1)
        m=np.round(a,dp+1)+np.arange(-4,5)*step_size
        s=np.round(b,dp+1)+np.arange(-4,5)*step_size
        attempts=[(abs(v-a)+abs(w-b),v,w) for v in m for w in s
                  if w>0 and max(abs(y-v-w*z))<=rad]
        if not attempts:return
        _,a,b=min(attempts);simple=True
    return dict(model=model,seed=int(seed),offset=int(offset),intercept=a,scale=b,r=c,
                grade='resolution fit' if mode!='decimal' else 'rounded replay',n=len(y),matched=len(y),
                tolerance=float(rad),decimal_places=dp,resolution=mode,exceptions=[],
                residual_max=float(max(abs(y-a-b*z))),shifted_r=corr(y,np.roll(z,1)),
                method='line across all observed rounding intervals',simple=bool(simple))
