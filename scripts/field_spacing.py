"""Screen evenly separated reference blocks and signed, smooth real-valued traces."""
from functools import lru_cache
import tempfile,os,shutil
from pathlib import Path
import numpy as np
from field_profiles import residual,propose,TRAIN,choose
from field_index import get_bank,sha
from field_blocks import block_draws
from normal_reference import NAME
from field_series import corr

N=1<<26
@lru_cache(maxsize=1)
def wide():
    base=get_bank().home
    key='profile-'+sha(Path(__file__).with_name('field_blocks.py'))[:12]
    p=base/(key+'.f32');d=p.with_suffix('.sha256')
    if not p.exists() or not d.exists():
        if shutil.disk_usage(base).free<800000000:raise OSError('Not enough space for profile bank')
        with tempfile.TemporaryDirectory(dir=base)as tmp:
            a=Path(tmp)/'bank';b=Path(tmp)/'sha'
            with a.open('wb')as f:
                for block in block_draws(5489,N):
                    block.astype('<f4').tofile(f)
            b.write_text(sha(a))
            os.replace(a,p);os.replace(b,d)
    if sha(p)!=d.read_text().strip()or p.stat().st_size!=N*4:raise ValueError('Invalid float profile bank')
    z=np.memmap(p,'<f4',mode='r')
    if not np.array_equal(z[:1<<22],get_bank().values[-(1<<22):].astype('<f4')):raise ValueError('Inconsistent profile references')
    return z

def validate(r,x,z,offsets,method):
    end=min(4096,len(x));locs=[];q=residual(x[:TRAIN])
    for j in offsets:
        if j<0 or j+end+1>len(z) or any(abs(k-j)<end for k in locs):continue
        if abs(corr(q,residual(np.array(z[j:j+TRAIN],float))))>=.35:locs.append(j)
        if len(locs)>=6:break
    if not locs:return
    from itertools import combinations
    best=(-1,(),0.)
    for m in range(1,min(5,len(locs))+1):
        for parts in combinations(locs,m):
            c=corr(q,residual(sum(np.asarray(z[p:p+TRAIN],float)for p in parts)))
            if abs(c)>best[0]:best=(abs(c),parts,c)
    peak,parts,co=best
    if peak<.81:return
    sign=1 if co>0 else -1
    t=sign*sum(np.asarray(z[p:p+end+1],float)for p in parts)
    mid=(end+TRAIN)//2
    def verify(off):
        return [corr(residual(x[a:b]),residual(t[a+off:b+off]))for a,b in [(TRAIN,mid),(mid,end)]]
    hold=verify(0);decoy=verify(1)
    if min(hold)<.77 or min(v-u for v,u in zip(hold,decoy))<.28:return
    return dict(**r.ref(0,end),model=NAME,seed=5489,offsets=sorted(parts),sign=sign,
                training=[0,TRAIN],train_r=peak,test_boundaries=[TRAIN,mid,end],
                segment_r=hold,shifted_r=decoy,grade='fluctuations',method=method)

def strides(seq):
    queue=choose(seq)
    info=dict(eligible=len(queue),tested=0,unique_lengths=0,ceiling=N)
    out=[];tested={};omitted=0
    for _,i,x in queue:
        r=seq[i];n=len(r.y)
        if not 840<=n<=4096:continue
        if info['tested']>=48 or n not in tested and len(tested)>=10:
            omitted+=1;continue
        # A common form is a repeated block, followed by a fixed number of
        # unrelated draws. Probe against the observed length plus decimal gaps.
        z=wide()
        if n not in tested:
            positions=np.unique(np.concatenate([np.arange(0,len(z)-n-1,n+gap)[:12000] for gap in [0,1000,10000,100000]]))
            # Bound memory by using separate chunks of the reference matrix.
            tested[n]=positions
        positions=tested[n]
        info['tested']+=1
        ref=np.lib.stride_tricks.sliding_window_view(z,TRAIN)
        scores=[];normalized=np.asarray(x/np.linalg.norm(x),np.float32)
        for start in range(0,len(positions),4096):
            p=positions[start:start+4096]
            val=ref[p]@normalized/np.sqrt(TRAIN)
            scores.extend((float(abs(val[j])),int(p[j]))for j in np.flatnonzero(abs(val)>.37))
        if scores:
            rec=validate(r,np.log(r.y),z,[j for _,j in sorted(scores,reverse=True)],
                         'regular gaps, log-scale high-pass, Gaussian sigma 5, equal reference weights')
            if rec:out.append(rec)
    info.update(unique_lengths=len(tested),omitted=omitted)
    return out,info

def linear(seq):
    chosen=[];seen=set()
    for i,r in enumerate(seq):
        if not 840<=len(r.y)<=65536:continue
        a=r.y[:TRAIN]
        if len(np.unique(a))<120 or a.tobytes()in seen:continue
        v=residual(a);std=np.std(v)
        if std<max(np.std(a)*1e-5,1.e-45) or max(abs(v))>15*std:continue
        # Give signed data a separate allocation. Positive spectra already
        # receive logarithmic treatment in the companion search.
        if min(a)>0:continue
        seen.add(a.tobytes())
        chosen.append((1,i,v))
    stage=chosen[:14];out=[]
    report=dict(eligible=len(chosen),tested=len(stage),limit=1<<22)
    if stage:
        z=get_bank().values[-(1<<22):]
        peaks=propose(z,stage,0,len(z))
        for _,i,_ in stage:
            q=validate(seq[i],seq[i].y,z,[j for _,j in sorted(peaks[i],reverse=True)],
                       'linear-scale high-pass, Gaussian sigma 5, equal reference weights')
            if q:out.append(q)
    return out,report
