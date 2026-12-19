"""Bounded short R references for high-precision runs within longer columns.

The sorted lookup holds 36-bit angular keys and 27-bit row locations. Values
and evidence are reconstructed independently by R. This is an optional filter
with interleaved anchors, not an exhaustive scan or an estimate of probability.
"""
from functools import lru_cache
from pathlib import Path
import hashlib,os,shutil,subprocess,tempfile
import numpy as np
from scipy.special import ndtri
from field_index import get_bank,sha,rmat,R_MODELS
from field_quantize import check,grain,feasible
from field_series import corr,ols
from discovery import round_robin

SIZE=10_000_000
BITS=27
MASK=(1<<BITS)-1
WIDTH=12

def symbols(rows):
    key=np.zeros(len(rows),np.uint64)
    for p,q,r in ((0,1,2),(3,4,5),(6,7,8),(9,0,7)):
        a,b,c=rows[:,p],rows[:,q],rows[:,r]
        theta=np.arctan2((a-b)*np.sqrt(3.),(a-c)+(b-c))
        key=(key<<9)|(np.floor((theta+np.pi)*(512/(2*np.pi))).astype(np.uint64)&511)
    return key

def build(out,count=SIZE):
    assert 0<count<=SIZE
    prog=subprocess.Popen(['Rscript','--vanilla',str(Path(__file__).with_suffix('.R')),str(count)],stdout=subprocess.PIPE)
    try:
        with out.open('wb')as f:
            for a in range(0,count,16384):
                n=min(count-a,16384)
                data=prog.stdout.read(n*96*8)
                if len(data)!=n*96*8:raise OSError('Short reference stream incomplete')
                u=np.frombuffer(data,dtype='<f8').reshape(n,96)
                codes=np.empty((n,WIDTH),np.uint64)
                codes[:,:6]=symbols(u.reshape(-1,16)).reshape(n,6)
                for odd in (0,1):
                    v=u[:,odd:96-odd]
                    q=ndtri((np.floor(v[:,::2]*2**27)+v[:,1::2])*2**-27)
                    if odd:q=np.pad(q,((0,0),(0,1)),mode='constant')
                    start=6+3*odd
                    codes[:,start:start+3]=symbols(q.reshape(-1,16)).reshape(n,3)
                packed=(codes.ravel()<<BITS)|np.arange(a*WIDTH,(a+n)*WIDTH,dtype=np.uint64)
                packed.astype('<u8',copy=False).tofile(f)
        if prog.wait()!=0:raise OSError('R reference returned a nonzero status')
    finally:
        if prog.poll()is None:prog.kill();prog.wait()
    vals=np.memmap(out,dtype='<u8',mode='r+')
    vals.sort(kind='quicksort');vals.flush()
    del vals

@lru_cache(maxsize=1)
def reference():
    bank=get_bank()
    # Index identity is determined by the generator, preprocessing and encoding.
    dep=Path(__file__).read_bytes().split(b'\ndef locate(')[0]
    code=hashlib.sha256(dep+bank.sig.encode()+sha(Path(__file__).with_suffix('.R')).encode()).hexdigest()[:16]
    p=bank.home/('prefix-'+code+'.u64')
    digest=p.with_suffix('.sha256')
    if not p.exists() or not digest.exists():
        if shutil.disk_usage(p.parent).free<2_000_000_000:raise OSError('Insufficient room for reference index')
        with tempfile.TemporaryDirectory(dir=p.parent)as tmp:
            data=Path(tmp)/'index';h=Path(tmp)/'sha256'
            build(data);h.write_text(sha(data))
            os.replace(data,p);os.replace(h,digest)
    if p.stat().st_size!=SIZE*WIDTH*8 or sha(p)!=digest.read_text().strip():raise ValueError('Short index mismatch')
    return np.memmap(p,dtype='<u8',mode='r')

def locate(data,idx):
    q=symbols(data)<<BITS
    return np.searchsorted(idx,q),np.searchsorted(idx,q+(1<<BITS))

if __name__=='__main__':print(len(reference()))

