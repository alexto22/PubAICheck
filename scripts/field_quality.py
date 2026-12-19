"""Separate a raw correspondence from a review of possible repeated measurements.

Flat artwork, type and repeated channels can register as well as photographs.
Retain all raw correspondences and a specific reason for context-only matches.
"""
import numpy as np
import cv2 as cv
from multipanel import iou

def profile(im):
    h,w=im.shape[:2]
    if max(h,w)>620:im=cv.resize(im,None,fx=600/max(h,w),fy=600/max(h,w),interpolation=cv.INTER_AREA)
    s=cv.cvtColor(im,cv.COLOR_RGB2GRAY)
    gray=s.astype(np.float32)
    noise=abs(gray-cv.GaussianBlur(gray,(0,0),1.4))
    hist=np.bincount(s.ravel(),minlength=256)/s.size
    flat=float(np.convolve(hist,np.ones(8),mode='valid').max())
    entropy=-float(np.sum(hist[hist>0]*np.log2(hist[hist>0])))
    paper=np.mean(s>=245);dark=np.mean(s<=8)
    rgb=im.astype(np.float32)
    light=rgb.max(2);col=light-rgb.min(2)
    tone=rgb.mean((0,1));tone/=max(1.,float(tone.sum()))
    hsv=cv.cvtColor(im,cv.COLOR_RGB2HSV)
    hues=[]
    for cc in range(0,180,15):
        hues.append(float(np.mean((col>40)&(hsv[:,:,0]>=cc)&(hsv[:,:,0]<cc+15))))
    local=cv.blur(gray,(9,9))
    variation=np.sqrt(np.maximum(0.,cv.blur(gray*gray,(9,9))-local**2))
    constant=(np.max(np.abs(rgb[1:,1:]-rgb[:-1,:-1]),axis=2)<=2)
    return dict(size=[w,h],flat=flat,paper=float(paper),dark=float(dark),entropy=entropy,
                grad=float(np.mean(noise>2.)),active=float(np.mean(variation>3.)),constant=float(np.mean(constant)),
                texture=float(np.percentile(noise,50)),bright=float(np.mean(light>100)),color=float(np.mean(col>30)),
                mean=float(gray.mean()),std=float(gray.std()),tone=tone.tolist(),hues=hues,
                palette=int(np.sum(np.asarray(hues)>.02)))

def rects(pic):
    # Enclosed panel outlines on white are often absent from colour segmentation.
    gray=cv.cvtColor(pic,cv.COLOR_RGB2GRAY)
    boxes=[]
    for level in (130,236):
        mask=cv.morphologyEx(np.uint8(gray<level),cv.MORPH_CLOSE,np.ones((3,3),np.uint8))
        contours,_=cv.findContours(mask,cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)
        for c in contours:
            x,y,w,h=cv.boundingRect(c)
            if min(w,h)<39 or max(w,h)>5*min(w,h)or w*h<4000 or cv.contourArea(c)<.875*w*h:continue
            q=[x,y,x+w,y+h]
            if any(iou(q,p)>.9 for p in boxes):continue
            boxes.append(q)
            if len(boxes)>260:return boxes
    return boxes

def enclosing(box,boxes):
    x,y,u,v=box
    def fit(z):
        a,b,c,d=z
        if not a<=(x+u)/2<c or not b<=(y+v)/2<d:return 0.
        common=max(0,min(u,c)-max(x,a))*max(0,min(v,d)-max(y,b))
        return common/((u-x)*(v-y))
    good=[(iou(z,box),z)for z in boxes if fit(z)>.65]
    if not good:return None
    return list(max(good,key=lambda pair:(pair[0],tuple(pair[1])))[1])

def assignments(regions,labels,frame):
    # Resolve a partial hit to nearby enclosing boundaries if supported. Do not
    # let text or a single tiny patch inherit the texture of an entire figure.
    out=[]
    for box,k in zip(regions,labels):
        q=enclosing(box,frame.get(k,[]))
        if q and iou(q,box)>=.04:out.append(q)
        else:out.append(None)
    return out

def rough(h):
    if h['method']in ('band texture','lane texture','matching bar heights','repeated trace detail'):return True
    a,b=h['regions']
    m=min(a[2]-a[0],a[3]-a[1],b[2]-b[0],b[3]-b[1])
    if m<11:return False
    if h['method']!='distributed texture':return True
    return h['anchors']>=6 and h['area']>=950 and len(h['supported_tiles'])>=3

def photo(p):
    if not p:return False
    if min(p['size'])<24:return False
    return (p['active']>.74 and p['grad']>.47 and p['constant']<.48 and p['flat']<.39
            and p['paper']<.36 and p['entropy']>=4.0 and p['palette']<=5)

def classify(h,fields,pics):
    missing='Insufficient independent field texture'
    if not all(pics):return missing
    if h['method']in ('band texture','lane texture','matching bar heights','repeated trace detail'):return ''
    if h['method']=='matching colours at registered sites':
        sites=np.array(h['paired_centres'][0])
        # Cartesian grids commonly encode data by symbol size, not just colour.
        grid=lambda z:len(set(np.rint(z/6).astype(int)))
        if min(grid(sites[:,j])for j in (0,1))<=len(sites)*.26:return 'Regular grid. Check symbol sizes and column keys.'
        return ''
    p,q=pics
    if max(np.abs(np.asarray(p['tone'])-q['tone']))>.16:return 'Possible shared channel or image overlay'
    if max(np.abs(np.asarray(p['hues'])-q['hues']))>.17:return 'Colour overlay differs between views'
    if abs(p['color']-q['color'])>.18:return 'Check distinct stain or channel'
    if all(fields)and fields[0]==fields[1]and h['labels'][0]==h['labels'][1]:
        if min(p['active'],q['active'])<.9:return 'Shared plotting context in one image'
    if all(photo(v)for v in pics):return ''
    if all(fields)and not (h['labels'][0]==h['labels'][1]and iou(*fields)>.1):
        if (h.get('anchors',0)>=8 or h.get('method')in ('translation','affine'))and h.get('detail',0)>.79:
            if all(v['paper']<.7 and v['flat']<.67 and v['grad']>.38 and v['constant']<.57 and v['entropy']>3.6 for v in pics):return ''
            if all(60<v['mean']<240 and v['std']>4 and v['dark']<.01 and v['paper']<.1 and v['palette']==0 and v['flat']<.82 for v in pics)and h.get('signal',0)>.9:return ''
            if all(v['dark']>.25 and v['color']>.1 and v['bright']>.02 for v in pics):return ''
    return missing
