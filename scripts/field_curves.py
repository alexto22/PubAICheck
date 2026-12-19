"""Compare changes about a slow baseline with public statistical references.

Only the first block nominates an alignment and a short filter. Verification
uses other blocks independently, with the same filter, reference and offset.
These are correlation leads, never exact replay of measured observations.
"""
from collections import defaultdict
from functools import lru_cache
import numpy as np
from scipy.fft import rfft,irfft
from scipy.ndimage import gaussian_filter1d
from field_index import get_bank
from field_series import corr
from normal_reference import NAME
from discovery import round_robin

def detrend(y,sigma=6):
    return y-gaussian_filter1d(y,sigma,mode='reflect')

def choices(seq):
    per_sheet=defaultdict(list)
    seen=set()
    for r in seq:
        if len(r.y)<640:continue
        n=min(len(r.y)//5,512)
        q=r.y[:n]
        if len(set(q))<32 or q.tobytes()in seen:continue
        z=detrend(q);amp=np.linalg.norm(z)
        if amp<1.e-24 or amp<np.std(q)*1.e-5 or max(abs(z))>amp*.76:continue
        seen.add(q.tobytes())
        per_sheet[(r.path,r.sheet)].append((r,n,z/amp))
    return list(round_robin(per_sheet.values()))

@lru_cache(maxsize=1)
def references():
    # Equal-length groups allow the kernels to share one small Fourier cache.
    bank=get_bank();v=[];items=[]
    for rec in bank.refs:
        if rec['model']!='numpy.RandomState.normal'or rec['tier']!='core':continue
        for j,seed in enumerate(rec['keys']):
            a=rec['start']+j*rec['length']
            u=bank.values[a:a+rec['length']]
            items.append((rec['model'],seed,u))
            v.append(u[:2048])
    z=bank.values[-(1<<22):]
    items.append((NAME,5489,z))
    v.append(z[:1<<19])
    whole=np.concatenate(v).astype('float32')
    stops=np.cumsum([len(u)for u in v])
    size=1<<17
    chunks=[(i,min(len(whole)-i,size),rfft(whole[i:i+size],n=size))
            for i in range(0,len(whole),size-512)]
    return items,stops,chunks,size

def peaks(z):
    items,stops,chunks,size=references()
    n=len(z);f=rfft(z[::-1].astype('float32'),n=size)
    candidates=[]
    for i,width,w in chunks:
        if width<n:continue
        sig=irfft(f*w,n=size)[n-1:width]
        ids=np.flatnonzero(abs(sig)>max(4.9,.275*np.sqrt(n)))
        if len(ids)>8:ids=ids[np.argsort(-abs(sig[ids]))[:8]]
        candidates.extend((float(abs(sig[j])),i+int(j))for j in ids)
    used=[]
    for val,j in sorted(candidates,reverse=True):
        if any(abs(j-k)<24 for k in used):continue
        k=int(np.searchsorted(stops,j,side='right'))
        if j+n>stops[k]:continue
        pos=j-(int(stops[k-1])if k else 0)
        kind,sd,t=items[k]
        used.append(j)
        yield kind,sd,t,pos,val
        if len(used)>=5:return

def block(x,y,width):
    p=np.lib.stride_tricks.sliding_window_view(detrend(x),2*width+1)
    return p,detrend(y)[width:-width]

def validate(r,n,kind,seed,ref,start,peak):
    end=min(len(r.y),len(ref)-start)
    if end<5*n:return
    w=12 if n>=360 else 6
    x=ref[start:start+end];y=r.y
    X,Y=block(x[:n],y[:n],w)
    # Estimate the filter only on the prefix. Do not adjust its sign,
    # coefficients, amplitude or lag when checking subsequent observations.
    coeff=np.linalg.lstsq(X,Y,rcond=1e-7)[0]
    fit=corr(X@coeff,Y)
    if fit<.92:return
    checks=[]
    for a in (n,2*n,end-2*n,end-n):
        u,v=block(x[a:a+n],y[a:a+n],w)
        pred=u@coeff
        c=corr(v,pred)
        neg=corr(v,np.roll(pred,2*w+1))
        ratio=float(np.linalg.norm(v-pred)/max(1.e-100,np.linalg.norm(v)))
        checks.append(dict(start=a,cells=r.ref(a,n)['cells'],r=c,shifted_r=neg,relative_error=ratio,
                           passed=bool(c>=.86 and abs(neg)<.55 and ratio<=.60)))
    accepted=[c['r']for c in checks if c['passed']]
    if len(accepted)<2:return
    return dict(**r.ref(0,end),grade='filtered fluctuations',model=kind,seed=seed,offset=start,
                r=min(accepted),tested_blocks=4,verified_blocks=len(accepted),prefix_r=fit,
                training_cells=r.ref(0,n)['cells'],prefix_length=n,verification=checks,filter=coeff.tolist(),
                method='Linear scale. Within-block Gaussian high pass sigma 6. Fixed finite impulse response fit on prefix. At least two of four separate blocks pass. No claim for untested or failed intervals.')

def search(seq):
    pool=choices(seq)
    selected=pool[:40]
    report=dict(available=len(pool),tested=len(selected),bounded=len(selected)<len(pool),
                references={'numpy.RandomState.normal':2048,NAME:1<<19},proposals=0)
    out=[]
    for r,n,z in selected:
        for item in peaks(z):
            report['proposals']+=1
            rec=validate(r,n,*item)
            if rec:
                out.append(rec)
                break
    return out,report
