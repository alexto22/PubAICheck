"""Search original numbers, ordered measurements and variation on a smooth curve.

The lookup uses just the ordering of two disjoint sets of six values. The
verification uses a longer original series and reports the fitted quantities.
Order and fluctuations alone are never described as replayed measurements.
"""
from functools import lru_cache
import hashlib,json,random,tempfile
import numpy as np
from pathlib import Path
from scipy.ndimage import gaussian_filter1d
from scipy.stats import rankdata
from field_index import get_bank,COMMON,sha
from field_series import corr,ols
from field_quantize import check,grain
from discovery import round_robin

SIZE=720**2
WIDTH=12
window=np.lib.stride_tricks.sliding_window_view

def shape(x):
    return x-gaussian_filter1d(x,1.6,axis=-1)

def encode(rows):
    val=np.zeros(len(rows),dtype='int32')
    for k in (0,6):
        for i in range(5):
            val*=6-i
            for j in range(i+1,6):
                val+=rows[:,k+j]<rows[:,k+i]
    return val

def build(path,bank):
    rows=[];start=0
    with (path/'vectors').open('wb')as fp:
        def add(family,seeds,values,transform):
            nonlocal start
            assert values.shape[0]==len(seeds)
            rows.append(dict(family=family,seeds=list(seeds),start=start,n=values.shape[1],filtered=transform))
            values.astype('<f8',copy=False).tofile(fp)
            start+=values.size
        for blk in bank.refs:
            if blk['tier']!='core':continue
            m=len(blk['keys']);n=blk['length'];a=blk['start']
            add(blk['model'],blk['keys'],bank.values[a:a+n*m].reshape(m,n),False)
        mat=np.empty((len(COMMON),4096))
        for i,s in enumerate(COMMON):
            g=random.Random(s)
            mat[i]=[g.gauss(0,1)for _ in range(mat.shape[1])]
        add('python.Random.gauss',COMMON,mat,False)
        for seeds,n in [(COMMON,12288),(sorted(set(range(256))-set(COMMON)),2048)]:
            for method in ['numpy.RandomState.normal','numpy.default_rng.normal']:
                cls=np.random.RandomState if 'RandomState'in method else np.random.default_rng
                a=np.stack([cls(s).normal(size=n)for s in seeds])
                add(method,seeds,shape(a),True)
    vals=np.memmap(path/'vectors',mode='r',dtype='<f8')
    views=window(vals,WIDTH)
    for filtered,label in [(False,'values'),(True,'smooth')]:
        p=[];q=[]
        for b in rows:
            if b['filtered']!=filtered:continue
            i=b['start'];n=b['n']
            for a in range(i,i+n*len(b['seeds']),131072):
                ix=np.arange(a,min(a+131072,i+n*len(b['seeds'])),dtype=np.int32)
                ix=ix[(ix-i)%n<=n-WIDTH]
                codes=encode(views[ix])
                p.append(ix);q.append(codes)
        pos=np.concatenate(p);codes=np.concatenate(q)
        perm=np.argsort(codes,kind='stable')
        ptr=np.r_[0,np.cumsum(np.bincount(codes,minlength=SIZE))]
        pos[perm].astype('<u4').tofile(path/(label+'.indices'))
        ptr.astype('<u4').tofile(path/(label+'.pointer'))
    files={p.name:sha(p)for p in path.iterdir()if p.is_file()}
    (path/'metadata.json').write_text(json.dumps(dict(blocks=rows,files=files)))

