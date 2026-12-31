"""Align sparse detail inside lightly stained round fields, excluding the rim."""
from itertools import combinations
import numpy as np
import cv2 as cv
from PIL import Image
from multipanel import rgb,iou,cc

SIDE=88
cen=(SIDE-1)/2
yy,xx=np.mgrid[:SIDE,:SIDE]
disc=(xx-cen)**2+(yy-cen)**2 < (SIDE*.375)**2
sector=[disc & ((yy<cen)==u) & ((xx<cen)==v) for u in (False,True) for v in (False,True)]

def circles(image,name):
    gray=cv.cvtColor(image,cv.COLOR_RGB2GRAY)
    seen=[]
    for th in (234,206,149):
        b=cv.morphologyEx((gray<th).astype('uint8'),cv.MORPH_CLOSE,np.ones((3,3),'uint8'))
        for part in cv.findContours(b,cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)[0]:
            x,y,w,h=cv.boundingRect(part)
            if not (45<=min(w,h)<=580 and .88<w/h<1.14):continue
            if not .69<cv.contourArea(part)/(w*h)<.855:continue
            box=[x,y,x+w,y+h]
            if any(iou(box,p)>.6 for p in seen):continue
            xy=part[:,0,:].astype(float)-[x+(w-1)/2,y+(h-1)/2]
            radius=np.linalg.norm(xy/[w,h],axis=1)
            if np.quantile(np.abs(radius-.5),.9)>.037:continue
            a=cv.resize(gray[y:y+h,x:x+w].astype(np.float32),(SIDE,SIDE),interpolation=cv.INTER_AREA)
            hp=cv.GaussianBlur(a,(3,3),.55)-cv.GaussianBlur(a,(0,0),2.4)
            hp[(xx-cen)**2+(yy-cen)**2 > (SIDE*.437)**2]=0
            scale=hp[disc].std()
            if scale<1 or len(seen)>=24:continue
            seen.append(box)
            yield name,box,np.clip(hp,-scale*6,scale*6)

def orient(a,flip,angle,scale):
    if flip:a=a[:,::-1]
    mat=cv.getRotationMatrix2D((cen,cen),angle,scale)
    return cv.warpAffine(a,mat,(SIDE,SIDE))

def align(one,two):
    f,p,a=one;g,q,b=two
    if f==g and iou(p,q)>.05:return
    if not .5<(p[2]-p[0])/(q[2]-q[0])<2:return
    def fit(flip,angle,scale):
        z=orient(a,flip,float(angle),scale)[15:-15,15:-15]
        r=cv.matchTemplate(b[8:-8,8:-8],z,cv.TM_CCOEFF_NORMED)
        _,val,_,(x,y)=cv.minMaxLoc(r)
        return val,flip,angle,scale,x-7,y-7
    best=max(fit(flip,angle,1.)for flip in (False,True) for angle in range(0,360,6))
    val,flip,angle,scale,dx,dy=best
    if val<.24:return
    val,flip,angle,scale,dx,dy=max(fit(flip,angle+d,s)for d in range(-3,4) for s in (.94,.97,1.,1.03,1.06))
    z=orient(a,flip,angle,scale)
    w=np.roll(b,(-dy,-dx),(0,1))
    fine=cc(z[disc],w[disc])
    groups=[round(cc(z[k],w[k]),4)for k in sector]
    offset=max(cc(z[disc],np.roll(w,j,i)[disc])for i in (0,1)for j in (-5,5))
    return dict(method='round field interior',labels=[f,g],regions=[p,q],fine=round(fine,4),
                orientation='horizontal' if flip else 'direct',angle_ccw=angle%360,
                scale=scale,shift=[dx,dy],sectors=groups,displaced=round(offset,4))

def scan(names,hits,scope):
    items=[]
    for name in names:
        with Image.open(name) as im:
            items.extend(circles(rgb(im),name))
    scope['objects']=[[n,b] for n,b,u in items]
    scope['probes']=0
    scope['rejected']=[]
    scope['limited']=False
    for i,(one,two) in enumerate(combinations(items,2)):
        if i>=250 or scope['probes']>=250:
            scope['limited']=True
            break
        scope['probes']+=1
        h=align(one,two)
        if not h:continue
        if h['fine']>.48 and sorted(h['sectors'])[1]>.28 and h['fine']-h['displaced']>.32:
            h.update(review_only=True,review_note='Compare the positions of individual spots away from the rim and check the labels.')
            hits.append(h)
        elif len(scope['rejected'])<12:
            scope['rejected'].append(h)