def verify(r,j,z,key,model,offset):
    y=r.y[j:j+10]
    x=z[offset:offset+10]
    if len(y)!=10 or len(np.unique(y))<8 or corr(y,x)<.999997:return
    unit,dp,mode=grain(y)
    eps=max(unit*.500001,np.ptp(y)*1.e-11,np.max(abs(np.spacing(y)))*16)
    if eps>np.ptp(y)*.001:return
    line=feasible(x,y,eps)
    if line is None:return
    a,b=line
    for digits in range(-3,13):
        m,s=round(a,digits),round(b,digits)
        if s>0 and np.max(abs(y-m-s*x))<=eps:
            a,b=m,s;break
    # Neighbours were excluded from the ten-index lookup and line fit.
    left=min(j,offset);right=min(len(r.y)-j,len(z)-offset)
    vals=r.y[j-left:j+right];refs=z[offset-left:offset+right]
    ok=abs(vals-(a+b*refs))<=eps
    lo,hi=left,left+10
    while lo>0 and ok[lo-1]:lo-=1
    while hi<len(ok)and ok[hi]:hi+=1
    if hi-lo<12:return
    yy=vals[lo:hi];xx=refs[lo:hi]
    c=corr(yy,xx);shift=corr(yy,np.roll(xx,1))
    if c<.999997 or abs(shift)>.83:return
    return dict(**r.ref(j-left+lo,hi-lo),model=model,seed=int(key),offset=int(offset-left+lo),
                intercept=a,scale=b,grade='bounded prefix replay',n=len(yy),matched=len(yy),r=c,shifted_r=shift,
                tolerance=float(eps),residual_max=float(np.max(abs(yy-a-b*xx))),decimal_places=dp,
                resolution=mode,exceptions=[],fit_cells=r.ref(j,10)['cells'],outside_lookup=hi-lo-10,
                adjacent_disagreements=[int(x-lo) for x in (lo-1,hi) if 0<=x<len(ok)],
                method='Ten values for retrieval and line fit. All adjacent included values checked without refitting.')

def search(seq):
    info=dict(initializers=SIZE,uniform_draws=96,normal_draws=48,odd_normal_draws=47,spacing=16,
              limit=False,windows=0,candidates=0)
    if os.environ.get('PUBPEERCHECK_EXTENDED_R','1')=='0' or not shutil.which('Rscript'):
        info.update(omitted='Extended R search disabled or Rscript unavailable');return [],info
    def spans(i,r):
        n=len(r.y)
        if n<12:return
        if n>1024:info['long_tracks_subsampled']=info.get('long_tracks_subsampled',0)+1
        for j in dict.fromkeys([*range(min(16,n-9)),*range(max(16,n-25),n-9),*range(16,min(n-9,1000))]):
            yield i,j,r.y[j:j+10]
    idx=None;found=[];keys=set()
    def lookup(batch):
        nonlocal idx
        y=np.stack([a[2]for a in batch])
        d=np.diff(y,axis=1)
        keep=np.flatnonzero(((d>0).sum(axis=1)>=2)&((d<0).sum(axis=1)>=2)&((np.diff(np.sort(y,axis=1),axis=1)>0).sum(axis=1)>=7))
        if not len(keep):return
        if idx is None:idx=reference()
        start,end=locate(y[keep],idx)
        for ai in np.flatnonzero(end>start):
            if end[ai]-start[ai]>24:
                info['dense_collisions']=info.get('dense_collisions',0)+1;continue
            i,j,_=batch[keep[ai]]
            for item in idx[start[ai]:end[ai]]:
                if len(keys)>=1536:info['limit']=True;return
                seed,slot=divmod(int(item)&MASK,WIDTH)
                fam=0 if slot<6 else 1 if slot<9 else 2
                found.append((i,j,seed,fam,(slot-(0,6,9)[fam])*16));keys.add(seed)
    # The original pass gives every trace its first windows. A second
    # allowance shares work across sheets, so one exceptionally wide table
    # cannot exhaust the search before smaller sheets reach their interior.
    sheets={}
    total=0
    for i,r in enumerate(seq):
        n=len(r.y)
        if n<12:continue
        total+=min(1016,n-9)
        sheets.setdefault((r.path,r.sheet),[]).append(i)
    def balanced():
        pages=[]
        for ids in sheets.values():
            tracks=[]
            for side in ('column','row'):
                chosen=[i for i in ids if seq[i].axis==side][:8]
                tracks.extend(spans(i,seq[i])for i in chosen)
            pages.append(round_robin(tracks))
        yield from round_robin(pages)
    def entries():
        from itertools import islice
        yield from islice(round_robin([spans(i,r)for i,r in enumerate(seq)]),160000)
        if total>160000:
            yield from islice(balanced(),160000)
    info.update(estimated_windows=total,sheets=len(sheets),initial_limit=160000,sheet_allowance=160000)
    query=[];visited=set()
    for entry in entries():
        if total>160000:
            k=entry[:2]
            if k in visited:continue
            visited.add(k)
        query.append(entry);info['windows']+=1
        if len(query)>=8192:lookup(query);query.clear()
        if info['windows']>=320000 or info['limit']:info['limit']=True;break
    if query:lookup(query)
    info['limit']|=info['windows']<total
    info['candidates']=len(found)
    if not found:return [],info
    keys=sorted(keys)
    table=dict(zip(keys,rmat(keys,512)))
    out={}
    for i,j,key,model,off in found:
        rec=verify(seq[i],j,table[key][model],key,R_MODELS[model],off)
        if rec:
            loc=(i,rec['cells'],model)
            if loc in out:out[loc].setdefault('other_parameterizations',[]).append(dict(seed=int(key),offset=rec['offset']))
            else:out[loc]=rec
    return list(out.values()),info
