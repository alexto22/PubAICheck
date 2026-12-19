"""Detect multiple separated fragments of a public reference within a measured trace."""
from functools import lru_cache
from pathlib import Path
import os,tempfile,shutil
import numpy as np
from scipy.fft import rfft,irfft
from scipy.ndimage import gaussian_filter1d
from field_series import corr
from field_index import get_bank, sha
from normal_reference import draw,NAME

LENGTH=1<<25
TRAIN=360
CHUNK=1<<19
@lru_cache(maxsize=1)
def deep():
    base=get_bank().home
    p=base/'reference-long.f64'
    h=base/'reference-long.sha256'
    if not p.exists() or not h.exists():
        if shutil.disk_usage(base).free<900_000_000:raise OSError('Insufficient local space for the long-stream reference')
        with tempfile.TemporaryDirectory(dir=base)as tmp:
            a=Path(tmp)/'array';d=Path(tmp)/'digest'
            ref=draw(5489,LENGTH)
            ref.astype('<f8',copy=False).tofile(a)
            d.write_text(sha(a))
            os.replace(a,p);os.replace(d,h)
    if p.stat().st_size!=LENGTH*8 or sha(p)!=h.read_text().strip():
        raise ValueError('Local reference differs from recorded checksum')
    x=np.memmap(p,'<f8',mode='r')
    if not np.allclose(x[:4096],draw(5489,4096),atol=1.e-10,rtol=0):
        raise ValueError('Inconsistent local reference')
    return x

def residual(y):
    return y-gaussian_filter1d(y,5,mode='reflect')

def choose(seq):
    items=[];seen=set()
    for i,r in enumerate(seq):
        a=r.y
        if len(a)<840 or len(a)>80000 or min(a)<=0:continue
        # Use a training prefix for all screening decisions.
        u=np.log(a[:TRAIN]);v=residual(u)
        if min(v.std(),u.std())<1.e-6 or len(np.unique(u))<100:continue
        if max(abs(v))>15*v.std():continue
        score=(min(5.,u.std()/v.std())+min(2.,np.ptp(u)))*min(1.,len(u)/TRAIN)
        if u.tobytes() in seen:continue
        seen.add(u.tobytes());items.append((score,i,v))
    items.sort(key=lambda w:-w[0])
    return items

def propose(z,choices,start,stop):
    """Generate shortlists from the first segment only. Chunked FFT has bounded memory."""
    widths=CHUNK-TRAIN+1;peaks={i:[]for _,i,_ in choices}
    if not choices:return peaks
    xx=[(k,rfft(((v-v.mean())/np.linalg.norm(v-v.mean()))[::-1].astype('float32'),n=CHUNK)) for _,k,v in choices]
    for j in range(start,stop,widths):
        x=z[j:min(j+CHUNK,len(z))]
        if len(x)<TRAIN:break
        q=rfft(np.asarray(x,dtype='float32'),n=CHUNK)
        for i,block in xx:
            val=irfft(block*q,n=CHUNK)[TRAIN-1:min(len(x),stop-j+TRAIN-1)]/np.sqrt(TRAIN)
            candidates=np.flatnonzero(np.abs(val)>.395)
            if len(candidates)>24:
                candidates=candidates[np.argsort(-abs(val[candidates]))[:24]]
            peaks[i].extend((abs(float(val[l])),j+int(l))for l in candidates)
    return peaks

def test(r,peaks,ref):
    from itertools import combinations
    end=min(len(r.y),4096)
    x=np.log(r.y[:end]);locs=[];segment=residual(x[:TRAIN])
    for score,j in sorted(peaks,reverse=True):
        if any(abs(j-k)<end for k in locs)or j+end+1>len(ref):continue
        v=residual(ref[j:j+TRAIN])
        if abs(corr(segment,v))>.365:locs.append(j)
        if len(locs)==6:break
    if not locs:return
    best=(-1.,())
    for m in range(1,min(5,len(locs))+1):
        for parts in combinations(locs,m):
            z=sum(ref[t:t+TRAIN]for t in parts)
            c=corr(segment,residual(z))
            if abs(c)>best[0]:best=(abs(c),parts,c)
    if best[0]<.81:return
    peak,parts,c=best
    sign=1 if c>0 else -1
    z=sum(ref[t:t+end+1]for t in parts)*sign
    def check(a,b,off=0):
        return corr(residual(x[a:b]),residual(z[a+off:b+off]))
    mid=(TRAIN+end)//2
    hold=[check(TRAIN,mid),check(mid,end)]
    shifted=[check(TRAIN,mid,1),check(mid,end,1)]
    if min(hold)<.77 or any(v-u<.28 for v,u in zip(hold,shifted)):return
    return dict(**r.ref(0,end),model=NAME,seed=5489,offsets=sorted(parts),sign=sign,
                training=[0,TRAIN],train_r=peak,test_boundaries=[TRAIN,mid,end],
                segment_r=hold,shifted_r=shifted,grade='fluctuations',
                method='log-scale high-pass, Gaussian sigma 5, equal reference weights')

def search(seq):
    queue=choose(seq);stage=queue[:16]
    report=dict(eligible=len(queue),tested=len(stage),first_limit=1<<22,deep_tested=0,deep_limit=LENGTH)
    if not stage:return [],report
    bank=get_bank()
    ref=bank.values[-(1<<22):]
    groups=propose(ref,stage,0,len(ref));results=[]
    for _,i,_ in stage:
        hit=test(seq[i],groups[i],ref)
        if hit:results.append((i,hit))
    sheets={(seq[i].path,seq[i].sheet)for i,h in results}
    # Search deeper only for remaining traces from the same sheet as a verified profile.
    further=[q for q in queue if (seq[q[1]].path,seq[q[1]].sheet)in sheets and all(i!=q[1]for i,h in results)][:6]
    if further:
        ext=deep();report['deep_tested']=len(further)
        rest=propose(ext,further,0,len(ext))
        for _,i,_ in further:
            hit=test(seq[i],rest[i],ext)
            if hit:results.append((i,hit))
    return [q for i,q in results],report
