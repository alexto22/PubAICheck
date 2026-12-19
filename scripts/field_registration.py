"""Search a group of full figures for reused texture even when panel boundaries fail.

The feature search uses locally balanced luminance. The check returns to measured
intensity values. A field shared between two images may represent expected reuse.
"""
import cv2 as cv
import numpy as np
from collections import defaultdict, Counter
from multipanel import cc, iou
import field_components as fc

LIMIT=12500
MAX_PIXELS=39_000_000
MAX_VIEWS=24

def local_intensity(x):
    a=x.astype(np.float32)
    band=cv.GaussianBlur(a,(0,0),.8)-cv.GaussianBlur(a,(0,0),4.5)
    local=band/np.sqrt(cv.GaussianBlur(band*band,(0,0),5)+3.)
    return np.clip(128.+local*56.,0.,255.).astype('uint8')

def describe(image,key):
    h,w=image.shape[:2]
    scale=min(2.75,max(1.,1512/max(w,h)),2280/max(w,h))
    gray=cv.cvtColor(image,cv.COLOR_RGB2GRAY)
    lum=cv.resize(gray,(round(w*scale),round(h*scale)),interpolation=cv.INTER_CUBIC if scale>1 else cv.INTER_AREA)
    plane=cv.GaussianBlur(local_intensity(lum),(3,3),0)
    # Balance landmarks by position to keep one dense panel from excluding all
    # the others. Border padding here is only for descriptor measurement.
    step=480
    budget=max(120,int(LIMIT/(int(np.ceil(lum.shape[0]/step))*int(np.ceil(lum.shape[1]/step)))))
    sift=cv.SIFT_create(nfeatures=budget*2,contrastThreshold=.022,edgeThreshold=10)
    features=[];values=[]
    for y in range(0,lum.shape[0],step):
        for x in range(0,lum.shape[1],step):
            top,left=max(0,y-32),max(0,x-32)
            part=plane[top:y+step+32,left:x+step+32]
            if np.std(part)<4 or min(part.shape)<22:continue
            kp,desc=sift.detectAndCompute(part,None)
            if not kp:continue
            coords=np.array([[k.pt[0]+left,k.pt[1]+top,k.size,k.angle,k.response]for k in kp],dtype=np.float32)
            idx=np.flatnonzero((coords[:,0]>=x)&(coords[:,0]<x+step)&(coords[:,1]>=y)&(coords[:,1]<y+step))
            if len(idx)>budget:
                # Select strong points from each small neighbourhood first.
                order=idx[np.argsort(-coords[idx,4],kind='stable')]
                z=(coords[order,:2]//42).astype(int)
                bins=z[:,1]*256+z[:,0]
                seen=Counter()
                rank=[]
                for i in bins:rank.append(seen[i]);seen[i]+=1
                idx=order[np.argsort(rank,kind='stable')[:budget]]
            if not len(idx):continue
            features.append(coords[idx])
            values.append(desc[idx])
    scattered=[]
    fc.add_landmarks(image,plane,scale,features,values,scattered)
    if values:
        d=np.concatenate(values)
        points=np.concatenate(features)
        if scattered:points,d=fc.distinct(points,d)
        d=np.sqrt(d/np.maximum(d.sum(axis=1,keepdims=True),1.e-8))
    else:
        d=np.empty((0,128),np.float32);points=np.empty((0,5),np.float32)
    return dict(key=key,xy=points,desc=d,lum=lum,scale=scale,shape=[w,h],scattered=scattered)

def find_neighbours(views,scope):
    if not views:return {}
    mat=np.concatenate([a['desc']for a in views]);xy=np.concatenate([a['xy']for a in views])
    if len(mat)<10:return {}
    indices=np.repeat(np.arange(len(views)),[len(a['xy'])for a in views])
    # One collection per article. Never match features in different cases.
    cv.setRNGSeed(319)
    index=cv.flann_Index(mat,dict(algorithm=1,trees=4))
    groups=defaultdict(list)
    for first in range(0,len(mat),4096):
        d,e=index.knnSearch(mat[first:first+4096],7,params={'checks':60})
        src=np.arange(first,first+len(d))
        dr=xy[d,:2]-xy[src,None,:2]
        valid=(indices[d]!=indices[src,None])|(np.max(abs(dr),axis=2)>30)
        d1=np.where(valid,e,np.inf)
        rank=np.argsort(d1,axis=1,kind='stable')
        def val(m):return np.take_along_axis(m,rank,axis=1)
        dist=val(d1);ids=val(d)
        mask=(dist[:,0]<.87**2*dist[:,1])&(dist[:,0]<.32)
        # Keep a second near-identical neighbour for repeated fields or channels.
        for h,keep in enumerate((mask, (dist[:,1]<.81**2*dist[:,2])&(dist[:,1]<.21))):
            for ix in np.flatnonzero(keep):
                i,j=int(src[ix]),int(ids[ix,h])
                a,b=int(indices[i]),int(indices[j])
                if a>b or (a==b and i>j):a,b,i,j=b,a,j,i
                groups[a,b].append((i,j))
                if h==1 and not mask[ix]:
                    z=int(ids[ix,0]);l=int(src[ix]);c,f=int(indices[l]),int(indices[z])
                    if c>f or (c==f and l>z):c,f,l,z=f,c,z,l
                    groups[c,f].append((l,z))
    selects={}
    for key,pairs in groups.items():
        if len(pairs)<4:continue
        p,q=np.asarray(sorted(set(pairs))).T
        a=xy[p,:2].copy();b=xy[q,:2].copy()
        if key[0]==key[1]:
            delta=b-a
            orient=np.where(abs(delta[:,0])>=abs(delta[:,1]),delta[:,0],delta[:,1])<0
            a[orient],b[orient]=b[orient].copy(),a[orient].copy()
        selects[key]=a,b
    scope['neighbours']=sum(len(a)for a,b in selects.values())
    return selects

def groups(a,b):
    # Nearby observations must agree on local scale and shift. Independent
    # matches may coexist in a large panel. Use both endpoints for linkage.
    from scipy.spatial import cKDTree
    if len(a)<5:return
    cells=np.column_stack([a,b])
    tree=cKDTree(cells)
    dist,ids=tree.query(cells,k=min(len(a),24),distance_upper_bound=186)
    u,v=np.where((dist<186)&(dist>3))
    j=ids[u,v]
    shift=(b[j]-b[u])-(a[j]-a[u])
    ok=np.linalg.norm(shift,axis=1)<=3.5+dist[u,v]*.32
    parent=list(range(len(a)))
    def top(i):
        while i!=parent[i]:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    for p,q in zip(u[ok],j[ok]):
        x=top(p);y=top(q)
        if x!=y:parent[y]=x
    clusters=defaultdict(list)
    for i in range(len(a)):clusters[top(i)].append(i)
    for k in sorted(clusters.values(),key=len,reverse=True):
        if len(k)<5:break
        x,y=a[k],b[k]
        for n in range(4):
            if len(x)<5:break
            M,s=cv.estimateAffine2D(x,y,ransacReprojThreshold=2.3,maxIters=480,confidence=.999)
            if M is None or s.sum()<5:break
            mask=s.ravel().astype(bool)
            xx,yy=x[mask],y[mask];x,y=x[~mask],y[~mask]
            h=np.linalg.svd(M[:,:2],compute_uv=False)
            if h[0]>h[1]*1.22 or h[0]>2.1 or h[1]<.48:continue
            if min(len(np.unique(np.round(z/3),axis=0))for z in (xx,yy))<5:continue
            if min(cv.contourArea(cv.convexHull(t))for t in (xx,yy))<170:continue
            yield xx,yy,M

def region(xy,item,pad=6):
    x,y,w,h=cv.boundingRect(np.float32(xy))
    wi,he=item['shape'];s=item['scale']
    return [max(0,round((x-pad)/s)),max(0,round((y-pad)/s)),min(wi,round((x+w+pad)/s)),min(he,round((y+h+pad)/s))]

def detail(arr,sd=.85,sd2=3.):
    return cv.GaussianBlur(arr,(0,0),sd)-cv.GaussianBlur(arr,(0,0),sd2)

def assess(a,b,xx,yy,M):
    x,y,w,h=cv.boundingRect(yy)
    if min(w,h)<10 or w*h>850000:return
    x0=max(0,x-12);y0=max(0,y-12)
    true=b['lum'][y0:y+h+12,x0:x+w+12].astype(np.float32)
    sz=true.shape[::-1]
    m=M.copy();m[:,2]-=[x0,y0]
    draw=cv.warpAffine(a['lum'],m,sz,borderMode=cv.BORDER_CONSTANT,borderValue=255).astype(np.float32)
    support=cv.fillConvexPoly(np.zeros(true.shape,np.uint8),cv.convexHull(np.int32(yy-[x0,y0])),1)
    keep=cv.dilate(support,np.ones((11,11),np.uint8))>0
    if keep.sum()<410:return
    def measure(p):
        z=detail(p)
        zh=p-cv.GaussianBlur(p,(0,0),1.2)
        def scale(t):
            mag=max(.35,float(np.percentile(abs(t[keep]),85)))
            return np.clip(t,-mag,mag)
        return scale(z),scale(zh)
    p,u=measure(draw);q,v=measure(true)
    def corr(a,b):return cc(a[keep],b[keep])
    fine=corr(u,v);mid=corr(p,q)
    if mid<.30 or fine<.12:return
    contrast=min(float(t[keep].std())for t in (p,q))
    controls=[corr(p,np.roll(q,d,axis=ax))for d in (-6,6)for ax in (0,1)]
    def texture(y):
        t=np.clip(y[keep],0,255).astype('uint8')
        h=np.bincount(t,minlength=256)/len(t)
        flat=float(np.convolve(h,np.ones(5),mode='valid').max())
        spread=int(sum(h>.001))
        entropy=-float(np.sum(h[h>0]*np.log2(h[h>0])))
        return dict(flat=flat,levels=spread,entropy=entropy)
    stats=[texture(s)for s in (draw,true)]
    tiles=[];num=0
    for i in range(0,sz[1]-8,24):
        for j in range(0,sz[0]-8,24):
            r=np.s_[i:i+24,j:j+24];sel=keep[r]
            if np.sum(sel)<92 or min(float(t[r][sel].std())for t in (p,q))<.5:continue
            num+=1
            if cc(p[r][sel],q[r][sel])>=.62 and cc(u[r][sel],v[r][sel])>=.41:tiles.append([j,i])
    return dict(anchors=len(yy),detail=mid,fine=fine,texture=contrast,shift=controls,
                stats=stats,area=int(keep.sum()),supported_tiles=tiles,tested_tiles=num,
                signal=corr(draw,true),target_origin=[x0,y0])

def passes(h):
    tiles=h['supported_tiles']
    if len(tiles)<3 or min(len(set(x))for x in zip(*tiles))<2:return False
    if h['texture']<.45 or h['detail']-max(h['shift'])<.21:return False
    if h['fine']<.45 or h['detail']<.68:return False
    if h['anchors']<9 and (h['fine']<.61 or h['detail']<.77):return False
    return True

def combine(views,scope,log=None):
    candidates=find_neighbours(views,scope)
    output=[]
    for (i,j),(a,b)in candidates.items():
        u,v=views[i],views[j]
        for x,y,M in groups(a,b):
            scope['proposals']+=1
            if scope['proposals']>1600:
                scope['limit']=True;return output
            roi=[region(t,r)for t,r in ((x,u),(y,v))]
            if i==j and iou(*roi)>.10:continue
            h=assess(u,v,x,y,M)
            if not h:continue
            h.update(labels=[u['key'],v['key']],method='distributed texture',regions=roi,
                     source_to_target=M.tolist(),preview_scales=[u['scale'],v['scale']])
            h['accepted']=bool(passes(h))
            if log is not None:log.append(h)
            if h['accepted']:
                output.append(h)
                for sub in fc.islands(u,v,x,y,M,h,assess,passes,region):
                    output.append(sub)
                    if log is not None:log.append(dict(sub,accepted=True))
    return output

def empty():return dict(limit=False,proposals=0,omitted=[],views={})

def screen(items,scope,log=None):
    cv.setNumThreads(1);cv.setRNGSeed(319)
    views=[]
    pixels=0
    for label,img in items:
        if len(views)>=MAX_VIEWS or pixels>=MAX_PIXELS:
            scope['omitted'].append(label);continue
        t=describe(img,label)
        views.append(t);pixels+=t['lum'].size
        scope['views'][label]=dict(scale=t['scale'],landmarks=len(t['xy']),scattered=t['scattered'])
    return combine(views,scope,log)
