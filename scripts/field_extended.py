"""Optional extended grid for precise R-style measurements.

A read-only cache encodes the shapes of non-overlapping reference prefixes.
Candidates are always regenerated in R and validated in the source units.
A numeric identifier is never itself evidence of a particular software package.
"""
from functools import lru_cache
from pathlib import Path
import hashlib,os,shutil,subprocess,tempfile
import numpy as np
from scipy.special import ndtri
from field_index import get_bank,sha,rmat,R_MODELS
from field_quantize import check
from discovery import round_robin

SIZE=1000000
DISTANCE=16
CODE_BITS=26
MASK=(1<<CODE_BITS)-1
LENGTH=12

def symbols(rows):
    """Four independent, scale and location invariant triplet order contrasts."""
    v=np.zeros(len(rows),dtype=np.uint64)
    for j in range(0,LENGTH,3):
        a,b,c=rows[:,j],rows[:,j+1],rows[:,j+2]
        t=np.arctan2((a-b)*np.sqrt(3),(a-c)+(b-c))
        code=(np.floor((t+np.pi)*(512/(2*np.pi))).astype(np.uint64)&511)
        v=(v<<9)|code
    return v

def build(out,count=SIZE):
    assert 0<count<=SIZE
    helper=Path(__file__).with_suffix('.R')
    prog=subprocess.Popen(['Rscript','--vanilla',str(helper),str(count)],stdout=subprocess.PIPE)
    try:
        with out.open('wb')as f:
            for a in range(0,count,4096):
                n=min(count-a,4096)
                data=prog.stdout.read(n*512*8)
                if len(data)!=n*512*8:raise OSError('R reference stream incomplete')
                u=np.frombuffer(data,dtype='<f8').reshape(n,512)
                codes=np.empty((n,64),np.uint64)
                codes[:,:32]=symbols(u.reshape(-1,DISTANCE)).reshape(n,32)
                for odd in (0,1):
                    v=u[:,odd:512-odd]
                    q=ndtri((np.floor(v[:,::2]*2**27)+v[:,1::2])*2**-27)
                    if odd:q=np.pad(q,((0,0),(0,1)),mode='constant')
                    start=32+16*odd
                    codes[:,start:start+16]=symbols(q.reshape(-1,DISTANCE)).reshape(n,16)
                pp=(codes.ravel()<<CODE_BITS)|np.arange(a*64,(a+n)*64,dtype=np.uint64)
                pp.astype('<u8',copy=False).tofile(f)
        if prog.wait()!=0:raise OSError('R reference returned a nonzero status')
    finally:
        if prog.poll()is None:prog.kill();prog.wait()
    vals=np.memmap(out,dtype='<u8',mode='r+')
    vals.sort(kind='quicksort');vals.flush()
    del vals

@lru_cache(maxsize=1)
def reference():
    bank=get_bank()
    code=hashlib.sha256((bank.sig+sha(__file__)+sha(Path(__file__).with_suffix('.R'))).encode()).hexdigest()[:16]
    p=bank.home/('grid-'+code+'.u64')
    digest=p.with_suffix('.sha256')
    if not p.exists() or not digest.exists():
        if shutil.disk_usage(p.parent).free<1_200_000_000:raise OSError('Insufficient room for extended index')
        with tempfile.TemporaryDirectory(dir=p.parent)as tmp:
            data=Path(tmp)/'index';h=Path(tmp)/'sha256'
            build(data);h.write_text(sha(data))
            os.replace(data,p);os.replace(h,digest)
    if p.stat().st_size!=SIZE*64*8 or sha(p)!=digest.read_text().strip():raise ValueError('Extended index mismatch')
    return np.memmap(p,dtype='<u8',mode='r')

def extract(seq):
    # Do not skip the middle of a series solely because it is long. The window
    # cap is shared in round-robin order across the visible ranges.
    def spans(i,y):
        n=len(y)
        if n<16:return
        for j in dict.fromkeys([*range(min(16,n-11)),*range(max(16,n-27),n-11),*range(16,min(n-11,512),4)]):
            a=y[j:j+12]
            if np.ptp(a)<1.e-40 or len(np.unique(a))<9:continue
            d=np.diff(a)
            if np.count_nonzero(d>0)<2 or np.count_nonzero(d<0)<2:continue
            yield i,j,a
    yield from round_robin([spans(i,r.y)for i,r in enumerate(seq)])

def search(seq):
    report=dict(initializers=SIZE,draws=512,spacing=DISTANCE,windows=0,candidates=0,limit=False)
    if os.environ.get('PUBPEERCHECK_EXTENDED_R','1')=='0' or not shutil.which('Rscript'):
        report.update(omitted='Extended R search disabled or Rscript unavailable');return [],report
    query=[];matches=[];seen=set();seeds=set();idx=None
    def flush():
        nonlocal idx
        if not query:return
        if idx is None:idx=reference()
        q=symbols(np.stack([s[2]for s in query]))<<CODE_BITS
        begin=np.searchsorted(idx,q);end=np.searchsorted(idx,q+(1<<CODE_BITS))
        for it in np.flatnonzero(end>begin):
            i,j,_=query[it]
            if end[it]-begin[it]>32:
                report['dense_collisions']=report.get('dense_collisions',0)+1;continue
            for number in idx[begin[it]:end[it]]:
                seed,key=divmod(int(number)&MASK,64)
                variant=0 if key<32 else 1 if key<48 else 2
                off=(key-(0,32,48)[variant])*16
                if (i,seed,variant,off-j)in seen:continue
                if len(seeds)>=1024 or len(matches)>=3000:
                    report['limit']=True;return
                seen.add((i,seed,variant,off-j));seeds.add(seed)
                matches.append((i,seed,variant,j,off))
        query.clear()
    for part in extract(seq):
        query.append(part);report['windows']+=1
        if len(query)>=4096:flush()
        if report['limit']or report['windows']>=90000:report['limit']=True;break
    if query and len(matches)<3000:flush()
    report['candidates']=len(matches)
    if not seeds:return [],report
    keys=sorted(seeds);table=dict(zip(keys,rmat(keys,1024)))
    outputs=[]
    for i,s,v,j,off in matches:
        ref=table[s][v];a=max(0,j-off);k=off-j+a
        y=seq[i].y[a:a+min(len(ref)-k,512)];x=ref[k:k+len(y)]
        if len(y)<16:continue
        rec=check(y,x,R_MODELS[v],s,k)
        if not rec or rec['r']<.999999 or rec['tolerance']>np.ptp(y)*1.e-4:continue
        outputs.append(dict(**seq[i].ref(a,len(y)),**rec,extended=True))
    return outputs,report

if __name__=='__main__':print(len(reference()))
