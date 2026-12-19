"""Screen adjacent series on the same abscissa using differences.

A curve can hide a shared simulated residual in individual measurements.
Subtracting two curves removes their common level. Require this identity
to predict a separate group of differences and check a third column or a
bounded logistic curve. No assumption that the data represent raw measurements.
"""
from functools import lru_cache
from collections import defaultdict
import numpy as np
from field_series import corr,ols
from field_index import get_bank
from linkage import coord

@lru_cache(maxsize=8)
def differences(width):
    bank=get_bank();parts=[];starts=[]
    for ref in bank.refs:
        if ref['tier']!='core' or ref['model']!='numpy.RandomState.normal':continue
        n=ref['length'];m=len(ref['keys']);base=ref['start'];L=2048
        bases=base+n*np.arange(m)
        indices=bases[:,None]+np.arange(L+width)
        parts.append((bank.values[indices]-bank.values[indices+width]).ravel())
        starts.append(indices[:,:L].ravel())
    return np.concatenate(parts),np.concatenate(starts)

def trials(width,signal,active):
    delta,indices=differences(width)
    # All offsets in the fixed public grid are considered. Do not count
    # the two difference ratios used for lookup as a confirmation.
    p,q=active[:2]
    length=2048+width
    matrix=delta.reshape(-1,length)
    a=matrix[:,p:p+2048];b=matrix[:,q:q+2048]
    good=np.flatnonzero(abs(a*signal[q]-b*signal[p])<=np.ptp(signal)*1.e-8)
    if len(good)>64:return
    for pos in good:
        family,seed,off,ref=get_bank().identify(indices[pos])
        yield family,seed,off,ref[off:off+3*width]

def paired(a,b,third):
    y,w=a.y,b.y;n=len(y)
    if np.ptp(y)<5.e-8 or np.ptp(w)<5.e-8 or corr(y,w)<.72:return
    # Rounded caps have no precision for testing the latent residual.
    z=y-w
    usable=(y!=0)&(w!=0)&(y!=100)&(w!=100)&(abs(z)>1.e-10*np.ptp(y))
    # Segments with reduced printed precision are retained as exceptions.
    fine=(abs(np.round(y,5)-y)>1.e-11)&(abs(np.round(w,5)-w)>1.e-11)
    active=np.flatnonzero(usable & fine)
    if len(active)<8:return
    for family,seed,off,ref in trials(n,z,active):
        p,q=active[:2]
        template=ref[:n]-ref[n:2*n]
        denom=float(template[p])
        if abs(denom)<.03:continue
        scale=float(z[p]/denom)
        if scale<=0 or abs(scale)>np.ptp(y):continue
        eps=max(np.ptp(y),np.ptp(w))*1.e-9
        passed=abs(z-scale*template)<=eps
        if sum(passed & usable)<8 or sum(passed & usable)<.40*n:continue
        # Require a temporally distinct third series or a curve constrained
        # to 0..100 and verified beyond the fitted points.
        fitted=y-scale*ref[:n];match3=0;model=None
        if third is not None:
            match3=int(sum((abs(third.y-fitted-scale*ref[2*n:3*n])<=eps)&(y!=0)&(y!=100)))
        ok=passed & usable & (fitted>1.e-5)&(fitted<100-1.e-5)
        grid=np.arange(n,dtype=float)
        if sum(ok)>=8 and np.min(y)>=0 and np.max(y)<=100:
            x=np.flatnonzero(ok)
            logit=np.log(fitted[x]/(100-fitted[x]))
            c,d=ols(grid[x[:4]],logit[:4])
            level=100/(1+np.exp(-np.clip(c+d*grid,-680.,680.)))
            if np.all(abs(level[x]-fitted[x])<eps*20)and .015<abs(d)<4:
                count=3 if match3>=5 else 2
                obs=np.concatenate([y,w]+([third.y]if match3>=5 else []))
                pred=np.clip(np.tile(level,count)+scale*ref[:count*n],0,100)
                model=dict(form='bounded logistic on row number plus normal residual',logit_intercept=c,logit_slope=d,
                           fit_rows=x[:4].tolist(),matched=int(sum(abs(obs-pred)<=eps*20)),total=len(obs),
                           capped=int(sum((abs(obs-pred)<=eps*20)&((obs==0)|(obs==100)))),
                           mismatches=np.flatnonzero(abs(obs-pred)>eps*20).tolist())
        if match3<5 and model is None:continue
        hold=active[2:][passed[active[2:]]]
        if len(hold)<6:continue
        return dict(source=a.path,sheet=a.sheet,axis=a.axis,cells=a.ref()['cells'],partner=b.ref()['cells'],
                    extra=third.ref()['cells']if match3>=5 else None,third_tested=third.ref()['cells']if third is not None else None,matched=int(sum(passed&usable)),n=n,
                    omitted_or_disagree=np.flatnonzero(~(passed&usable)).tolist(),lookup_indices=[int(p),int(q)],
                    crosscheck=int(len(hold)),supporting_third=match3,curve=model,
                    scale=scale,model=family,seed=seed,offset=off,tolerance=eps,grade='replicate contrasts',
                    method='differences of adjacent series, individual limits and all exceptions retained',
                    r=corr(z[hold],template[hold]),shifted_r=corr(z[hold],np.roll(template,1)[hold]))

def search(seq):
    blocks=defaultdict(dict)
    for r in seq:
        if r.axis!='column'or not 12<=len(r.y)<=64:continue
        blocks[(r.path,r.sheet,r.start,len(r.y))][r.line]=r
    out=[];count=0
    for site,rows in blocks.items():
        if len(rows)<2:continue
        for col,one in rows.items():
            if col+1 not in rows:continue
            count+=1
            if count>1600:return out,dict(pairs=count-1,limit=True)
            result=paired(one,rows[col+1],rows.get(col+2))
            if result:out.append(result)
    return out,dict(pairs=count,limit=False)
