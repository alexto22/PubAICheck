"""Check series related to an existing lead, without using any paper identifiers."""
from itertools import combinations
from functools import lru_cache
from subprocess import SubprocessError
import numpy as np
from scipy.signal import savgol_filter,fftconvolve
from field_index import get_bank,rmat
from field_series import corr
from field_curves import detrend
from field_profiles import residual
from field_ordinal import shape
from normal_reference import NAME


def sections(y,x,transform,intervals):
    scores=[]
    for i,j in intervals:
        a,b=transform(y[i:j]),transform(x[i:j])
        scores.append((corr(a,b),corr(a,np.roll(b,4))))
    return scores


def evidence(r,model,seed,x,transform,intervals,method,**extra):
    scores=sections(r.y,x,transform,intervals)
    if not np.isfinite(scores).all():return
    return dict(**r.ref(),grade='fluctuations',model=model,seed=int(seed),
                segment_r=[v for v,_ in scores],shifted_r=[v for _,v in scores],
                intervals=intervals,method=method,**extra)


def smooth(r,anchor,z):
    # Look near previously verified positions, fitting only a prefix. Separate
    # outer intervals avoid attributing a central spectral peak to noise.
    y=r.y;n=len(y);m=n//5
    lo=max(0,anchor-16*n);hi=min(len(z),anchor+17*n)
    if hi-lo<n+100:return
    v=detrend(y[:m])
    if v.std()==0:return
    best=None
    for w in (11,21,31,41,51):
        x=savgol_filter(z[lo:hi],w,2)
        t=detrend(x)
        s=np.r_[0.,np.cumsum(t)];ss=np.r_[0.,np.cumsum(t*t)]
        norm=np.sqrt(np.maximum(1e-24,ss[m:]-ss[:-m]-(s[m:]-s[:-m])**2/m))
        score=fftconvolve(t,(v-v.mean())[::-1],mode='valid')/norm/np.linalg.norm(v-v.mean())
        j=int(score[25:len(t)-n-25].argmax())+25
        if best is None or score[j]>best[0]:best=(float(score[j]),j,w,x[j:j+n])
    peak,j,w,x=best
    if peak<.88:return
    blocks=[(0,m),(m,2*m),(n-2*m,n-m),(n-m,n)]
    h=evidence(r,NAME,5489,x,detrend,blocks,
               'Savitzky-Golay order 2 then Gaussian high pass sigma 6. Prefix nomination. Only listed outer segments checked. Central values untested.',
               offset=j+lo,window=w,prefix_r=peak)
    if h and min(h['segment_r'])>.78 and np.mean(h['segment_r'][1:])>.84 and max(h['shifted_r'])<.55:return h


def differences(r,anchor,z):
    y=r.y;n=len(y);m=n//8
    candidates=[anchor+n*k for k in range(-8,9) if 0<=anchor+n*k<=len(z)-n]
    if not candidates:return
    j=max(candidates,key=lambda i:corr(np.diff(y[:m]),np.diff(z[i:i+m])))
    blocks=[(i*m,(i+1)*m) for i in (0,1,6,7)]
    h=evidence(r,NAME,5489,z[j:j+n],np.diff,blocks,
               'First differences in outer quarters only. First eighth selects position. No claim for central signal.',
               offset=j)
    if h and min(h['segment_r'])>.97 and max(np.abs(h['shifted_r']))<.45:return h


