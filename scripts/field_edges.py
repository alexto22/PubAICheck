"""Look for thin shared borders or corners in neighboring microscopy fields.

A near-neighbor search can miss an overlap occupying only a small part of each
panel. Compare local contrast after clipping, verify the repeating texture on
independent strips, and save the actual intersecting pixel rectangles.
"""
import itertools
import cv2 as cv
import numpy as np
from multipanel import cc,iou

def empty():
    return dict(adjoining=0,compared=0,omitted=0)

def whiten(image):
    p=cv.cvtColor(image,cv.COLOR_RGB2GRAY).astype(np.float32)
    x=cv.GaussianBlur(p,(3,3),.56)-cv.GaussianBlur(p,(0,0),2.4)
    e=cv.blur(x*x,(11,11))
    return np.clip(x/np.sqrt(e+4.),-2,2)

def peak(a,b):
    # A single FFT gives the overlap product. Integral images give the
    # corresponding sums and energies at all shifts, excluding zero padding.
    from scipy.signal import fftconvolve
    h,w=a.shape
    t,u=b.shape
    yy=np.arange(-h+1,t,dtype='int32')
    xx=np.arange(-w+1,u,dtype='int32')
    lo=np.maximum(-xx,0);ri=np.minimum(w,u-xx)
    top=np.maximum(-yy,0);bot=np.minimum(h,t-yy)
    sz=(bot-top)[:,None]*(ri-lo)[None,:]
    small=min(h*w,t*u)
    ok=((bot-top)[:,None]>=11)&((ri-lo)[None,:]>=11)&(sz>=max(210,.021*small))&(sz<.38*small)
    if not ok.any():return
    # Sum of products for centered bandpass signals. Do the more costly
    # normalized comparison on plausible displacements only.
    cross=fftconvolve(a[::-1,::-1],b,mode='full')
    ly,lx=np.where(ok&(cross>.21*sz))
    if not len(ly):return
    nx=xx[lx];ny=yy[ly];n=sz[ly,lx]
    def sums(mat,dx,dy):
        a=lo[lx]+dx;b=top[ly]+dy;c=ri[lx]+dx;d=bot[ly]+dy
        def get(m):
            return m[d,c]+m[b,a]-m[b,c]-m[d,a]
        s,ss=cv.integral2(mat,sdepth=cv.CV_64F,sqdepth=cv.CV_64F)
        return get(s),get(ss)
    sx,sxx=sums(a,0,0);sy,syy=sums(b,nx,ny)
    den=np.maximum(1.,np.maximum(sxx-sx*sx/n,0.)*np.maximum(syy-sy*sy/n,0.))
    metric=(cross[ly,lx]-sx*sy/n)/np.sqrt(den)
    idx=np.argmax(metric)
    if metric[idx]<.64:return
    return float(metric[idx]),int(nx[idx]),int(ny[idx])

def verify(a,b,score,dx,dy):
    h,w=a.shape;t,u=b.shape
    x,y=max(-dx,0),max(-dy,0);r,s=min(w,u-dx),min(h,t-dy)
    p=a[y:s,x:r];q=b[y+dy:s+dy,x+dx:r+dx]
    if min(p.std(),q.std())<.57:return
    # Tiny intersections require markedly greater independent agreement.
    m=p.size
    if score<(.79 if m<500 else .72 if m<1000 else .65):return
    assert abs(score-cc(p,q))<.002
    ax=int(p.shape[1]>p.shape[0])
    n=3 if m<800 else 6
    parts=[cc(left,right) if min(left.std(),right.std())>.43 else 0.
           for left,right in zip(np.array_split(p,n,axis=ax),np.array_split(q,n,axis=ax))]
    if sum(v>.54 for v in parts)<(3 if n==3 else 4):return
    displaced=[cc(p,np.roll(q,r,axis=j))for j in (0,1)for r in (-4,4)]
    if score-max(displaced)<.40:return
    return dict(area=int(m),detail=cc(p,q),fine=float(np.median(parts)),shift=displaced,
                supported_sections=parts,intersection=[x,y,r,s],offset=[dx,dy])

def adjacent(a,b):
    x,y,r,t=a;l,u,s,v=b
    w=r-x;h=t-y
    if iou(a,b)>.01 or not (.86*w<=s-l<=1.16*w and .86*h<=v-u<=1.16*h):return False
    return ((abs(y-u)<.10*h and abs(l-x)<1.36*w)
             or(abs(l-x)<.10*w and abs(u-y)<1.36*h))

