"""Register local details without assuming supplied images are separate panels.

The file names and locations of known examples do not enter extraction or matching.
Text and common scale bars can have impressive feature scores. Require distributed
evidence from intensity texture and use displaced versions as controls.
"""
import cv2 as cv
import numpy as np
from collections import Counter
from multipanel import cc

SIZE=2080
MAX_FEATURES=6800


def describe(img,key):
    size=min(SIZE/max(img.shape[:2]),1.)
    copy=cv.resize(img,None,fx=size,fy=size,interpolation=cv.INTER_AREA)if size<1 else img
    lum=(.45*copy.max(2)+.55*copy.min(2)).astype('uint8')
    # Locally boost low-contrast areas for feature discovery only.
    clip=cv.createCLAHE(clipLimit=3.,tileGridSize=(max(4,lum.shape[1]//94),max(4,lum.shape[0]//94)))
    det=clip.apply(lum)
    roi=(lum>249).astype('float32')
    white=cv.blur(roi,(17,17))
    mask=((white<.29)&(cv.blur((lum<3).astype('float32'),(17,17))<.93)).astype('uint8')*255
    feature=cv.SIFT_create(nfeatures=MAX_FEATURES,contrastThreshold=.013,edgeThreshold=12)
    points,desc=feature.detectAndCompute(det,mask)
    if points:
        xy=np.array([q.pt for q in points],dtype='float32')
        desc=np.sqrt(desc/np.maximum(desc.sum(1,keepdims=True),1.e-8))
    else:xy=np.zeros((0,2),np.float32)
    # Preserve image proportions if the native view needed downsampling.
    return dict(xy=xy,desc=desc,view=copy,lum=lum,ratio=copy.shape[1]/img.shape[1],key=key)


def correspondence(a,b):
    if min(len(a['xy']),len(b['xy']))<8:return
    same=a['key']==b['key']
    cv.setRNGSeed(427)
    match=cv.FlannBasedMatcher(dict(algorithm=1,trees=4),dict(checks=48))
    matches=match.knnMatch(a['desc'],b['desc'],k=(6 if same else 3))
    pairs={}
    for i,choices in enumerate(matches):
        if same:
            x,y=a['xy'][i]
            ids=[]
            for q in choices:
                u,v=b['xy'][q.trainIdx]
                if max(abs(x-u),abs(y-v))>24:ids.append(q)
            choices=ids
        if len(choices)<2 or choices[0].distance>=.78*choices[1].distance:continue
        j=choices[0].trainIdx
        if same:
            x,y=a['xy'][i];u,v=b['xy'][j]
            if (u<x and abs(u-x)>=abs(v-y))or(v<y and abs(v-y)>abs(u-x)):i,j=j,i
        pairs[i,j]=choices[0].distance
    if len(pairs)<7:return
    left,right=np.array(list(pairs)).T
    return a['xy'][left],b['xy'][right]


def roi(a,b,M,kp,info):
    """Verify a proposed transform using the recorded pixel values."""
    x,y,w,h=cv.boundingRect(np.float32(kp))
    raw_a=a['lum'];raw_b=b['lum']
    if min(w,h)<12 or max(w,h)<32 or w*h<900:return
    if w*h>1300000:return
    left=max(0,x-14);top=max(0,y-14)
    right=min(raw_b.shape[1],x+w+14);bottom=min(raw_b.shape[0],y+h+14)
    wh=(right-left,bottom-top)
    aff=M.copy()
    aff[:,2]-=[left,top]
    u=cv.warpAffine(raw_a,aff,wh,flags=cv.INTER_LINEAR,borderValue=255)
    v=raw_b[top:bottom,left:right]
    shape0=cv.convexHull(np.int32(kp-[left,top]))
    support=cv.fillConvexPoly(np.zeros(v.shape,np.uint8),shape0,1)
    support=cv.dilate(support,np.ones((19,19),np.uint8))
    keep=(support>0) & (u>3) & (v>3) & (u<250) & (v<250)
    if keep.sum()<max(700,.34*support.sum()):return
    def smooth(x,sigma):return cv.GaussianBlur(x,(0,0),sigma)
    u=u.astype('float32');v=v.astype('float32')
    def feature(y):
        p=smooth(y,.7);q=smooth(y,2.7)
        r=y-smooth(y,1.05)
        def bounded(g):
            z=np.percentile(abs(g[keep]),88)
            return np.clip(g,-z,z)
        return bounded(p-q),bounded(r)
    x1,x2=feature(u);y1,y2=feature(v)
    def score(i,j):return cc(i[keep],j[keep])
    detail=score(x1,y1);fine=score(x2,y2)
    contrast=min(float(x2[keep].std()),float(y2[keep].std()))
    if min(detail,fine)<.2:return
    shift=max(score(x1,np.roll(y1,d,axis=ax))for d in (-5,5)for ax in (0,1))
    valid=[]
    for yy in range(0,wh[1]-11,22):
        for xx in range(0,wh[0]-11,22):
            j=np.s_[yy:yy+22,xx:xx+22];m=keep[j]
            if m.sum()<146:continue
            l=x2[j][m];r=y2[j][m]
            if min(l.std(),r.std())<.35:continue
            if cc(l,r)>.43 and cc(x1[j][m],y1[j][m])>.57:valid.append((xx,yy))
    # A row of glyphs or a single straight edge is not distributed tissue detail.
    result=dict(anchors=len(kp),detail=detail,fine=fine,contrast=contrast,
                shift=shift,tiles=len(valid),native_matrix=aff.tolist(),target_origin=[left,top])
    if info is not None:info.append(result.copy())
    if detail<.58 or fine<.4 or contrast<.42 or detail-shift<.19:return
    if len(valid)<4 or min(len(set(v))for v in zip(*valid))<2:return
    if len(kp)<12 and (len(valid)<7 or fine<.67 or detail<.8):return
    # Record colour and channel differences separately from alignment quality.
    src=cv.warpAffine(a['view'],aff,wh,flags=cv.INTER_LINEAR)
    dst=b['view'][top:bottom,left:right]
    def shades(pic):
        sub=pic[keep].astype('float32')
        mean=sub.mean(0)
        return (mean/max(float(mean.sum()),1)).tolist()
    # Assess near-flat fills on the entire proposed image area. Excluding
    # white first would leave letters and map borders looking textured.
    def flat(pic):
        vec=pic.min(2).ravel()
        counts=np.bincount(vec,minlength=256)
        return float(np.convolve(counts,np.ones(6),mode='valid').max()/len(vec))
    result['flat']=[flat(src),flat(dst)]
    if max(result['flat'])>=.45:return
    aa=shades(src);bb=shades(dst)
    result['color_difference']=float(np.max(abs(np.array(aa)-bb)))
    from stacked import context
    result['channel_context']=context(src,dst)
    return result


def region(xy,scale,img,pad=8):
    x,y,w,h=cv.boundingRect(np.float32(xy))
    return [round(t/scale) for t in (max(0,x-pad),max(0,y-pad),min(img.shape[1],x+w+pad),min(img.shape[0],y+h+pad))]


def clusters(pts):
    # On the set of verified matches, split distant unrelated locations.
    x=np.int32(pts//6)
    grid=np.zeros((x[:,1].max()+8,x[:,0].max()+8),np.uint8)
    grid[x[:,1]+3,x[:,0]+3]=1
    _,labels=cv.connectedComponents(cv.dilate(grid,np.ones((7,7),np.uint8)))
    group=labels[x[:,1]+3,x[:,0]+3]
    for k,n in Counter(group).most_common(16):
        if n>=7:yield group==k


def pair(a,b,log=None):
    found=correspondence(a,b)
    if found is None:return []
    u,v=found
    output=[]
    for iteration in range(32):
        if len(u)<7:break
        M,ok=cv.estimateAffinePartial2D(u,v,method=cv.RANSAC,ransacReprojThreshold=2.8,maxIters=1900,confidence=.995)
        if M is None or ok.sum()<7:break
        mask=ok.ravel().astype(bool)
        p=u[mask];q=v[mask];u=u[~mask];v=v[~mask]
        if not .28<np.linalg.norm(M[0,:2])<3.5:continue
        for group in clusters(q):
            x=p[group];y=q[group]
            if min(len(np.unique(np.round(t/3),axis=0))for t in [x,y])<7:continue
            if cv.contourArea(cv.convexHull(y))<380:continue
            rel,used=cv.estimateAffine2D(x,y,method=cv.RANSAC,ransacReprojThreshold=1.65,maxIters=300,confidence=.99)
            if rel is None or used.sum()<7:continue
            h=np.linalg.svd(rel[:,:2],compute_uv=False)
            if h[0]>h[1]*1.22 or h[1]<.24:continue
            take=used.ravel().astype(bool);x=x[take];y=y[take]
            verdict=roi(a,b,rel,y,log)
            if not verdict:continue
            boxes=[region(t,m['ratio'],m['view'])for t,m in ((x,a),(y,b))]
            verdict.update(labels=[a['key'],b['key']],method='local texture',regions=boxes,
                           source_to_target=rel.tolist(),preview_scales=[a['ratio'],b['ratio']])
            output.append(verdict)
    return output