def mixture(r,groups,ref):
    n=len(r.y);m=360
    if n<840 or min(r.y)<=0:return
    y=np.log(r.y);v=residual(y[:m])
    groups=sorted(set(groups))[:12]
    best=None
    for g in [[u] for u in groups]+list(combinations(groups,2)):
        loc=sorted({j for u in g for j in u})
        if not loc or len(loc)>10 or min(loc)<0 or max(loc)+n>len(ref):continue
        x=sum(np.asarray(ref[j:j+n],float) for j in loc)
        c=corr(v,residual(x[:m]))
        if best is None or abs(c)>best[0]:best=(abs(c),loc,x*np.sign(c),int(np.sign(c)))
    if not best or best[0]<.88:return
    peak,loc,x,sign=best
    blocks=[(0,m),(m,(m+n)//2),((m+n)//2,n)]
    scores=sections(y,x,residual,blocks)
    if min(v for v,_ in scores)<.84 or max(abs(s)for _,s in scores)>.4:return
    return dict(**r.ref(),grade='fluctuations',model=NAME,seed=5489,offsets=loc,sign=sign,
                segment_r=[v for v,_ in scores],shifted_r=[s for _,s in scores],intervals=blocks,
                method='Log-scale high pass sigma 5. Equal sum of reference blocks from related profiles. First 360 values select blocks and sign.')


def local_numpy(r,h):
    n=len(r.y);m=n//3
    seed=int(h['seed']);start=h['offset']
    if not 0<=start<=12288:return
    generator=np.random.RandomState(seed) if 'RandomState' in h['model'] else np.random.default_rng(seed)
    z=generator.normal(size=start+3*n)
    j=max((i for i in (start-n,start+n) if i>=0),key=lambda i:corr(shape(r.y[:m]),shape(z[i:i+m])))
    blocks=[(0,m),(m,2*m),(2*m,n)]
    out=evidence(r,h['model'],seed,z[j:j+n],shape,blocks,
                 'Adjacent equal-length stream block. First third selects position. Remaining thirds tested separately after Gaussian high pass sigma 1.6.',offset=j)
    if out and out['segment_r'][0]>.75 and min(out['segment_r'][1:])>.97 and max(np.abs(out['shifted_r']))<.65:return out


@lru_cache(maxsize=4)
def normal_reference(seed):
    return rmat([seed],12288)[0,1]


def response(r,p,h):
    n=len(r.y);m=n//2
    start=h['offset']+n
    if start<n or start+n>12288:return
    z=normal_reference(int(h['seed']))[start:start+n]
    A=np.c_[np.ones(n),p.y,z]
    keep=np.arange(m)
    for _ in range(3):
        b,_,rank,_=np.linalg.lstsq(A[keep],r.y[keep],rcond=None)
        if rank<3:return
        keep=np.argsort(abs(A[:m]@b-r.y[:m]))[:int(.9*m)]
    if r.y[:m].std()==0:return
    if min(abs(b[1])*p.y[:m].std(),abs(b[2]))<.1*r.y[:m].std():return
    tol=max(1e-15,r.y[:m].std()*1e-8)
    ok=abs(A@b-r.y)<=tol
    if min(ok[:m].mean(),ok[m:].mean())<.95:return
    if np.mean(abs(A[m:]@b+b[2]*(np.roll(z[m:],1)-z[m:])-r.y[m:])<=tol)>.05:return
    return dict(**r.ref(),model='R.rnorm',seed=int(h['seed']),offset=start,grade='conditional replay',
                predictor=p.ref()['cells'],coefficients=b.tolist(),training_length=m,tolerance=tol,
                matched=int(ok.sum()),exceptions=(np.flatnonzero(~ok)+1).tolist(),
                method='Adjacent predictor and subsequent R draws. Trimmed least squares on first half. Fixed coefficients on second half. Exceptions are one-based positions in this range.')


def search(seq,records):
    from collections import defaultdict
    from field_spacing import wide
    scope=dict(tested=0,omitted=0,limit=64)
    groups=defaultdict(dict)
    for h in records:
        if h.get('grade') not in ('resolution fit','filtered fluctuations','fluctuations'):continue
        n=h.get('length',0)
        if not 60<=n<=4096:continue
        key=h['source'],h['sheet'],h['axis'],n
        groups[key][h['cells']]=h
    shared=defaultdict(list)
    for r in seq:
        key=r.path,r.sheet,r.axis,len(r.y)
        if key in groups:shared[key].append(r)
    out=[]
    for key,data in shared.items():
        known=groups[key];n=key[-1]
        anchors=[(p,known[p.ref()['cells']]) for p in data if p.ref()['cells'] in known]
        for r in data:
            if r.ref()['cells'] in known:continue
            options=[(p,h)for p,h in anchors if p.start==r.start and 0<abs(p.line-r.line)<=8]
            if not options:continue
            p,h=min(options,key=lambda t:abs(t[0].line-r.line))
            if scope['tested']>=scope['limit']:
                scope['omitted']+=1
                continue
            scope['tested']+=1
            hit=None
            if h['model']==NAME and n>=640:
                if h.get('grade')=='filtered fluctuations' and isinstance(h.get('offset'),int):
                    hit=smooth(r,h['offset'],get_bank().values[-(1<<22):])
                elif len(h.get('offsets',[]))==1:
                    hit=differences(r,h['offsets'][0],get_bank().values[-(1<<22):])
                elif len(h.get('offsets',[]))>1:
                    loc=[tuple(v['offsets']) for _,v in anchors if v['model']==NAME and len(v.get('offsets',[]))>1]
                    try:hit=mixture(r,loc,wide())
                    except (OSError,ValueError):scope['omitted']+=1
            elif h['model']=='R.rnorm' and n>=128 and abs(p.line-r.line)==1 and isinstance(h.get('offset'),int):
                try:hit=response(r,p,h)
                except (OSError,SubprocessError,ValueError,np.linalg.LinAlgError):
                    scope['omitted']+=1
            elif h['model'] in ('numpy.RandomState.normal','numpy.default_rng.normal') and h['grade']=='fluctuations' and isinstance(h.get('offset'),int):
                hit=local_numpy(r,h)
            if hit:
                hit['related_anchor']=h['cells']
                out.append(hit)
    return out,scope
