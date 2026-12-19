"""Localize individual high-contrast objects in a broader registered pair.

Every reported object must pass the same raw-pixel tests independently.
The parent correspondence is retained to avoid counting multiple objects as
independent panels or articles.
"""
import numpy as np
import cv2 as cv
from multipanel import iou

def islands(a,b,xx,yy,M,h,assess,passes,region):
    if h['area']<55000 or h['anchors']<70 or h['detail']<.75:return
    u,v=h['regions']
    l,t,w,hh=cv.boundingRect(np.float32(yy))
    p=b['lum'][t:t+hh,l:l+w]
    if min(p.shape)<80:return
    median=float(np.median(p))
    # Look for distinct dark objects on an otherwise light, near-uniform field.
    if median<105 or np.mean(abs(p.astype(float)-median)<16)<.52:return
    view=cv.GaussianBlur(p,(7,7),1.6)
    mask=(view<min(median-34,median*.78)).astype('uint8')
    mask=cv.morphologyEx(mask,cv.MORPH_CLOSE,np.ones((9,9),'uint8'))
    shapes=cv.findContours(mask,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]
    found=[]
    for shape in sorted(shapes,key=cv.contourArea,reverse=True)[:16]:
        x,y,z,k=cv.boundingRect(shape);x+=l;y+=t
        if min(z,k)<28 or min(z/k,k/z)<.40 or not (.006<=z*k/p.size<.33):continue
        if cv.contourArea(shape)<.31*z*k:continue
        good=(yy[:,0]>=x-2)&(yy[:,0]<x+z+2)&(yy[:,1]>=y-2)&(yy[:,1]<y+k+2)
        if good.sum()<10:continue
        aa=xx[good];bb=yy[good]
        bounds=[region(aa,a),region(bb,b)]
        if min(min(r[3]-r[1],r[2]-r[0])for r in bounds)<24:continue
        if any(iou(bounds[0],r)>.5 for r in found):continue
        f=assess(a,b,aa,bb,M)
        if not f or not passes(f) or f['fine']<.62 or f['detail']<.79:continue
        found.append(bounds[0])
        f.update(labels=h['labels'],method='registered object detail',regions=bounds,
                 source_to_target=M.tolist(),preview_scales=h['preview_scales'],parent_fields=[u,v])
        yield f

def scattered(gray):
    # Find sparse, dark coloured specks surrounded by white. This class is
    # poorly covered by an image-wide cap on landmark count.
    lo=gray.min(2);hi=gray.max(2)
    white=(lo>223).astype('float32')
    marks=((hi-lo>38)&(lo<158)&(hi>48)).astype('float32')
    a=cv.blur(white,(39,39));b=cv.blur(marks,(39,39))
    valid=(a>.60)&(a<.983)&(b>.018)&(b<.33)
    mask=cv.morphologyEx(valid.astype('uint8'),cv.MORPH_OPEN,np.ones((13,13),'uint8'))
    regions=cv.findContours(mask,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]
    out=np.zeros(mask.shape,'uint8')
    for c in regions:
        x,y,w,h=cv.boundingRect(c)
        if min(w,h)<45 or cv.contourArea(c)<2400:continue
        if (marks[y:y+h,x:x+w]>0).sum()<80:continue
        cv.drawContours(out,[c],0,1,-1)
    return out

def add_landmarks(rgb,plane,scale,points,values,corners):
    if max(rgb.shape[:2])<400:return
    mask=scattered(rgb)
    if mask.sum()<2500:return
    sift=cv.SIFT_create(nfeatures=0,contrastThreshold=.025,edgeThreshold=10)
    contours=cv.findContours(mask,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]
    remaining=4800
    xy=[]
    for c in sorted(contours,key=cv.contourArea,reverse=True)[:30]:
        if remaining<60:break
        x,y,w,h=cv.boundingRect(c)
        l,t=max(0,round(x*scale)-20),max(0,round(y*scale)-20)
        a,b=min(plane.shape[1],round((x+w)*scale)+20),min(plane.shape[0],round((y+h)*scale)+20)
        if min(a-l,b-t)<38 or (b-t)*(a-l)>850000:continue
        q=plane[t:b,l:a]
        kp,desc=sift.detectAndCompute(q,None)
        if not kp:continue
        coords=np.asarray([[k.pt[0]+l,k.pt[1]+t,k.size,k.angle,k.response]for k in kp],np.float32)
        u,v=np.round(coords[:,:2]/scale).astype(int).T
        use=np.where((u>=x)&(v>=y)&(u<x+w)&(v<y+h))[0]
        use=use[mask[v[use],u[use]]>0]
        if len(use)<12:continue
        keep=use[np.argsort(-coords[use,4],kind='stable')[:min(remaining,650)]]
        remaining-=len(keep)
        points.append(coords[keep]);values.append(desc[keep])
        corners.append([x,y,x+w,y+h])

def distinct(x,d):
    # Discard nearly identical detector duplicates near descriptor tile edges.
    # Preserve distinct orientations when supported by the input.
    buckets=np.rint(x[:,:4]/[.7,.7,.5,4.]).astype('int32')
    _,ix=np.unique(buckets,axis=0,return_index=True)
    keep=np.sort(ix)
    return x[keep],d[keep]