class Index:
    def __init__(self,path):
        meta=json.loads((path/'metadata.json').read_text())
        if not all(sha(path/n)==h for n,h in meta['files'].items()):raise ValueError('Ordinal reference checksum')
        self.entries=meta['blocks']
        self.edges=[b['start']+b['n']*len(b['seeds'])for b in self.entries]
        self.vals=np.memmap(path/'vectors',mode='r',dtype='<f8')
        self.tables={label:tuple(np.memmap(path/(label+'.'+s),mode='r',dtype='<u4')for s in ['indices','pointer'])for label in ['values','smooth']}
    def identify(self,pos):
        b=self.entries[np.searchsorted(self.edges,pos,side='right')]
        i,j=divmod(int(pos)-b['start'],b['n'])
        seed=b['seeds'][i];start=b['start']+i*b['n']
        return b['family'],seed,j,self.vals[start:start+b['n']]
    def lookup(self,mat,mode):
        pos,ptr=self.tables[mode]
        x=encode(mat);left=ptr[x].astype('int64')
        count=ptr[x+1].astype('int64')-left
        size=int(count.sum())
        if not size:return
        keys=np.repeat(np.arange(len(mat)),count)
        offsets=np.arange(size)+np.repeat(left-count.cumsum()+count,count)
        pp=pos[offsets]
        ref=window(self.vals,WIDTH)[pp]
        if mode=='values':
            # A monotone nonlinear transformation preserves order.
            rank=encode(np.concatenate((mat[:,::2],mat[:,1::2]),axis=1))
            same=rank[keys]==encode(np.concatenate((ref[:,::2],ref[:,1::2]),axis=1))
        else:same=False
        data=mat-mat.mean(axis=1,keepdims=True)
        data/=np.maximum(np.linalg.norm(data,axis=1,keepdims=True),1e-100)
        ref-=ref.mean(axis=1,keepdims=True)
        sim=np.einsum('ij,ij->i',data[keys],ref)/np.maximum(np.linalg.norm(ref,axis=1),1e-100)
        for j in np.flatnonzero((sim>=(.975 if mode=='smooth' else .995))|same):
            yield int(keys[j]),int(pp[j]),float(sim[j])

@lru_cache(maxsize=1)
def index():
    driver=get_bank()
    code=hashlib.sha256(('orders-v1'+driver.sig+str(COMMON)+str(WIDTH)+str(SIZE)+'-encoder1').encode()).hexdigest()[:12]
    folder=driver.home/('ordinal-'+code)
    if not folder.exists():
        with tempfile.TemporaryDirectory(dir=driver.home)as tmp:
            p=Path(tmp)/'ref';p.mkdir();build(p,driver)
            try:p.rename(folder)
            except OSError:
                if not folder.exists():raise
    return Index(folder)

