"""Screen neighboring batches with separate units or scales.

Discover reference positions with the first eight observations. A shorter suffix
must never serve as independent corroboration. Require held-back observations,
direct replay within the printed resolution and a second, nonoverlapping batch.
"""
from collections import defaultdict
from functools import lru_cache
import numpy as np
from scipy.spatial import cKDTree
from field_index import get_bank
from field_series import corr, ols, disjoint, simple
from replay_fit import step
from discovery import round_robin

PREFIX=8
EXTEND=2
DIST=.07746  # correlation >= .997 on centered unit vectors
MAX_WINDOWS=80000
MAX_TEMPLATES=1600


def unit(x):
    x=x-x.mean(axis=1,keepdims=True)
    return x / np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1.e-90)


@lru_cache(maxsize=1)
def template():
    idx=get_bank()
    starts=[]
    for block in idx.refs:
        if block['tier']=='calendar':continue
        length=block['length']
        base=block['start']+np.arange(len(block['keys']))*length
        starts.append((base[:,None]+np.arange(min(1024,length)-PREFIX-EXTEND+1)).ravel())
    starts=np.concatenate(starts)
    y=np.lib.stride_tricks.sliding_window_view(idx.values,PREFIX)[starts]
    return cKDTree(unit(y),leafsize=24),starts


def initial(y,z):
    v=y[:PREFIX];u=z[:PREFIX]
    places=step(v)
    if places is None or places>10 or len(np.unique(v))<6:return
    tol=max(.500001*10.**-places,abs(np.spacing(np.max(abs(v))))*16)
    if tol>.018*np.ptp(v):return
    a,b=ols(u,v)
    if b<=0:return
    def compact(x):
        return list(dict.fromkeys(simple(x)[:4]+[0.]))
    # Resolve the coefficients without searching any held-out values.
    options=[]
    for i,m in enumerate(compact(a)):
        for j,s in enumerate(compact(b)):
            if s<=0:continue
            d=abs(v-(m+s*u))
            if max(d)<=tol:options.append((i+j,max(d),m,s))
    if not options:return
    _,_,a,b=min(options)
    return a,b,tol,places


def check(seg,off,kind,seed,start,ref):
    n=min(128,len(seg.y)-off,len(ref)-start)
    if n<PREFIX+EXTEND:return
    y=seg.y[off:off+n];z=ref[start:start+n]
    params=initial(y,z)
    if params is None:return
    a,b,tol,dp=params
    errors=np.abs(y-(a+b*z))
    valid=(errors<=tol)&(np.abs(y-np.round(y,dp))<=np.abs(np.spacing(y))*8)
    size=int(next(iter(np.flatnonzero(~valid)),n))
    if size<PREFIX+EXTEND:return
    y=y[:size];z=z[:size]
    if corr(y,z)<.997 or corr(y,np.roll(z,1))>.85:return
    return dict(**seg.ref(off,size),model=kind,seed=int(seed),offset=int(start),intercept=a,scale=b,
                r=corr(y,z),grade='linked batches',n=size,matched=size,
                tolerance=float(tol),decimal_places=dp,exceptions=[],
                residual_max=float(errors[:size].max()),shifted_r=corr(y,np.roll(z,1)),
                training=PREFIX,validation=size-PREFIX,method='separate affine batches')


def nearby(x,y):
    if x['source']!=y['source'] or x['sheet']!=y['sheet'] or x['axis']!=y['axis']:return False
    if not disjoint(x,y):return False
    left,right=sorted((x,y),key=lambda z:z['offset'])
    return 0<=right['offset']-left['offset']-left['n']<=256


def validate_neighbor(seq,anchors,bank):
    """Two matching columns predict a third with no fitting on that column."""
    by_line=defaultdict(list)
    for seg in seq:
        by_line[seg.path,seg.sheet,seg.axis,seg.line].append(seg)
    output=[]
    def context(seg):
        return seg.path,seg.sheet,seg.axis
    for records in anchors.values():
        by_pos={(seg.line,item['offset']):(seg,j,item,ref)for seg,j,item,ref in records}
        for seg,j,item,ref in records:
            size=item['n']
            for delta in (-1,1):
                for sign in (-1,1):
                    ahead=item['offset']+sign*size
                    prior=by_pos.get((seg.line-delta,item['offset']-sign*size))
                    if prior is None or ahead<0 or ahead+size>len(ref):continue
                    other,k,anchor,_=prior
                    if seg.start+j!=other.start+k or (seg.line+delta,ahead)in by_pos:continue
                    for nxt in by_line[(*context(seg),seg.line+delta)]:
                        shift=seg.start+j-nxt.start
                        if shift<0 or shift+size>len(nxt.y):continue
                        y=nxt.y[shift:shift+size]
                        if step(y)!=item['decimal_places']:continue
                        z=ref[ahead:ahead+size]
                        error=abs(y-(item['intercept']+item['scale']*z))
                        if max(error)>item['tolerance']or corr(y,z)<.997:continue
                        r=dict(item,**nxt.ref(shift,size))
                        r.update(offset=ahead,r=corr(y,z),shifted_r=corr(y,np.roll(z,1)),
                                 residual_max=float(max(error)),training=0,validation=size,
                                 method='fixed continuation from adjacent batches',
                                 predicted_from=[anchor['cells'],item['cells']])
                        output.append(r)
    return output


def search(seq):
    info=dict(windows=0,templates=0,eligible=0,window_limit=False,template_limit=False,records_omitted=0)
    def windows(i,r):
        if not 10<=len(r.y)<=512:return
        for k in range(len(r.y)-9):
            y=r.y[k:k+PREFIX]
            if max(y)==min(y):continue
            yield i,k
    bank=get_bank()
    pool=defaultdict(list)
    anchors=defaultdict(list)
    rows=[]
    def batch():
        if not rows:return
        index,start=template()
        query=unit(np.array([seq[i].y[j:j+PREFIX]for i,j in rows]))
        info['windows']+=len(rows)
        candidates=index.query_ball_point(query,DIST,workers=1,return_sorted=True)
        for (i,j),matches in zip(rows,candidates):
            for loc in matches:
                if info['templates']>=MAX_TEMPLATES:
                    info['template_limit']=True
                    return
                info['templates']+=1
                kind,seed,off,ref=bank.identify(start[loc])
                a=check(seq[i],j,kind,seed,off,ref)
                if not a:continue
                pool[kind,seed,a['sheet']].append(a);info['eligible']+=1
                anchors[tuple(a[key]for key in ('source','sheet','axis','model','seed','n','decimal_places','intercept','scale'))].append((seq[i],j,a,ref))
        rows.clear()
    for i,j in round_robin([windows(i,r)for i,r in enumerate(seq)]):
        if info['windows']+len(rows)>=MAX_WINDOWS:info['window_limit']=True;break
        rows.append((i,j))
        if len(rows)>=4096:batch()
        if info['template_limit']:break
    if not info['template_limit']:batch()
    output=[]
    extra=validate_neighbor(seq,anchors,bank)
    info['heldout_batches']=len(extra)
    for item in extra:pool[item['model'],item['seed'],item['sheet']].append(item)
    for group in pool.values():
        chosen=[]
        for a in sorted(group,key=lambda t:-t['n']):
            if all(disjoint(a,b) for b in chosen):chosen.append(a)
        for x in chosen:
            for y in chosen:
                if not nearby(x,y):continue
                x['corroborated_by']={k:y[k]for k in ('sheet','cells','offset','n','matched','grade')}
                output.append(x);break
    info['records_omitted']=max(0,len(output)-300)
    return output[:300],info
