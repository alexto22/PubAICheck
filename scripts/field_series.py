"""Bounded cross-series and long-offset screening. Keep claims out of this pass."""
from collections import Counter, defaultdict
from itertools import combinations
import numpy as np
from field_index import get_bank
from replay_fit import step
from discovery import round_robin

def corr(x,y):
    a,b=x-x.mean(),y-y.mean()
    return float(np.clip(np.dot(a,b)/max(1.e-150,np.linalg.norm(a)*np.linalg.norm(b)),-1,1))

def ols(x,y):
    u=x-x.mean()
    s=float(np.dot(u,y-y.mean())/max(1.e-180,np.dot(u,u)))
    return float(y.mean()-s*x.mean()),s

def simple(v):
    if v==0:return [0.]
    d=-int(np.floor(np.log10(abs(v))))
    return list(dict.fromkeys([0.]+[round(v,d+j)for j in range(5)]+[v]))

def assess(y,z,kind,seed,offset,n):
    if len(y)<n or len(y)!=len(z) or np.ptp(y)<=0:return
    c=corr(y,z)
    if c<(.82 if n==18 else .99996 if len(y)<=10 else .94):return
    digits=step(y)
    floor=max(np.ptp(y)*2e-10,abs(np.spacing(np.max(abs(y))))*16)
    tol=max(floor,.500001*10.**-digits) if digits is not None else floor
    if tol>.10*np.ptp(y) or len(np.unique(y))<min(6,len(y)):return
    a,b=ols(z,y)
    fits=[(a,b)]
    if n==18:
        ix=np.argsort(abs(y-a-b*z))[:max(10,int(len(y)*.85))]
        fits.append(ols(z[ix],y[ix]))
        if len(y)<=100:
            i,j=np.triu_indices(len(y),1)
            good=abs(z[i]-z[j])>.3
            if good.any():
                slope=float(np.median((y[i]-y[j])[good]/(z[i]-z[j])[good]))
                fits.append((float(np.median(y-slope*z)),slope))
    options=[]
    for a,b in fits:
        options.append((a,b,999))
        # Prefer simple coefficients when they explain every rounded observation.
        for i,m in enumerate(simple(a)[:6]):
            for j,s in enumerate(simple(b)[1:6]):
                if s!=0:options.append((m,s,i+j+1))
    v=np.array(options)
    residual=np.abs(y[None,:]-v[:,:1]-v[:,1:2]*z)
    ok=residual<=tol
    count=ok.sum(axis=1)
    ix=int(np.argmax(count-v[:,2]*1.e-5))
    a,b,penalty=options[ix];agrees=int(count[ix]);valid=ok[ix]
    width=len(y)
    if width<8:
        if agrees!=width or penalty>8 or c<.99998 or tol/np.ptp(y)>.006:return
        level='short' if c>=.9999999 and tol/np.ptp(y)<=1e-4 else 'secondary'
    elif width<12 and agrees<width:
        if c<.99998 or len(np.unique(y))!=width:return
        level='paired resemblance'
        a,b=ols(z,y);valid=abs(y-a-b*z)<=tol;agrees=int(valid.sum())
    elif agrees==width:
        if tol/np.ptp(y)>.002 and width<18:return
        level='values'
    elif width>=18 and agrees>=max(17,.9*width) and min(sum(valid[:width//2]),sum(valid[width//2:]))>=.34*width:
        level='rounded subset'
    else:return
    return dict(model=kind,seed=int(seed),offset=int(offset),intercept=a,scale=b,r=c,grade=level,
                n=width,matched=agrees,tolerance=float(tol),decimal_places=digits,
                exceptions=[int(i) for i in np.flatnonzero(~valid)],residual_max=float(max(abs(y-a-b*z))),
                shifted_r=corr(y,np.roll(z,1)),method='affine replay')
def anchors(seq,n):
    def it(i,y):
        length=len(y)
        if length<n:return
        if n==6:
            if length<=7:yield i,0
            return
        if n==18 and (length>700 or length<n):return
        if n==8 and length>=16:
            yield i,0
            yield i,length-n
            for a in range(n,length-n,n):yield i,a
            for a in range(1,min(length-n,6)):yield i,a
        else:
            for a in range(0,min(length-n+1,96)):yield i,a
    return round_robin([it(i,r.y)for i,r in enumerate(seq)])

def keyhit(y,off,n,pos,bank):
    kind,seed,index,ref=bank.identify(pos)
    start=index-off
    if 0<=start and start+len(y)<=len(ref) and len(y)<=256:
        rec=assess(y,ref[start:start+len(y)],kind,seed,start,n)
        if rec:return 0,rec
    if n==8 and len(y)>=20:
        from field_fragments import fragment
        found=fragment(y,off,kind,seed,index,ref)
        if found:return found
        if len(y)>=24 and y[0] in (0.,1.):
            from field_resolution import normalized
            found=normalized(y,off,kind,seed,index,ref)
            if found:return found
    if len(y)<12 or n!=8:return
    # A long run can begin or end inside a larger range.
    z=ref[index:index+min(2048,len(y)-off)]
    if len(z)<12:return
    yy=y[off:off+len(z)]
    a,b=ols(z[:8],yy[:8])
    dev=abs(yy-a-b*z)
    tol=max(1.e-10*abs(b),np.max(dev[:8])*8,np.max(np.abs(yy[:8]))*1.e-13)
    end=int(next(iter(np.flatnonzero(dev>tol)),len(yy)))
    if end<12:return
    rec=assess(yy[:end],z[:end],kind,seed,index,n)
    if rec:return off,rec

def disjoint(x,y):
    if x['source']!=y['source'] or x['sheet']!=y['sheet']:return True
    from openpyxl.utils import range_boundaries
    a,b,c,d=range_boundaries(x['cells']);e,f,g,h=range_boundaries(y['cells'])
    return c<e or g<a or d<f or h<b

def search(seq):
    bank=get_bank()
    output=[];seen=set();witness=defaultdict(list);links=defaultdict(list)
    report={'bank':bank.sig,'windows':{},'nominations':{},'window_cap':[],'proposal_cap':[]}
    def accept(i,where,rec):
        r=seq[i];c=rec['grade'];ref=r.ref(where,rec['n'])
        key=(ref['source'],ref['sheet'],ref['cells'],rec['model'],rec['seed'],rec['offset'])
        if key in seen:return
        seen.add(key)
        item=dict(**ref,**rec)
        if c in ('short','paired resemblance','secondary'):
            witness[(rec['model'],rec['seed'])].append(item)
        else:output.append(item)
    used=set()
    for width,limit,cut in [(6,6000,.9999999),(8,84000,.99998),(18,20000,.83)]:
        count=proposals=0;buf=[];items=[]
        def process():
            nonlocal proposals
            if not items:return
            windows=np.asarray(buf)
            for j,pos,co in bank.matches(windows,width,cut):
                i,start=items[j]
                model,seed,idx,_=bank.identify(pos)
                key=(i,model,seed,idx-start,width)
                if key in used:continue
                used.add(key)
                proposals+=1
                if proposals>2600:
                    report['proposal_cap'].append(width);break
                pair=keyhit(seq[i].y,start,width,pos,bank)
                if pair:
                    where,rec=pair
                    accept(i,where,rec)
            items.clear();buf.clear()
        for i,off in anchors(seq,width):
            if count>=limit:
                report['window_cap'].append(width);break
            y=seq[i].y[off:off+width];d=np.diff(y)
            if not ((d<0).any()and(d>0).any()):continue
            if len(set(y))<min(width,5):continue
            buf.append(y);items.append((i,off));count+=1
            if len(items)>=4096:
                process()
                if proposals>2600:break
        if proposals<=2600:process()
        report['windows'][str(width)]=count
        report['nominations'][str(width)]=proposals
    # A supporting match must address disjoint observations and disjoint positions.
    # Check adjacent stream segments at the same fixed seed even across hash boundaries.
    bylen=defaultdict(list)
    for i,r in enumerate(seq):
        if 6<=len(r.y)<=10:bylen[len(r.y)].append(i)
    for (model,seed),series in list(witness.items())[:60]:
        for a in list(series)[:8]:
            if a['grade'] not in ('short','paired resemblance'):continue
            for rec in bank.refs:
                if rec['model']!=model or seed not in rec['keys']:continue
                y0=rec['start']+rec['keys'].index(seed)*rec['length']
                if a['grade']=='short':
                    short=bylen[a['n']][:2500]
                    if not short:continue
                    yy=np.array([seq[i].y for i in short]);yy-=yy.mean(axis=1,keepdims=True)
                    yy/=np.maximum(1.e-100,np.linalg.norm(yy,axis=1)[:,None])
                    yy=yy.astype('float64')
                    zz=np.lib.stride_tricks.sliding_window_view(bank.values[y0:y0+min(1024,rec['length'])],a['n'])
                    zz=zz-zz.mean(axis=1,keepdims=True)
                    zz/=np.maximum(1.e-100,np.linalg.norm(zz,axis=1)[:,None])
                    for row,j in zip(*np.where(yy@zz.T>=.99998)):
                        i=short[row];j=int(j)
                        z=bank.values[y0+j:y0+j+a['n']]
                        new=assess(seq[i].y,z,model,seed,j,6)
                        if new:accept(i,0,new)
                    break
                for j in (a['offset']-a['n'],a['offset']+a['n']):
                    if j<0 or j+a['n']>rec['length']:continue
                    z=bank.values[y0+j:y0+j+a['n']]
                    for i in bylen[a['n']][:1800]:
                        if corr(seq[i].y,z)<.99998:continue
                        new=assess(seq[i].y,z,model,seed,j,8)
                        if new:accept(i,0,new)
    report['unsupported_short']=0
    for key,series in witness.items():
        options=series+[r for r in output if (r['model'],r['seed'])==key and 'corroborated_by' not in r]
        for a in series:
            for b in options:
                if a is b or not disjoint(a,b):continue
                dist=max(b['offset']-a['offset']-a['n'],a['offset']-b['offset']-b['n'])
                if dist<0 or dist>(0 if a['grade']=='paired resemblance' else 1024):continue
                if a['grade']=='short' and b['grade']=='paired resemblance':continue
                if a['grade']=='secondary' and b['grade']!='short':continue
                if a['grade']=='paired resemblance' and b['grade']=='secondary':continue
                a['corroborated_by']={k:b[k]for k in ('sheet','cells','offset','grade','matched','n')}
                output.append(a);break
            else:report['unsupported_short']+=1
    report['record_cap']=max(0,len(output)-300)
    return output[:300],report
