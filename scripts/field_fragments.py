"""Validate bounded sections of larger series and resume a replay across blank cells."""
from collections import defaultdict
import numpy as np
from field_series import corr,ols
from field_quantize import check
from linkage import coord

def fragment(y,off,model,seed,index,ref):
    left=max(0,off-index)
    right=min(len(y),off+len(ref)-index)
    if right-left<20:return
    # The anchor can be close to an internal boundary. Start from one local
    # portion, then stop at incompatible entries rather than dropping them.
    for width in (48,28,16):
        n=min(width,right-left)
        for a in dict.fromkeys([max(left,min(off-n//2,right-n)),min(off,right-n),max(left,off+8-n)]):
            j=index+a-off
            v=y[a:a+n];z=ref[j:j+n]
            if corr(v,z)<.998:continue
            rec=check(v,z,model,seed,j)
            if not rec:continue
            lo=max(left,a-4096);hi=min(right,a+n+4096)
            err=abs(y[lo:hi]-rec['intercept']-rec['scale']*ref[index+lo-off:index+hi-off])
            bad=err>rec['tolerance']
            before=np.flatnonzero(bad[:a-lo]);after=np.flatnonzero(bad[a+n-lo:])
            begin=int(lo+before[-1]+1) if len(before)else lo
            end=int(a+n+after[0]) if len(after)else hi
            rec=dict(rec,offset=int(index+begin-off),n=end-begin,matched=end-begin,
                     residual_max=float(np.max(err[begin-lo:end-lo])),anchor=[int(a),int(n)])
            z=ref[index+begin-off:index+end-off];v=y[begin:end]
            rec.update(r=corr(v,z),shifted_r=corr(v,np.roll(z,1)))
            if rec['r']<.997 or rec['shifted_r']>.82:continue
            return begin,rec

def gaps(seq,proposals):
    """Retest the full rectangular span of adjacent columns, keeping blank positions."""
    groups=defaultdict(set)
    for item in proposals:
        if item.get('n',0)<24 or item.get('r',0)<.999 or item['model'] not in (
                'numpy.RandomState.uniform','numpy.RandomState.normal','numpy.default_rng.uniform','numpy.default_rng.normal'):continue
        if item.get('offset')!=0 or item.get('matched')!=item['n']:continue
        key=(item['source'],item['sheet'],item['axis'])
        groups[key].add((item['model'],item['seed']))
    scans=defaultdict(lambda:defaultdict(list))
    for line in seq:
        key=(line.path,line.sheet,line.axis)
        if key in groups:scans[key][line.line].append(line)
    hits=[];count=0;limit=False
    for key,collection in scans.items():
        for model,seed in sorted(groups[key])[:10]:
            C=np.random.RandomState if 'RandomState'in model else np.random.default_rng
            generator=C(seed)
            z=getattr(generator,model.split('.')[-1])(size=131072)
            for k,parts in collection.items():
                if not 2<=len(parts)<=64:continue
                pieces=sorted(parts,key=lambda r:r.start)
                off=pieces[0].start;length=pieces[-1].start+len(pieces[-1].y)-off
                if not 96<=length<=24000:continue
                if sum(len(p.y)for p in pieces)<.6*length:continue
                indices=np.concatenate([np.arange(len(p.y))+p.start-off for p in pieces])
                if len(np.unique(indices))!=len(indices):continue
                values=np.concatenate([p.y for p in pieces])
                test=min(48,len(values)//3)
                if not np.std(values[:test]):continue
                for j in range(0,min(len(z)-length+1,32*length),length):
                    count+=1
                    if count>12000:limit=True;break
                    x=z[j+indices[:test]]
                    if corr(values[:test],x)<.998:continue
                    start=check(values[:test],x,model,seed,j)
                    if not start:continue
                    x=z[j+indices]
                    errors=abs(values-start['intercept']-start['scale']*x)
                    valid=errors<=start['tolerance']
                    if not np.all(valid):continue
                    before=corr(values[:test],x[:test]);after=corr(values[test:],x[test:])
                    shifted=corr(values,np.roll(x,1))
                    if after<.997 or shifted>.8:continue
                    row=dict(start,**pieces[0].ref(0,length))
                    row.update(n=len(values),matched=len(values),residual_max=float(np.max(errors)),
                               r=corr(values,x),shifted_r=shifted,grade='gapped replay',
                               segment_r=[before,after],training_points=test,skipped=length-len(values),
                               occupied=[p.ref()['cells']for p in pieces],
                               method='hold positions through gaps, test the same coefficients on every observed value')
                    hits.append(row);break
                if limit:break
            if limit:break
        if limit:break
    return hits,dict(trials=count,limit=limit)