def ranked(y,x,model,seed,j):
    if not 60<=len(y)<=2048 or 'uniform'not in model:return
    t=min(32,len(y)//3)
    rank=lambda a:rankdata(a,method='average')
    if len(np.unique(y))<.98*len(y):return
    # Reject a strong trend common to almost any ordered series.
    if abs(corr(np.arange(len(y)),rank(y)))>.55:return
    v=rank(y);u=rank(x)
    q=corr(u,v)
    if q<.999 or sum(abs(u-v)>1)>3:return
    first=corr(rank(y[:t]),rank(x[:t]))
    second=corr(rank(y[t:]),rank(x[t:]))
    if min(first,second)<.995 or corr(u,np.roll(v,1))>.65:return
    return dict(model=model,seed=int(seed),offset=int(j),n=len(y),r=q,grade='ordering only',
                method='rank agreement, not value replay',exact_ranks=int(sum(v==u)),rank_r=[first,second],
                shifted_r=corr(u,np.roll(v,1)),different_ranks=np.flatnonzero(v!=u).tolist())

def noise(y,model,seed,j):
    cls=np.random.RandomState if 'RandomState'in model else np.random.default_rng
    n=len(y)
    if n<60 or n>4096 or j<0:return
    x=cls(seed).normal(size=j+n+1)[j:]
    t=n//3
    def coefficient(a,b,off=0):
        return corr(shape(y[a:b]),shape(x[a+off:b+off]))
    segments=[(0,t),(t,2*t),(2*t,n)]
    rs=[coefficient(a,b)for a,b in segments]
    if min(rs)<.83 or np.mean(rs)<.925:return
    shifted=[coefficient(a,b,1)for a,b in segments]
    if any(a-b<.4 for a,b in zip(rs,shifted)):return
    return dict(model=model,seed=int(seed),offset=int(j),n=n,r=corr(shape(x[:n]),shape(y)),grade='fluctuations',
                training=[0,t],test_boundaries=[t,2*t,n],segment_r=rs,shifted_r=shifted,
                method='linear-scale high-pass, Gaussian sigma 1.6. Nomination uses the first third only.')

def sparse_counts(y,x,model,seed,j):
    if not 35<=len(y)<=512 or not np.all(y==np.round(y)) or np.std(y)<4:return
    keep=y!=0
    if sum(keep)<.8*len(y) or len(np.unique(y))<10:return
    n=len(y);t=n//2
    if min(keep[:t].sum(),keep[t:].sum())<12:return
    if corr(x[keep],y[keep])<.997:return
    a,b=ols(x[keep],y[keep]);valid=abs(y-a-b*x)<=.5000001
    # Preserve every published zero and mismatch in the denominator.
    if sum(valid)<.7*n:return
    segment=[]
    for sl in [slice(0,t),slice(t,n)]:
        sub=keep[sl];value=corr(x[sl][sub],y[sl][sub])
        if value<.99 or np.mean(valid[sl])<.58:return
        segment.append(value)
    return dict(model=model,seed=int(seed),offset=int(j),n=n,r=corr(x[keep],y[keep]),grade='partial counts',
                method='fit on nonzero entries, all observations counted',segment_r=segment,intercept=a,scale=b,
                matched=int(sum(valid)),exceptions=np.flatnonzero(~valid).tolist(),zero_indices=np.flatnonzero(~keep).tolist(),
                residual_max=float(np.max(abs(y-a-b*x))),tolerance=.5000001,shifted_r=corr(np.roll(x,1)[keep],y[keep]))

def check_path(r,model,seed,start,ref,mode):
    if start<0:return
    n=len(r.y)
    if n+start>len(ref) or n>4096:return
    y=r.y;z=ref[start:start+n]
    if mode=='smooth':return noise(y,model,seed,start)
    if n>=60:
        c=corr(y,z)
        if .55<c<.999995:
            h=ranked(y,z,model,seed,start)
            if h:return h
    return check(y,z,model,seed,start)or sparse_counts(y,z,model,seed,start)

def search(seq):
    idx=index()
    out=[];touched=set()
    summary={}
    def windows(i,r,mode):
        n=len(r.y)
        if mode=='smooth':
            if n<60 or n>4096:return
            k=n//3
            yy=shape(r.y[:k]);locations=range(3,max(k-WIDTH-2,3),4)
        else:
            if n<14 or n>4096:return
            yy=r.y
            locations=dict.fromkeys([0,n-WIDTH,(n-WIDTH)//2,*range(2,min(52,n-WIDTH+1),4),*[k for k in (n//2,n//2+4,2*n//3,3*n//4,n-16,n-24)if 0<=k<=n-WIDTH]])
        for j in locations:
            q=yy[j:j+WIDTH]
            if np.ptp(q)<1e-38 or np.all(q[1:]>=q[:-1]) or np.all(q[1:]<=q[:-1]):continue
            yield i,j,q
    for mode,limit in [('values',64000),('smooth',30000)]:
        rows=[];used=set();n=h=0
        def examine():
            nonlocal h
            if not rows:return
            query=np.stack([q for i,j,q in rows])
            for qi,pi,c in idx.lookup(query,mode):
                i,j,_=rows[qi]
                if i in touched:continue
                family,seed,off,ref=idx.identify(pi)
                key=(i,family,seed,off-j)
                if key in used or off+2<j:continue
                used.add(key);h+=1
                if h>3200:break
                trim=max(0,j-off)
                sample=seq[i]
                omit=0
                if trim:
                    from dataclasses import replace
                    sample=replace(sample,start=sample.start+trim,y=sample.y[trim:])
                accept=check_path(sample,family,seed,off-j+trim,ref,mode)
                if not accept and mode=='values' and 15<=len(sample.y)<=256 and c>=.995:
                    # Some tables put the mean immediately after the replicates.
                    for trailing in range(1,min(5,len(sample.y)-13)):
                        y=sample.y[:-trailing]
                        tol=max(1.e-12,1.e-5*np.ptp(y))
                        if abs(sample.y[-trailing]-y.mean())>tol:continue
                        from dataclasses import replace
                        shorter=replace(sample,y=y)
                        accept=check_path(shorter,family,seed,off-j+trim,ref,mode)
                        if accept:
                            omit=trailing
                            accept['following_mean']=float(sample.y[-trailing])
                            accept['following_cells_omitted']=trailing
                            break
                if not accept and mode=='values' and c>=.998 and len(seq[i].y)>=28:
                    from field_fragments import fragment
                    hit=fragment(seq[i].y,j,family,seed,off,ref)
                    if hit:
                        pos,q=hit
                        out.append(dict(**seq[i].ref(pos,q['n']),**q));touched.add(i)
                if accept:
                    out.append(dict(**sample.ref(0,len(sample.y)-omit),**accept));touched.add(i)
            rows.clear()
        for i,j,q in round_robin([windows(i,r,mode)for i,r in enumerate(seq)]):
            n+=1;rows.append((i,j,q))
            if len(rows)>=1024:examine()
            if n>=limit or h>3200:break
        if h<=3200:examine()
        summary[mode]=dict(windows=n,window_limit=n>=limit,proposals=h,proposal_limit=h>3200)
    summary['extra']=max(0,len(out)-250)
    return out[:250],summary
