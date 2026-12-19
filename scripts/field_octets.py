"""Two disjoint eight-point groups reproduced by the same statistical reference.

One rounded eight-point fit is an internal candidate only. Both blocks must
intersect all their rounding intervals with the same reference initializer
at nonoverlapping positions. Never treat a parameter search as a p value.
"""
import os,hashlib,shutil,subprocess,tempfile
from pathlib import Path
from functools import lru_cache
from collections import defaultdict
import numpy as np
from scipy.special import ndtri
from field_series import corr,disjoint
from field_quantize import grain,feasible
from field_index import get_bank,sha,rmat
from discovery import round_robin

SIZE=10000000
WIDTH=6
BITS=26
MASK=(1<<BITS)-1
SCRIPT=Path(__file__).with_name('field_ranges.R')

def symbols(rows):
    key=np.zeros(len(rows),np.uint64)
    for p,q,r in ((0,1,2),(3,4,5),(6,7,0),(1,4,6)):
        a,b,c=rows[:,p],rows[:,q],rows[:,r]
        theta=np.arctan2((a-b)*np.sqrt(3.),(a-c)+(b-c))
        key=(key<<9)|(np.floor((theta+np.pi)*(512/(2*np.pi))).astype(np.uint64)&511)
    return key

def build(out):
    prog=subprocess.Popen(['Rscript','--vanilla',str(SCRIPT),str(SIZE)],stdout=subprocess.PIPE)
    try:
        with out.open('wb')as f:
            for a in range(0,SIZE,16384):
                n=min(16384,SIZE-a)
                data=prog.stdout.read(n*96*8)
                if len(data)!=n*96*8:raise OSError('Reference output incomplete')
                v=np.frombuffer(data,dtype='<f8').reshape(n,96)
                q=ndtri((np.floor(v[:,::2]*2**27)+v[:,1::2])*2**-27)
                k=symbols(q.reshape(-1,8))
                packed=(k<<BITS)|np.arange(a*WIDTH,(a+n)*WIDTH,dtype=np.uint64)
                packed.astype('<u8',copy=False).tofile(f)
        if prog.wait()!=0:raise OSError('R exited before completing references')
    finally:
        if prog.poll()is None:prog.kill();prog.wait()
    vals=np.memmap(out,dtype='<u8',mode='r+')
    vals.sort(kind='quicksort');vals.flush()
    del vals

@lru_cache(maxsize=1)
def reference():
    bank=get_bank()
    dep=Path(__file__).read_bytes().split(b'\ndef neighbours(')[0]
    code=hashlib.sha256(dep+bank.sig.encode()+sha(SCRIPT).encode()).hexdigest()[:16]
    f=bank.home/('octet-'+code+'.u64');h=f.with_suffix('.sha256')
    if not f.exists()or not h.exists():
        if shutil.disk_usage(f.parent).free<1400000000:raise OSError('Insufficient room for short reference index')
        with tempfile.TemporaryDirectory(dir=f.parent)as tmp:
            z=Path(tmp)/'index';sig=Path(tmp)/'sig'
            build(z);sig.write_text(sha(z))
            os.replace(z,f);os.replace(sig,h)
    if f.stat().st_size!=SIZE*WIDTH*8 or sha(f)!=h.read_text().strip():raise ValueError('Short lookup checksum mismatch')
    return np.memmap(f,dtype='<u8',mode='r')

def neighbours(k):
    q=[k]
    for j in (0,9,18,27):
        s=(k>>j)&511
        for delta in (1,511):
            q.append(k-(s<<j)+(((s+delta)&511)<<j))
    return np.stack(q,axis=1)

def windows(seq):
    def spans(i,r):
        n=len(r.y)
        if not 8<=n<=256:return
        for j in dict.fromkeys([*range(0,n-7,8),n-8,*range(min(n-7,8))]):
            y=r.y[j:j+8]
            if len(set(y))==8 and 1<=np.sum(y[1:]>y[:-1])<=6:yield i,j
    yield from round_robin([spans(i,r)for i,r in enumerate(seq)])

