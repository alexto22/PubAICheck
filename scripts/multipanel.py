"""Look for local image reuse in compound figures. Work only on derived arrays."""
import cv2 as cv
import numpy as np
from PIL import Image


def rgb(im):
    if im.width * im.height > 50_000_000:
        raise ValueError("Image over 50 megapixels")
    if "A" in im.getbands() or "transparency" in im.info:
        im = im.convert("RGBA")
        im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
    return np.asarray(im.convert("RGB"))


def split(image):
    """Propose rectangles supported by nonwhite content. Do not score these as detections."""
    h,w = image.shape[:2]
    small = max(32,round(min(w,h)*.017))
    boxes = []
    a = image.min(2)
    for thresh in (246,198):
        y = (a < thresh).astype('uint8')
        # Erode labels and connecting seams without expanding across white gutters.
        n = max(5, min(21, min(h,w)//115))|1
        y = cv.morphologyEx(y,cv.MORPH_OPEN,cv.getStructuringElement(cv.MORPH_RECT,(n,n)))
        cnt,_,cc,_ = cv.connectedComponentsWithStats(y,connectivity=4)
        for x,t,b,d,area in cc[1:]:
            if min(b,d)<small or b*d<2200 or area/(b*d)<.55 or max(b/d,d/b)>9:continue
            box=tuple(map(int,(x,t,x+b,t+d)))
            if any(iou(box,q)>.85 for q in boxes):continue
            s=image[t:t+d,x:x+b]
            # Flat color rectangles in diagrams and bars have few distinct levels.
            if min(vf(s))<.04:continue
            boxes.append(box)
    return sorted(boxes,key=lambda v: (v[1],v[0]))

def vf(s):
    sample=s[::max(1,len(s)//150),::max(1,s.shape[1]//150)]
    hist=np.bincount(sample.max(2).ravel(),minlength=256).astype(float)
    return 1-hist.max()/hist.sum(),(hist>1).sum()/256

def iou(a,b):
    x,y,w,h=a;u,v,l,r=b
    area=max(0,min(w,l)-max(x,u))*max(0,min(h,r)-max(y,v))
    return area/((w-x)*(h-y)+(l-u)*(r-v)-area)

SIDE=210

def measure(u):
    """Scalar brightness, contrast normalized for features only."""
    g=u.max(2).astype('float32')
    lo,hi=np.percentile(g,[5,96])
    y=np.clip((g-lo)*220/max(6,hi-lo),0,255).astype('uint8')
    keys,desc=cv.SIFT_create(nfeatures=420,contrastThreshold=.014).detectAndCompute(y,None)
    pts=np.float32([k.pt for k in keys]).reshape(-1,2)
    return g,pts,desc

def fingerprint(img,label,scope):
    boxes=split(img)
    if len(boxes)>80:
        scope['boxes_omitted']+=len(boxes)-80
        boxes=sorted(boxes,key=lambda u:-(u[2]-u[0])*(u[3]-u[1]))[:80]
    scope['boxes'][label]=boxes
    output=[]
    for i,box in enumerate(boxes):
        x,y,r,b=box
        pic=cv.resize(img[y:b,x:r],(SIDE,SIDE),interpolation=cv.INTER_AREA)
        output.append((label,i,box,measure(pic)))
    return output

def cc(a,b):
    a=a-a.mean()
    b=b-b.mean()
    return float(np.clip((a*b).sum()/max(1.e-12,float(np.sqrt((a*a).sum()*(b*b).sum()))),-1,1))

def candidates(x,y):
    u,p,z=x
    v,q,t=y
    if min(len(p),len(q))>=6:
        found=cv.BFMatcher().knnMatch(z,t,k=2)
        pairs=[(l.queryIdx,l.trainIdx)for l,r in found if l.distance<.80*r.distance]
        if len(pairs)>=6:
            ai,bi=np.asarray(pairs).T
            a,b=p[ai],q[bi]
            M,ok=cv.estimateAffine2D(a,b,method=cv.RANSAC,ransacReprojThreshold=2.,maxIters=1200,confidence=.999)
            if M is not None and ok.sum()>=6:
                s=np.linalg.svd(M[:,:2],compute_uv=False)
                inliers=a[ok.ravel().astype(bool)]
                if s[0]<3.8 and s[1]>.24 and s[0]<s[1]*3.5 and cv.contourArea(cv.convexHull(inliers))>250:
                    yield M,'affine',int(ok.sum())
    # Coarse search for small displacements in same-scale low-detail panels.
    a=cv.resize(u,(60,60),interpolation=cv.INTER_AREA)
    b=cv.resize(v,(60,60),interpolation=cv.INTER_AREA)
    match=cv.matchTemplate(a,b[6:-6,6:-6],cv.TM_CCOEFF_NORMED)
    _,peak,_,(x0,y0)=cv.minMaxLoc(match)
    if peak>.82:
        fine=cv.matchTemplate(u,v[24:-24,24:-24],cv.TM_CCOEFF_NORMED)
        _,peak,_,(x0,y0)=cv.minMaxLoc(fine)
        if peak>.82:
            yield np.array([[1.,0.,24-x0],[0.,1.,24-y0]]),'translation',0

def assess(x,y,M,method,n):
    # Evaluate only the shared interior, away from boundaries, text and scale bars.
    g=x[0];h=y[0];s=SIDE
    a=cv.warpAffine(g,M,(s,s),flags=cv.INTER_LINEAR)
    good=np.zeros_like(g,dtype='uint8')
    good[6:-6,6:-6]=1
    valid=(cv.warpAffine(good,M,(s,s),flags=cv.INTER_NEAREST)&good).astype(bool)
    if valid.sum()<s*s*.13:return
    # Mask local extremes of white annotations on a dark field.
    if max(np.median(a[valid]),np.median(h[valid]))<145:
        ink=((a>210)|(h>210)).astype('uint8')
        valid &= cv.dilate(ink,np.ones((5,5),np.uint8))==0
    edge=cv.erode(valid.astype('uint8'),np.ones((5,5),np.uint8)).astype(bool)
    if edge.sum()<s*s*.11:return
    def smooth(y):return cv.GaussianBlur(y,(0,0),1.1)
    def detail(y):return cv.GaussianBlur(y,(0,0),.7)-cv.GaussianBlur(y,(0,0),2.6)
    a0=smooth(a);b0=smooth(h)
    u,v=detail(a),detail(h)
    c=cc(a0[edge],b0[edge])
    r=cc(u[edge],v[edge])
    if min(abs(c),abs(r))<.12:return
    base=1 if r>=0 else -1
    checks=[base*cc(u[edge],np.roll(v,d,axis=j)[edge])for j in (0,1) for d in (-7,7)]
    tiles=[]
    for y0 in range(0,s,42):
        for x0 in range(0,s,42):
            dst=np.s_[y0:y0+42,x0:x0+42];sel=edge[dst]
            if sel.sum()<450:continue
            av=u[dst][sel];bv=v[dst][sel]
            if min(av.std(),bv.std())<.7:continue
            if base*cc(av,bv)>.45:tiles.append([x0,y0])
    # Suppress typography and diagram edges. Check variation inside real texture
    # without flat backgrounds, saturated ink or extreme edges dominating.
    fine_a=a-cv.GaussianBlur(a,(0,0),1.1)
    fine_b=h-cv.GaussianBlur(h,(0,0),1.1)
    def soft(s):
        cap=max(float(np.percentile(np.abs(s[edge]),88)),.6)
        return np.clip(s,-cap,cap)
    fa,fb=soft(fine_a),soft(fine_b)
    kept=edge & (a>2) & (a<252) & (h>2) & (h<252)
    if kept.sum()<max(900,edge.sum()*.18):return
    local=base*cc(fa[kept],fb[kept])
    contrast=min(float(fa[kept].std()),float(fb[kept].std()))
    # Striated tissue can correlate after a shift along the fibers. Include
    # controls in both directions and require matching fine detail as well.
    margin=abs(r)-float(np.median(checks))
    # Uneven illumination changes broad intensities. Count such a match
    # only with abundant independent landmarks and distributed fine texture.
    diffuse=(n>=40 and len(tiles)>=12 and base*c>=.45 and abs(r)>=.65
             and local>=.65 and contrast>1.5)
    passed=((base*c>=.72 or diffuse) and abs(r)>=.48 and abs(r)-max(checks)>=.06 and margin>=.23
            and ((local>=.45 and contrast>.48) or (n>=16 and abs(r)>=.9 and local>=.3 and contrast>.2)) and len(tiles)>=4
            and len({v[0] for v in tiles})>=2 and len({v[1] for v in tiles})>=2)
    return dict(match=bool(passed),method=method,anchors=n,signal=c,detail=r,shift=checks,fine=local,texture=contrast,
                supported_tiles=tiles,area=int(edge.sum()),panel_matrix=M.tolist())

def empty():
    return dict(boxes={},boxes_omitted=0,tried=0,overlap_excluded=0,pairs_omitted=0,proposals=0)

def match(first,second,scope,debug=None,limit=6000):
    output=[]
    for ai,a in enumerate(first):
        for bi,b in enumerate(second):
            if a[0]==b[0]:
                if ai>=bi:continue
                if iou(a[2],b[2])>.05:
                    scope['overlap_excluded']+=1
                    continue
            if scope['tried']>=limit:
                scope['pairs_omitted']+=1
                continue
            scope['tried']+=1
            for M,kind,n in candidates(a[3],b[3]):
                scope['proposals']+=1
                proof=assess(a[3],b[3],M,kind,n)
                if proof is None:continue
                proof.update(labels=[a[0],b[0]],indices=[a[1],b[1]],regions=[a[2],b[2]])
                if debug is not None:debug.append(proof)
                if proof['match']:
                    output.append(proof)
                    break
    return output
