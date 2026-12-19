"""Look for rounded responses carrying a common normal stream plus a measured covariate.
Only the first half selects a reference and estimates coefficients. A consecutive
second half must agree to rounding precision. This also finds disclosed simulations.
"""
import numpy as np
from scipy.signal import fftconvolve
from field_index import get_bank

def search(seq,context=()):
    info=dict(trials=0,eligible=0,skipped=0,minimum_length=128,limit=48)
    index={(s.path,s.sheet,s.axis,s.line,s.start,len(s.y)):s for s in (*seq,*context) if 128<=len(s.y)<=4096}
    out=[]
    for (p,t,d,j,a,n),s in index.items():
        y=np.asarray(s.y,float)
        if not (np.any(np.diff(y)<0) and np.any(np.diff(y)>0)) or not np.isfinite(y).all() or not np.all(y==np.rint(y)) or not 5<=np.unique(y).size<=64:continue
        h=n//2
        for delta in [-1,-2,1,2]:
            other=index.get((p,t,d,j+delta,a,n))
            if other is None:continue
            x=np.asarray(other.y,float)
            if not np.isfinite(x).all() or np.unique(x[:h]).size<h//2 or np.ptp(y[:h])==0:continue
            sd=np.std(x[:h]);mu=np.mean(x[:h])
            if sd==0 or not np.isfinite(sd):continue
            w=(x-mu)/sd
            A=np.c_[np.ones(n),w]
            beta=np.linalg.lstsq(A[:h],y[:h],rcond=None)[0]
            res=y-A@beta
            if abs(beta[1])<.2*np.std(y[:h]) or np.std(res[:h])<.65:continue
            info['eligible']+=1
            if info['eligible']>info['limit']:
                info['skipped']+=1
                continue
            bank=get_bank()
            for block,end in zip(bank.refs,bank.ends):
                model,L=block['model'],block['length']
                if model not in ('R.rnorm','numpy.RandomState.normal','numpy.default_rng.normal') or L<n:continue
                u=bank.values[block['start']:end]
                info['trials']+=(L-n+1)*len(block['keys'])
                # The screening projection is recomputed as a correlation before use.
                proj=fftconvolve(u,res[:h][::-1],mode='valid')/(np.linalg.norm(res[:h])*np.sqrt(h))
                for i in np.flatnonzero(abs(proj)>.78):
                    k,off=divmod(int(i),L)
                    if off+n>L:continue
                    z=u[i:i+n]
                    r=np.corrcoef(res[:h],z[:h])[0,1]
                    if abs(r)<.88:continue
                    B=np.c_[A,z]
                    fit=np.linalg.lstsq(B[:h],y[:h],rcond=None)[0]
                    err=abs(B@fit-y)
                    if (not np.isfinite(err).all() or np.mean(err[:h]<=.5)<.85
                            or np.mean(err[h:]<=.5)<.85 or np.quantile(err[h:],.99)>1
                            or np.std(res[h:])==0 or abs(fit[1])<.2*np.std(y[:h])):continue
                    rho=np.corrcoef(res[h:],z[h:])[0,1]
                    if not np.isfinite(rho) or np.sign(r)*rho<.88:continue
                    out.append(dict(**s.ref(),model=model,seed=int(block['keys'][k]),offset=off,
                        n=n,matched=int((err<=.5).sum()),grade='conditional rounded fit',
                        predictor=other.ref(),fit_count=h,validation_count=n-h,
                        validation_matches=int((err[h:]<=.5).sum()),residual_correlation=[float(r),float(rho)],
                        intercept=float(fit[0]-mu/sd*fit[1]),coefficient=float(fit[1]/sd),scale=float(fit[2]),
                        exceptions=(np.flatnonzero(err>.5)+1).tolist(),tolerance=.5,
                        method='Response rounded to integers after fitting a linear predictor plus a normal stream. Coefficients frozen at midpoint. Check provenance.'))
    return out,info
