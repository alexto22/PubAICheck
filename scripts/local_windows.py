"""Bounded within-series search for localized affine profiles with five unused cells."""
import numpy as np
from scipy.spatial import cKDTree
from functools import lru_cache
from field_prefix import unit
from field_index import get_bank

@lru_cache(maxsize=1)
def references():
    bank=get_bank()
    keys=[];values=[]
    for block in bank.refs:
        if block['tier']!='core':continue
        for j,seed in enumerate(block['keys']):
            start=block['start']+j*block['length']
            vals=bank.values[start:start+265]
            values.append(np.lib.stride_tricks.sliding_window_view(vals,10))
            keys.extend((block['model'],int(seed),i) for i in range(256))
    mat=np.vstack(values)
    return cKDTree(unit(mat[:,:5])),keys,mat

def search(seq):
    # Reserve separate quotas by orientation. No query uses the back five cells.
    scope=dict(windows=0,proposals=0,truncated=False,reference_offsets=256,
               validation_cells=5,relative_tolerance=.001)
    found=[]
    for axis in ('row','column'):
        todo=[];ranges=[]
        for s in seq:
            if s.axis!=axis or not 11<=len(s.y)<=256:continue
            count=min(len(s.y)-9,12000-len(todo))
            if not count:
                scope['truncated']=True
                break
            ranges.append(np.lib.stride_tricks.sliding_window_view(s.y,10)[:count])
            todo.extend((s,j) for j in range(count))
            if count<len(s.y)-9:scope['truncated']=True
        if not todo:continue
        tree,keys,mat=references()
        data=np.vstack(ranges)
        distance,index=tree.query(unit(data[:,:5]),distance_upper_bound=.003)
        scope['windows']+=len(todo)
        used=set()
        for q in np.flatnonzero(np.isfinite(distance)):
            s,j=todo[q]
            if (id(s),j) in used:continue
            scope['proposals']+=1
            x=mat[index[q]];y=data[q];a=x[:5];b=y[:5]
            scale=float(np.ptp(b))
            if scale<=max(abs(b).max()*1e-10,1e-24) or len(np.unique(y))<9:continue
            slope=float((a-a.mean())@(b-b.mean())/np.sum((a-a.mean())**2))
            if slope<=0:continue
            intercept=float(b.mean()-slope*a.mean())
            err=abs(y-(intercept+slope*x))
            if not np.isfinite(err).all() or max(err)>.001*scale:continue
            model,seed,pos=keys[index[q]]
            found.append(dict(**s.ref(j,10),model=model,seed=seed,offset=pos,
                grade='local affine profile',n=10,training_cells=s.ref(j,5)['cells'],
                withheld=5,withheld_cells=s.ref(j+5,5)['cells'],withheld_matched=5,
                tolerance=.001*scale,intercept=intercept,scale=slope,
                residual_max=float(max(err)),validation_max_error=float(max(err[5:])),
                method='Approximate profile. Fit five cells, predict five within 0.1% of training range. Check raw precision and alternative explanations.'))
            used.update((id(s),i) for i in range(j,j+10))
            if len(found)>=80:
                scope['truncated']=True
                return found,scope
    return found,scope
