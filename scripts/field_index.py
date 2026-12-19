"""Build a reusable, case-free index of public generator outputs for local screening.

Only deterministic reference streams enter the cache. A lookup is never a finding.
"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from functools import lru_cache
import numpy as np
import scipy
from seed_index import expanded
from normal_reference import draw, NAME
from long_search import DEFAULT

LAYOUT="field-index-1"
COMMON=tuple(dict.fromkeys([*DEFAULT,101,111,222,333,555,666,888,999,1001,2000,2010,2015,2016,2017,2018,2019,5489,1234567,12345678,1234567890]))
R_MODELS=['R.runif','R.rnorm','R.rnorm_after_runif']
NP_MODELS=['numpy.RandomState.normal','numpy.RandomState.uniform','numpy.default_rng.normal','numpy.default_rng.uniform']
FAMILIES=NP_MODELS+R_MODELS+[NAME]
CODES={8:((0,3,5),7),6:((0,3),10),18:((0,3,6,9,12,15),3)}

def sha(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def angles(rows,n):
    """Rotation in the two centered contrasts of each triple tracks affine scale."""
    start,bits=CODES[n]
    unit=(1<<bits)/(2*np.pi)
    val=np.zeros(len(rows),dtype='uint32')
    for i in start:
        a,b,c=rows[:,i],rows[:,i+1],rows[:,i+2]
        theta=np.arctan2((a-b)*np.sqrt(3.),(a-c)+(b-c))
        symbol=np.floor((theta+np.pi)*unit).astype('uint32') & ((1<<bits)-1)
        val=(val<<bits)|symbol
    return val

def rmat(keys,n):
    with tempfile.TemporaryDirectory()as tmp:
        src=Path(tmp)/'seeds';out=Path(tmp)/'values'
        src.write_text('\n'.join(map(str,keys)))
        r=subprocess.run(['Rscript','--vanilla',Path(__file__).with_name('field_streams.R'),src,out,str(n)],check=True,capture_output=True,timeout=180)
        return np.fromfile(out,'<f8').reshape(len(keys),3,n)

def cache_id():
    sig=[LAYOUT,np.__version__,scipy.__version__,str(COMMON),str(expanded()),str(CODES)]
    exe=shutil.which('Rscript')
    sig.append(subprocess.check_output([exe,'--version'],stderr=subprocess.STDOUT,timeout=10).decode() if exe else 'No R')
    for file in ('field_index.py','normal_reference.py','field_streams.R'):
        sig.append(sha(Path(__file__).with_name(file)))
    return hashlib.sha256(json.dumps(sig).encode()).hexdigest()[:20]

def build(where):
    """Use small consecutive reference blocks, plus a long default normal stream."""
    paths=[];records=[];index=0
    with (where/'values.f64').open('wb')as f:
        def put(kind,keys,arr,tier):
            nonlocal index
            m,n=arr.shape
            assert len(keys)==m
            records.append(dict(model=kind,start=index,length=n,keys=list(keys),tier=tier))
            np.asarray(arr,'<f8').tofile(f);index+=m*n
        for keys,n,tier in [(COMMON,12288,'core'),(sorted(set(expanded())-set(COMMON)),64,'calendar')]:
            for kind in NP_MODELS:
                family,dist=kind.split('.')[1:]
                mat=np.empty((len(keys),n))
                rs=np.random.RandomState(0)
                for i,k in enumerate(keys):
                    if family=='RandomState':
                        rs.seed(k);rng=rs
                    else:rng=np.random.default_rng(k)
                    mat[i]=getattr(rng,dist)(size=n)
                put(kind,keys,mat,tier)
            if shutil.which('Rscript'):
                r=rmat(keys,n)
                for j,kind in enumerate(R_MODELS):put(kind,keys,r[:,j,:],tier)
            keys=[k for k in keys if k!=5489]
            put(NAME,keys,np.stack([draw(k,n)for k in keys]),tier)
        put(NAME,[5489],draw(5489,4194304).reshape(1,-1),'deep')
    paths.append('values.f64')
    a=np.memmap(where/paths[0],mode='r',dtype='<f8')
    for m in CODES:
        count=1<<(len(CODES[m][0])*CODES[m][1])
        offsets=[];codes=[]
        for rec in records:
            if (m==6 and rec['tier']!='core') or (m==18 and rec['tier']=='calendar'):continue
            n=rec['length'];start=rec['start'];length=n*len(rec['keys'])
            for i in range(start,start+length,262144):
                indices=np.arange(i,min(i+262144,start+length),dtype='uint32')
                off=(indices-start)%n
                indices=indices[(off<=n-m)&(off<1024 if m==6 else True)]
                z=np.lib.stride_tricks.sliding_window_view(a,m)[indices]
                codes.append(angles(z,m));offsets.append(indices)
        keys=np.concatenate(codes);pos=np.concatenate(offsets)
        del codes,offsets
        ordering=np.argsort(keys,kind='stable')
        zero=np.r_[0,np.cumsum(np.bincount(keys,minlength=count))]
        lo,hi=f'{m}.ptr',f'{m}.pos'
        zero.astype('<u4').tofile(where/lo)
        pos[ordering].astype('<u4').tofile(where/hi)
        paths.extend([lo,hi])
        del ordering,keys,pos
    meta=dict(signature=cache_id(),blocks=records,digests={p:sha(where/p)for p in paths})
    (where/'meta.json').write_text(json.dumps(meta,separators=(',',':')))

class Bank:
    def __init__(self,where,validate=True):
        self.home=where
        meta=json.loads((where/'meta.json').read_text())
        self.sig=meta['signature']
        if validate:
            if self.sig!=cache_id() or any(sha(where/p)!=h for p,h in meta['digests'].items()):
                raise ValueError('Reference index mismatch. Rebuild in a fresh cache.')
        self.refs=meta['blocks']
        self.ends=[r['start']+r['length']*len(r['keys'])for r in self.refs]
        self.values=np.memmap(where/'values.f64',mode='r',dtype='<f8')
        self.tables={n:tuple(np.memmap(where/(str(n)+'.'+p),mode='r',dtype='<u4') for p in ('ptr','pos')) for n in CODES}
    def identify(self,position):
        r=self.refs[int(np.searchsorted(self.ends,position,side='right'))]
        j,k=divmod(int(position)-r['start'],r['length'])
        start=r['start']+j*r['length']
        return r['model'],r['keys'][j],k,self.values[start:start+r['length']]
    def matches(self,windows,n,minimum):
        code=angles(windows,n);ptr,idx=self.tables[n]
        left=ptr[code].astype('int64');num=ptr[code+1].astype('int64')-left
        X=windows-windows.mean(axis=1,keepdims=True)
        X/=np.maximum(1.e-140,np.linalg.norm(X,axis=1)[:,None])
        padded=np.lib.stride_tricks.sliding_window_view(self.values,n)
        # Some nearly monotone windows have large buckets. Chunk the expansion.
        for j in range(0,len(windows),256):
            counts=num[j:j+256];m=int(counts.sum())
            if m==0:continue
            ids=np.repeat(np.arange(j,j+len(counts)),counts)
            loc=np.repeat(left[j:j+256]-counts.cumsum()+counts,counts)+np.arange(m)
            for k in range(0,m,16384):
                positions=idx[loc[k:k+16384]]
                rows=ids[k:k+16384]
                Y=padded[positions];Y-=Y.mean(axis=1,keepdims=True)
                corr=np.einsum('ij,ij->i',Y,X[rows])/np.maximum(1.e-90,np.linalg.norm(Y,axis=1))
                for p in np.flatnonzero(corr>=minimum):
                    yield int(rows[p]),int(positions[p]),float(corr[p])

@lru_cache(maxsize=1)
def get_bank():
    home=Path(os.environ.get('PUBPEERCHECK_CACHE',Path.home()/'.cache/pubpeercheck'))
    home.mkdir(mode=0o700,parents=True,exist_ok=True)
    directory=home/cache_id()
    if not directory.exists():
        if shutil.disk_usage(home).free<950_000_000:raise OSError('Need space to create reference cache')
        with tempfile.TemporaryDirectory(dir=home)as folder:
            part=Path(folder)/'data';part.mkdir();build(part)
            try:part.rename(directory)
            except OSError:
                if not directory.exists():raise
    return Bank(directory)
if __name__=='__main__':
    bank=get_bank();print(bank.sig,len(bank.values),len(bank.refs))
