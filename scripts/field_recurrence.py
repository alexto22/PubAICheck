"""Screen repeated fluctuations across multiple rows using independent value checks."""
from collections import defaultdict
import numpy as np
from field_index import get_bank
from field_series import corr,ols

def search(series):
    groups=defaultdict(list)
    for x in series:
        if 10<=len(x.y)<=60 and len(np.unique(x.y))>=10:
            groups[x.path,x.sheet,x.axis,x.start,len(x.y)].append(x)
    index=get_bank();out=[];windows=0
    refs=[]
    for row in index.refs:
        if row['tier']!='core':continue
        for k,seed in enumerate(row['keys']):
            pos=row['start']+k*row['length']
            v=index.values[pos:pos+10]
            refs.append((row['model'],int(seed),v))
    z=np.array([r[2]for r in refs]);z-=z.mean(1,keepdims=True);z/=np.linalg.norm(z,axis=1,keepdims=True)
    for arr in groups.values():
        if len(arr)<4:continue
        for off in range(len(arr[0].y)-9):
            if windows>=20000:break
            sub=arr[:20000-windows];windows+=len(sub)
            vals=np.stack([x.y[off:off+10]for x in sub])
            centred=vals-vals.mean(1,keepdims=True)
            unit=centred/np.maximum(1.e-100,np.linalg.norm(centred,axis=1,keepdims=True))
            sim=unit@z.T
            for j in np.flatnonzero(np.sum(sim>.9995,axis=0)>=4):
                model,seed,r=refs[j];rows=np.flatnonzero(sim[:,j]>.9995)
                if len(np.unique(np.round(unit[rows],6),axis=0))<4:continue
                if max(sim[rows,j])<.99999:continue
                if max(abs(corr(vals[i],np.roll(r,1)))for i in rows)>.76:continue
                for i in rows:
                    a,b=ols(r,vals[i]);err=abs(vals[i]-a-b*r)
                    out.append(dict(**sub[i].ref(off,10),n=10,model=model,seed=seed,offset=0,
                        intercept=a,scale=b,grade='repeated shape only',r=float(sim[i,j]),matched=int(sum(err<np.ptp(vals[i])*1.e-9)),
                        residual_max=float(max(err)),support=len(rows),method='common reference shape across distinct series',
                        caution='Approximate repeated shape only. Check shared denominators, processing and common measurements.'))
    return out[:200],dict(windows=windows,budget_reached=windows>=20000,omitted=max(len(out)-200,0))
