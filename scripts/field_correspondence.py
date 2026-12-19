"""Find small repeated regions across mosaics with uneven staining and resizing.

A proposal requires a consistent spatial transform. Confirm it using measured
pixels in several neighbourhoods away from the borders of the component images.
"""
import numpy as np
import cv2 as cv
import itertools
from multipanel import cc,iou

def gutter_fields(pic):
    """Repair holes in stains without bridging continuous white dividers."""
    h,w=pic.shape[:2]
    if min(h,w)<70:return []
    lo=cv.min(cv.min(pic[:,:,0],pic[:,:,1]),pic[:,:,2])
    hi=cv.max(cv.max(pic[:,:,0],pic[:,:,1]),pic[:,:,2])
    length=max(26,min(68,round(min(h,w)*.04)))
    k=max(5,min(19,length//4))|1
    boxes=[]
    for label,present in enumerate([lo<221,(hi-lo>35)&(lo<218),(hi-lo>23)&(lo<239)]):
        if label==2:
            length=max(74,min(162,round(min(w,h)*.14)))
            k=min(47,round(length*.33))|1
        ink=np.uint8(present)
        if not cv.countNonZero(ink):continue
        paper=1-ink
        # Ignore isolated compression noise on gutters. Keep the line
        # narrow: many figure layouts leave only a few pixels of space.
        gutters=np.zeros_like(ink)
        for dims in [(length,1),(1,length)]:
            z=cv.morphologyEx(paper,cv.MORPH_OPEN,np.ones(dims,'uint8'))
            gutters|=z
        joined=cv.morphologyEx(ink,cv.MORPH_CLOSE,np.ones((k,k),'uint8'))
        joined[gutters>0]=0
        joined=cv.morphologyEx(joined,cv.MORPH_OPEN,np.ones((k,k),'uint8'))
        nt,_,st,_=cv.connectedComponentsWithStats(joined,connectivity=4)
        for x,y,u,v,area in st[1:].tolist():
            if min(u,v)<40 or u*v<2350 or max(u/v,v/u)>3.7 or area<.55*u*v:continue
            r=[x,y,x+u,y+v]
            if any(iou(r,t)>.76 for t in boxes):continue
            mark=ink[y:y+v,x:x+u]
            if mark.mean()<.014:continue
            boxes.append(r)
            if len(boxes)>=120:return boxes
    return boxes

def color_grid(pic):
    """Find repeated rows and columns separated by long unstained margins."""
    hi=cv.max(cv.max(pic[:,:,0],pic[:,:,1]),pic[:,:,2])
    lo=cv.min(cv.min(pic[:,:,0],pic[:,:,1]),pic[:,:,2])
    ink=(hi-lo)>25
    if ink.mean()<.035:return []
    def spans(x):
        r=np.flatnonzero(x>.02)
        return [(int(g[0]),int(g[-1])+1) for g in np.split(r,np.flatnonzero(np.diff(r)>1)+1) if len(g)>=50]
    x=spans(ink.mean(0));y=spans(ink.mean(1));out=[]
    if len(x)*len(y)>200 or min(len(x),len(y))<2:return out
    for (u,v),(l,t) in itertools.product(x,y):
        if not .36<(v-u)/(t-l)<2.78:continue
        if sum(abs(b-a-v+u)<.10*(v-u)for a,b in x)<2:continue
        if sum(abs(b-a-t+l)<.10*(t-l)for a,b in y)<2:continue
        if ink[l:t,u:v].mean()>.008:out.append([u,l,v,t])
    return out

def wells(pic,boxes):
    """Use aligned circles to partition a contact sheet with no gutters.
    Do not score a circular outline as a texture match."""
    found=[];tested=0
    for box in boxes:
        l,t,r,b=box;w,h=r-l,b-t
        if min(w,h)<138 or max(w,h)>880 or w*h>510000 or w<h*.65:continue
        image=pic[t:b,l:r]
        if abs(np.float32(image).mean((0,1))-image.mean()).max()>12:continue
        t2=cv.cvtColor(image,cv.COLOR_RGB2GRAY)
        if t2.mean()<100 or t2.mean()>236:continue
        blur=cv.GaussianBlur(t2,(5,5),1.)
        if (np.abs(np.float32(blur)-t2)>6).mean()>.25:continue
        tested+=1
        if tested>10:break
        m=min(w,h);radius=max(24,m//8)
        res=cv.HoughCircles(blur,cv.HOUGH_GRADIENT,dp=1.2,minDist=1.65*radius,
            param1=42,param2=26,minRadius=radius,maxRadius=int(m*.43))
        if res is None or len(res[0])<3:continue
        coords=[tuple(map(float,c))for c in res[0]if min(c[0],c[1],w-c[0],h-c[1])>.75*c[2]]
        for x,y,z in coords:
            near=[(p,q,d)for p,q,d in coords if abs(d-z)<z*.18 and min(abs(p-x),abs(q-y))<.24*z and
                  1.68*z<max(abs(p-x),abs(q-y))<2.62*z]
            if not near:continue
            found.append([max(l,l+round(x-z)),max(t,t+round(y-z)),min(r,l+round(x+z)),min(b,t+round(y+z))])
    return found

def expand(pic,boxes):
    out=[]
    def valid(q):
        x,y,r,b=q
        return min(r-x,b-y)>=38 and max(r-x,b-y)<3.8*min(r-x,b-y)
    for q in list(boxes)+color_grid(pic)+wells(pic,boxes)+gutter_fields(pic):
        if not valid(q):continue
        if any(iou(q,p)>.75 for p in out):continue
        out.append([int(s)for s in q])
        if len(out)>=100:break
    return out

def normalize(z,d=.6):
    lo=cv.GaussianBlur(z,(0,0),d)
    hp=lo-cv.GaussianBlur(z,(0,0),3.2)
    return np.clip(hp/np.sqrt(cv.GaussianBlur(hp*hp,(0,0),4.0)+1.2),-2.3,2.3)

def describe(im,width=174,raw=False,native=False):
    g=resize(im,width,native)
    if raw:
        lo,hi=np.percentile(g,(2,98))
        inp=np.uint8(np.clip((g-lo)*255/max(3.,hi-lo),0,255))
    else:
        inp=np.clip(128+normalize(g)*48,0,255).astype('uint8')
    sift=cv.SIFT_create(nfeatures=410,contrastThreshold=.011)
    kp,desc=sift.detectAndCompute(inp,None)
    if len(kp)<5:return
    x=np.float32([k.pt for k in kp])
    val=np.sqrt(desc/np.maximum(1,desc.sum(1)[:,None]))
    return x,val

def compare(first,second,width):
    """Fit overdetermined maps, discounting duplicated orientations at one site."""
    if not first or not second:return
    x,d=first;y,e=second
    dist,ind=cv.batchDistance(d,e,cv.CV_32F,normType=cv.NORM_L2SQR,K=2)
    ids=np.flatnonzero((dist[:,0]<.89**2*dist[:,1])&(dist[:,0]<.37))
    if len(ids)<5:return
    src=x[ids];dst=y[ind[ids,0]]
    m,v=cv.estimateAffinePartial2D(src,dst,ransacReprojThreshold=3.,confidence=.998,maxIters=600)
    if m is None or v.sum()<5:return
    use=v.ravel()>0
    sy=dst[use];sx=src[use]
    # Local re-estimation permits mild unequal resizing of the two panels.
    # Require approximate agreement between the more flexible fit and the
    # rotation/scale fit which nominated this region.
    a,k=cv.estimateAffine2D(sx,sy,ransacReprojThreshold=max(1.3,width*.012))
    if a is not None and k.sum()>=5 and k.sum()>=len(sx)*.66 and np.linalg.cond(a[:,:2])<1.35 and np.linalg.det(a[:,:2])>0:
        m=a;sx=sx[k.ravel()>0];sy=sy[k.ravel()>0]
    sv=np.linalg.svd(m[:,:2],compute_uv=False)
    if sv[0]>3.2 or sv[1]<.31:return
    n=min(len(np.unique(np.rint(p/3),axis=0))for p in (sx,sy))
    if n<5:return
    if min(cv.contourArea(cv.convexHull(p))for p in (sx,sy))<width*width*.004:return
    return m,sx,sy,n

def size_map(rect,width,height):
    x,y,r,b=rect;s=(r-x)/width;t=(b-y)/height
    return np.float64([[s,0,x+(s-1)*.5],[0,t,y+(t-1)*.5],[0,0,1]])

def register(M,fr,to,dims1,dims2):
    return size_map(to,*dims2)@np.vstack((M,[0.,0.,1.]))@np.linalg.inv(size_map(fr,*dims1))

def resize(a,side,native=False):
    h=round(side*a.shape[0]/a.shape[1]) if native else side
    return cv.resize(a,(side,h),interpolation=cv.INTER_LINEAR if native else (cv.INTER_CUBIC if max(a.shape)<side else cv.INTER_AREA))

def support_images(g,h,m,xy):
    aligned=cv.warpAffine(g,m,h.shape[::-1],borderMode=cv.BORDER_REPLICATE)
    mask=np.zeros_like(g,'uint8')
    mask[4:-4,4:-4]=1
    good=cv.warpAffine(mask,m,h.shape[::-1],flags=cv.INTER_NEAREST)>0
    good[:4]=good[-4:]=False;good[:,:4]=good[:,-4:]=False
    polygon=np.zeros_like(h,'uint8')
    cv.fillConvexPoly(polygon,cv.convexHull(np.int32(xy)),1)
    use=(cv.dilate(polygon,np.ones((23,23),'uint8'))>0)&good
    if use.sum()<585:return
    return aligned,good,use

def neighborhood(a,b,use):
    # Photometric validation does not use the feature distances.
    # For partially copied images record the actually supported subregion.
    mid,match=[normalize(x)for x in (a,b)]
    def high(g):
        h=g-cv.GaussianBlur(g,(0,0),1.25)
        return np.clip(h/np.sqrt(cv.GaussianBlur(h*h,(0,0),3.)+.40),-2.4,2.4)
    u,v=high(a),high(b)
    def corr(y,z):return cc(y[use],z[use])
    detail=corr(mid,match);fine=corr(u,v)
    if detail<.20 or fine<.10:return
    def local(sd):
        x=np.float32(use)
        def sumtile(m):return cv.boxFilter(m,-1,(sd,sd),normalize=False,borderType=cv.BORDER_CONSTANT)
        def vec(y,z):
            mx=sumtile(y*x);my=sumtile(z*x)
            a=sumtile(y*y*x)-mx*mx/count
            b=sumtile(z*z*x)-my*my/count
            return (sumtile(y*z*x)-mx*my/count)/np.sqrt(np.maximum(1.,a)*np.maximum(1.,b))
        count=np.maximum(1.,sumtile(x))
        ok=(count>.62*sd*sd)&(vec(mid,match)>.59)&(vec(u,v)>.36)&use
        return ok
    good=local(15)
    points=np.transpose(np.nonzero(good))
    if len(points)<100:return
    xy=np.fliplr(points)
    bins=np.unique(xy//20,axis=0)
    area=cv.contourArea(cv.convexHull(np.float32(xy)))
    matched=(cv.dilate(np.uint8(good),np.ones((9,9),'uint8'))>0)&use
    def val(x,y):return cc(x[matched],y[matched])
    shift=[val(mid,np.roll(match,t,axis=j))for j in (0,1)for t in (-7,7)]
    return dict(detail=detail,fine=fine,area=int(use.sum()),pixels=len(points),supported_tiles=bins.tolist(),
                spread=area,signal=corr(a,b),shift=shift,local_detail=val(mid,match),local_fine=val(u,v),
                active=float(min(np.std(x[matched])for x in (a,b))),
                contrast=float(min(np.std(x[matched])for x in (mid,match))),
                independent=int(min(len(set(col))for col in bins.T)),
                bounds=list(cv.boundingRect(np.int32(xy))))

def assess(left,right,fit,width,native=False):
    m,x,y,n=fit
    a,b=[resize(p['gray'],width,native)for p in (left,right)]
    support=support_images(a,b,m,y)
    if support is None:return
    aligned,common,mask=support
    stat=neighborhood(aligned,b,mask)
    if not stat:return
    stat.update(anchors=n,signal_common=cc(aligned[common],b[common]),
                shared=float(common.mean()),angle=round(float(np.degrees(np.arctan2(m[1,0],m[0,0]))),3))
    if abs(stat['angle'])>12 and stat['shared']>.5:
        stat['interior']=interior(aligned,b,common)
    M=register(m,left['box'],right['box'],a.shape[::-1],b.shape[::-1])
    def local_region(q,box,height):
        a,b,u,v=box
        l,t,w,h=cv.boundingRect(q)
        sx=(u-a)/width;sy=(v-b)/height
        return [max(a,round(a+(l-8)*sx)),max(b,round(b+(t-8)*sy)),min(u,round(a+(l+w+8)*sx)),min(v,round(b+(t+h+8)*sy))]
    stat.update(labels=[left['name'],right['name']],matched_fields=[left['box'],right['box']],
                regions=[local_region(x,left['box'],len(a)),local_region(y,right['box'],len(b))],method='corresponding field detail',
                source_to_target=M[:2,:].tolist(),preview_scales=[1.,1.],diagonal=width)
    return stat

def interior(a,b,common):
    # Test the centre separately, excluding the rim. Repeated dish outlines
    # are expected even for completely different samples.
    y,x=np.indices(b.shape,dtype='float32')
    use=common&(((x-b.shape[1]*.5)/b.shape[1])**2+((y-b.shape[0]*.5)/b.shape[0])**2<.35**2)
    if use.sum()<680:return {}
    l,r=normalize(a),normalize(b)
    shifts=[cc(l[use],np.roll(r,n,axis=k)[use])for k in (0,1) for n in (-9,9)]
    blocks=[]
    for p in (-1,1):
        for q in (-1,1):
            v=use&((x-b.shape[1]*.5)*p>0)&((y-b.shape[0]*.5)*q>0)
            if v.sum()>140:blocks.append(cc(l[v],r[v]))
    return dict(detail=cc(l[use],r[use]),shift=max(shifts),regions=blocks,pixels=int(use.sum()))

def strong(h):
    if any(min(u-x,v-y)<15 for x,y,u,v in h['regions']):return False
    if h['active']<2 or h['contrast']<.23 or h['independent']<2:return False
    if h['local_detail']-max(h['shift'])<.28 or len(h['supported_tiles'])<4:return False
    if h['detail']>.75 and h['fine']>.52 and h['pixels']>=570 and h['spread']>450:return True
    if (h['anchors']>=7 and h['local_detail']>.74 and h['local_fine']>.39 and h['detail']>.30
        and h['pixels']>=830 and h['spread']>=1300 and h['shared']<.62):return True
    if h['anchors']<10 or h['pixels']<1100 or h['spread']<1400:return False
    return h['local_detail']>.65 and h['local_fine']>.44 and (h['detail']>.57 and h['fine']>.32 or h['anchors']>=20 and h['pixels']>1900)

def fingerprint(pic,name,b):
    x,y,r,v=b
    crop=pic[y:v,x:r]
    if max(crop.shape[:2])>328:
        scale=328/max(crop.shape[:2])
        crop=cv.resize(crop,None,fx=scale,fy=scale,interpolation=cv.INTER_AREA)
    a=cv.resize(crop,(90,90),interpolation=cv.INTER_AREA)
    lo=a.min(2);hi=a.max(2)
    light=float(a.mean())
    g=np.float32(crop.min(2)if light>132 else crop.max(2))
    gray=cv.resize(g,(90,90),interpolation=cv.INTER_AREA)
    loc=np.abs(gray-cv.GaussianBlur(gray,(0,0),1.4))
    satur=float(np.mean((hi-lo)>18))
    white=float(np.mean(lo>=245));dark=float(np.mean(hi<=10))
    smooth=float(np.mean(loc<.75))
    # Filter bars and printed text before spending a landmark budget.
    if gray.std()<2.5 or smooth>.958 or (white>.86 and satur<.02)or white+dark>.955:return
    hist=np.bincount(gray.astype('uint8').ravel(),minlength=256)
    if (hist>=2).sum()<20:return
    delta=(np.float32(a)-np.float32(a).mean(2,keepdims=True)).mean((0,1))
    return dict(name=name,box=b,light=light,satur=satur,dark=dark,white=white,smooth=smooth,
                gray=g,tone=delta.tolist())

def related(a,b):
    if a['name']==b['name']and iou(a['box'],b['box'])>.015:return False
    if abs(a['light']-b['light'])>89 or abs(a['satur']-b['satur'])>.63:return False
    if abs(a['smooth']-b['smooth'])>.44 or abs(a['white']-b['white'])>.41:return False
    if max(abs(x-y)for x,y in zip(a['tone'],b['tone']))>66:return False
    return True

def empty():
    return dict(boxes={},selected={},omitted=0,considered=0,tried=0,localized=0,cut=0)

def extract(pic,name,boxes,scope):
    c=expand(pic,boxes)
    scope['boxes'][name]=c
    parts=[fingerprint(pic,name,b)for b in c]
    parts=[x for x in parts if x is not None]
    scope['selected'][name]=[s['box']for s in parts]
    return parts

def rank(a,b):
    return (abs(a['light']-b['light'])/160+abs(a['white']-b['white'])+abs(a['satur']-b['satur'])+
            abs(a['smooth']-b['smooth'])+max(abs(x-y)for x,y in zip(a['tone'],b['tone']))/50)


def shortlist(features,pairs,goal):
    """Rank similar fields using spatially dispersed, approximate feature votes.
    Confirm nominations with exhaustive descriptor comparison in each field."""
    if len(pairs)<=goal:return pairs
    ix=[j for j,x in enumerate(features)if x is not None]
    if not ix:return []
    data=np.concatenate([features[j][1] for j in ix])
    labels=np.repeat(np.int32(ix),[len(features[j][1])for j in ix])
    if len(data)<10:return []
    n=len(features)
    cv.setRNGSeed(553)
    idx=cv.flann_Index(data,dict(algorithm=1,trees=3))
    vote=np.zeros(n*n,'float64')
    for start in range(0,len(data),4096):
        end=min(start+4096,len(data))
        r,d=idx.knnSearch(data[start:end],6,params={'checks':30})
        same=labels[start:end,None]
        other=labels[r]
        useful=(other!=same)&(d<.30)
        weight=np.maximum(0.,.34-d)**3
        bins=np.minimum(same,other)*n+np.maximum(same,other)
        vote+=np.bincount(bins[useful],weights=weight[useful],minlength=n*n)
    # Keep both texture-supported and photometrically similar pairs.
    cand=sorted(pairs,key=lambda k:(-vote[k[1]*n+k[2]]/(.6+k[0]),k[0]))
    a=cand[:int(.77*goal)]
    seen={(p,q) for _,p,q in a}
    a.extend(r for r in sorted(pairs) if r[1:] not in seen)
    return a[:goal]

def search(parts,scope,log=None,limit=1250):
    cv.setNumThreads(1)
    hits=[];found=set()
    if len(parts)>460:
        scope['omitted']+=len(parts)-460
        parts=sorted(parts,key=lambda a:(a['smooth'],a['name'],a['box']))[:460]
    pairs=[(rank(a,b),i,j)for (i,a),(j,b)in itertools.combinations(enumerate(parts),2)if related(a,b)]
    scope['considered']=len(pairs);scope['nomination']=[]
    if not pairs:return []
    for width,raw,native in [(140,False,False),(202,True,False),(208,False,True)]:
        features=[describe(p['gray'],width,raw,native)if not native or .42<p['gray'].shape[0]/p['gray'].shape[1]<1.73 else None for p in parts]
        subset=shortlist(features,[p for p in pairs if p[1:] not in found],limit)
        scope['nomination'].append(dict(side=width,native=native,nominated=len(subset),not_compared=len(pairs)-len(found)-len(subset)))
        for _,i,j in subset:
            if (i,j)in found:continue
            a,b=parts[i],parts[j]
            scope['tried']+=1
            fit=compare(features[i],features[j],width)
            if not fit:continue
            scope['localized']+=1
            h=assess(a,b,fit,width,native)
            if h:
                h['accepted']=bool(strong(h));h['native_aspect']=native
                if log is not None:log.append(h)
                if h['accepted']:
                    hits.append(h);found.add((i,j))
    return hits