def record(r,j,z,key,offset):
    y=r.y[j:j+8];x=z[offset:offset+8]
    if len(x)!=8 or corr(x,y)<.99999:return
    unit,dp,mode=grain(y)
    eps=max(unit*.500001,np.ptp(y)*1.e-11,np.max(abs(np.spacing(y)))*16)
    if eps>np.ptp(y)*.001:return
    line=feasible(x,y,eps)
    if not line:return
    a,b=line
    return dict(**r.ref(j,8),n=8,matched=8,model='R.rnorm',seed=int(key),offset=int(offset),
                grade='corroborated rounded group',resolution=mode,decimal_places=dp,intercept=a,scale=b,
                residual_max=float(max(abs(y-a-b*x))),tolerance=float(eps),exceptions=[],
                r=corr(y,x),shifted_r=corr(y,np.roll(x,1)),
                method='Eight observations fit jointly within rounding intervals. Requires a second disjoint group from the same reference. The groups have separate intercepts and scales.')

def search(seq):
    report=dict(initializers=SIZE,depth=48,windows=0,limit=False,proposals=0)
    if os.environ.get('PUBPEERCHECK_EXTENDED_R','1')=='0' or not shutil.which('Rscript'):
        report.update(omitted='Extended R search disabled or Rscript unavailable');return [],report
    items=[];out=[]
    for i,j in windows(seq):
        items.append((i,j))
        if len(items)>=16000:report['limit']=True;break
    if len(items)<2:return [],report
    report['windows']=len(items)
    idx=reference();y=np.stack([seq[i].y[j:j+8]for i,j in items])
    q=neighbours(symbols(y)).ravel()<<BITS
    lo=np.searchsorted(idx,q);hi=np.searchsorted(idx,q+(1<<BITS))
    bysheet=defaultdict(list)
    for ix,(i,j)in enumerate(items):bysheet[seq[i].path,seq[i].sheet].append(ix)
    choices=defaultdict(list)
    for pos in np.flatnonzero((hi>lo)&(hi-lo<=16)):
        i,j=items[pos//9]
        for packed in idx[lo[pos]:hi[pos]]:
            key,slot=divmod(int(packed)&MASK,WIDTH)
            choices[key].append((i,j,slot*8))
        if len(choices)>=2048:report['limit']=True;break
    report['proposals']=len(choices)
    if not choices:return [],report
    seen=set();checks=0
    for (key,rows),mat in zip(choices.items(),rmat(list(choices),512)):
        z=mat[1]
        for i,j,o in rows:
            first=record(seq[i],j,z,key,o)
            if not first:continue
            report['single_fits']=report.get('single_fits',0)+1
            if checks>=48:report['limit']=True;return out,report
            checks+=1
            other=bysheet[seq[i].path,seq[i].sheet]
            v=y[other];u=np.lib.stride_tricks.sliding_window_view(z,8)
            def norm(a):
                d=a-a.mean(1,keepdims=True)
                return d/np.maximum(np.linalg.norm(d,axis=1,keepdims=True),1.e-50)
            a=norm(v);b=norm(u)
            for ix in range(0,len(other),512):
                for t,p in zip(*np.where((a[ix:ix+512]@b.T)>.99999)):
                    if abs(int(p)-o)<8:continue
                    h,w=items[other[ix+int(t)]]
                    second=record(seq[h],w,z,key,int(p))
                    if not second or not disjoint(first,second):continue
                    if abs(corr(y[other[ix+int(t)]],seq[i].y[j:j+8]))>.99:continue
                    for x,f in [(first,second),(second,first)]:
                        loc=(x['source'],x['sheet'],x['cells'],key)
                        if loc in seen:continue
                        seen.add(loc)
                        out.append(dict(x,corroborated_by={k:f[k]for k in ('sheet','cells','offset','r')}))
    return out,report
if __name__=='__main__':print(len(reference()))
