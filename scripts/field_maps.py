"""Find independent simulated fluctuations across two corresponding arrays.

A common image or surface is allowed. The test asks whether differences
between arrays, beyond a constant and one gain, can be predicted by distinct
segments of one reference sequence on two untouched parts of the grid.
"""
from functools import lru_cache
from collections import defaultdict
import numpy as np
from scipy.fft import rfft,irfft
from openpyxl.utils import get_column_letter
from field_series import corr,ols

def matrices(seq):
    data=defaultdict(dict)
    for r in seq:
        if not 12<=len(r.y)<=256:continue
        data[r.path,r.sheet,r.axis,r.start,len(r.y)][r.line]=r
    found=defaultdict(list);seen=set()
    for (p,t,axis,start,n),rows in data.items():
        keys=np.array(sorted(rows))
        if len(keys)<12:continue
        for line in np.split(keys,np.where(np.diff(keys)>1)[0]+1):
            m=len(line)
            if m<12 or m>256 or m*n<512:continue
            left,top,width,height=(int(line[0]),start,m,n) if axis=='column'else (start,int(line[0]),n,m)
            cells=f'{get_column_letter(left)}{top}:{get_column_letter(left+width-1)}{top+height-1}'
            k=(p,t,cells)
            if k in seen:continue
            seen.add(k)
            a=np.array([rows[q].y for q in line])
            found[p,t,height,width].append((cells,a.T if axis=='column'else a))
    for (p,t,h,w),blocks in found.items():
        for (a,x),(b,y)in zip(blocks,blocks[1:]):
            yield p,t,a,b,x,y

@lru_cache(maxsize=1)
def reference():
    pieces=[];entries=[]
    for s,d in [(5489,1<<19),(42,1<<16),(123,1<<16),(1,1<<16),(0,1<<16)]:
        for method in ('uniform','normal'):
            a=getattr(np.random.RandomState(s),method)(size=d)
            pieces.append((a-.5)*np.sqrt(12.) if method=='uniform'else a)
            entries.append(('numpy.RandomState.'+method,s,a))
    z=np.concatenate(pieces).astype('float32')
    end=np.cumsum([len(v)for v in pieces])
    n=1<<18
    return entries,end,n,[(j,len(z[j:j+n]),rfft(z[j:j+n],n=n))for j in range(0,len(z),n-32768)]

def nominate(d,full):
    m=len(d);v=d-d.mean()
    if np.linalg.norm(v)<=1.e-14:return []
    entries,end,size,parts=reference()
    f=rfft((v/np.linalg.norm(v))[::-1].astype('float32'),n=size)
    candidates=[]
    for j,length,g in parts:
        h=irfft(f*g,n=size)[m-1:length]/np.sqrt(m)
        ids=np.flatnonzero(abs(h)>.315)
        if len(ids)>8:ids=ids[np.argsort(-abs(h[ids]))[:8]]
        for k in ids:
            i=int(np.searchsorted(end,j+k,side='right'))
            if j+k+full>end[i]:continue
            off=int(j+k-(end[i-1] if i else 0))
            candidates.append((float(h[k]),i,off))
    return candidates

def validate(x,y):
    n=len(x);cut=n//2
    # Only the first half enters the alignment search.
    m,s=ols(x[:cut],y[:cut])
    if s<=0 or corr(x[:cut],y[:cut])<.85:return
    delta=y[:cut]-m-s*x[:cut]
    if np.std(delta)<1.e-9*np.std(y[:cut]):return
    cand=nominate(delta,n)
    for negative,i,a in cand:
        if negative>=0:continue
        for positive,j,b in cand:
            if positive<=0 or i!=j or abs(a-b)<n:continue
            model,seed,z=reference()[0][i]
            X=np.column_stack((np.ones(n),x,z[a:a+n],z[b:b+n]))
            coef=np.linalg.lstsq(X[:cut],y[:cut],rcond=1.e-12)[0]
            if not(coef[1]>0 and coef[2]<0<coef[3]):continue
            base=X[:,:2]@coef[:2]
            obs=y-base
            pred=X[:,2:]@coef[2:]
            if corr(obs[:cut],pred[:cut])<.90:continue
            checks=[]
            for u,v in [(cut,cut+n//4),(cut+n//4,n)]:
                o=obs[u:v];p=pred[u:v]
                err=float(np.linalg.norm(o-p)/max(np.linalg.norm(o),1.e-90))
                checks.append(dict(begin=u,end=v,r=corr(o,p),shifted_r=corr(o,np.roll(p,1)),
                                   relative_error=err,maximum_error=float(max(abs(o-p)))))
            if any(h['r']<.9 or h['relative_error']>.45 or abs(h['shifted_r'])>.5 for h in checks):continue
            return dict(model=model,seed=seed,offset=a,partner_offset=b,grade='map difference',
                        r=min(t['r']for t in checks),coefficients=coef.tolist(),training_length=cut,
                        verification=checks,method='Fixed offset, gain and two reference segments. Check residuals on two held-out quarters. The absolute values are not replayed.')

def search(seq):
    jobs=list(matrices(seq));out=[];seen=set()
    scope=dict(eligible=len(jobs),tested=min(len(jobs),16),limit=len(jobs)>16)
    for path,title,a,b,x,y in jobs[:16]:
        for order in ('C','F'):
            rec=validate(x.ravel(order),y.ravel(order))
            if rec:
                out.append(dict(source=path,sheet=title,axis='grid',cells=a,partner=b,shape=list(x.shape),
                            traversal=order,length=x.size,**rec))
                break
    return out,scope