def accept(p):
    a=whiten(p)
    if a.std()<.62:return False
    b=cv.cvtColor(p,cv.COLOR_RGB2GRAY)
    if np.mean((b>249)|(b<8))>.19:return False
    # Exclude posterized graphics, sparse charts and annotation text.
    return (np.mean(abs(b.astype(float)-cv.GaussianBlur(b,(0,0),1.1))>2.)>.24
            and np.mean(abs(b[2:,2:].astype(float)-b[:-2,:-2])>3.)>.32)

def compare(p,q,label,a,b,native=False):
    left=whiten(p)
    h,w=left.shape
    hits=[]
    scales=(1.,.99,1.01,.98,1.02,.97,1.03,.96,1.04)
    for scale in ((1.,) if native else scales):
        target=(round(w*scale),round(h*scale))
        if native:target=q.shape[1],q.shape[0]
        scaled=q if native else cv.resize(q,target,interpolation=cv.INTER_CUBIC)
        right=whiten(scaled)
        s=peak(left,right)
        if not s:continue
        c=verify(left,right,*s)
        if not c:continue
        x,y,r,v=c['intersection'];dx,dy=c['offset']
        # Remove pure-bright and dark marks plus their antialias neighbourhood.
        # A short series of dashed annotation marks can match almost perfectly.
        def clear(z):
            mask=(z.min(2)>242)|(z.max(2)<10)
            return cv.dilate(mask.astype('uint8'),np.ones((5,5),'uint8'))==0
        mask=clear(p)[y:v,x:r]&clear(scaled)[y+dy:v+dy,x+dx:r+dx]
        if mask.sum()<max(210,.67*mask.size):continue
        apart=left[y:v,x:r][mask];bpart=right[y+dy:v+dy,x+dx:r+dx][mask]
        if min(apart.std(),bpart.std())<.53:continue
        c['unmarked_pixels']=int(mask.sum())
        c['unmarked_detail']=cc(apart,bpart)
        if c['unmarked_detail']<(.77 if mask.sum()<500 else .63):continue
        def phys(rect,off,orig,sh):
            sx=orig.shape[1]/sh[1];sy=orig.shape[0]/sh[0]
            return [round(rect[0]+2+(u+off[0])*sx) if j%2==0 else round(rect[1]+2+(u+off[1])*sy)
                    for j,u in enumerate([x,y,r,v])]
        c['intersecting_boxes']=[phys(a,(0,0),p,left.shape),phys(b,(dx,dy),q,right.shape)]
        c.update(method='narrow field overlap',labels=[label,label],regions=[a,b],
                 resize=list(target),rescale=scale)
        hits.append(c)
    return max(hits,key=lambda q:q['detail'])if hits else None

def screen(im,name,boxes,scope):
    candidates=[];hits=[];data={}
    for b in boxes:
        x,y,r,t=b
        if min(r-x,t-y)<48 or max(r-x,t-y)>286 or max((r-x)/(t-y),(t-y)/(r-x))>2.85:continue
        if any(iou(b,z)>.81 for z in candidates):continue
        candidates.append(b)
    for a,b in itertools.combinations(candidates,2):
        if not adjacent(a,b):continue
        scope['adjoining']+=1
        if scope['compared']>=450:
            scope['omitted']+=1;continue
        for z in [a,b]:
            if tuple(z)in data:continue
            x,y,r,t=z;p=im[y+2:t-2,x+2:r-2]
            data[tuple(z)]=p if accept(p) else None
        p,q=data[tuple(a)],data[tuple(b)]
        if p is None or q is None:continue
        scope['compared']+=1
        hit=compare(p,q,name,a,b)
        if hit:hits.append(hit)
    # Diagonal neighbours can share a very thin strip. Keep original pixels
    # because normalizing even a one-pixel size difference blurs the strip.
    scope.setdefault('diagonal',0)
    for a,b in itertools.combinations(candidates,2):
        x,y,r,t=a
        l,u,s,v=b
        w,h=r-x,t-y
        if not (.9*w<=s-l<=1.1*w and .9*h<=v-u<=1.1*h):continue
        if not (.94*w<=abs(l-x)<=1.4*w and .94*h<=abs(u-y)<=1.4*h):continue
        if iou(a,b)>0:continue
        if scope['diagonal']>=120:
            scope['omitted']+=1
            break
        scope['diagonal']+=1
        for z in (a,b):
            if tuple(z) in data:continue
            x,y,r,t=z
            p=im[y+2:t-2,x+2:r-2]
            data[tuple(z)]=p if accept(p) else None
        p,q=data[tuple(a)],data[tuple(b)]
        if p is None or q is None:continue
        hit=compare(p,q,name,a,b,native=True)
        if hit and hit['area']>=900 and hit['unmarked_detail']>=.78 and min(hit['supported_sections'])>.60:
            hits.append(hit)
    return hits
