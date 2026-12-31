"""Compare the shape of thin, framed blot rows independently of linear tilt."""
from itertools import combinations
import cv2 as cv
import numpy as np
from PIL import Image
from multipanel import rgb, iou
from field_rescue import similarity

def features(gray,box):
    l,t,r,b=box
    a=gray[t:b,l:r].astype(float)
    density=np.maximum(0,np.percentile(a,85,axis=0)-a)
    strength=density.sum(0)
    if np.mean(density.max(0)>30)<.4 or np.std(strength)<25:return
    center=(density*np.arange(len(a))[:,None]).sum(0)/(1+strength)
    x=np.linspace(-1,1,len(center))
    def residual(y):
        return y-y.mean()-x*(x@y)/(x@x)
    if np.std(residual(center))<.14:return
    return strength,residual(strength),residual(center)

def scan(names,hits,scope):
    for name in names:
        log=scope[name]=dict(compared=0,limited=False)
        with Image.open(name) as im:
            if im.width*im.height>12000000:
                log['limited']=True
                continue
            a=rgb(im)
        gray=cv.cvtColor(a,cv.COLOR_RGB2GRAY)
        parts=[]
        for contour in cv.findContours((gray<125).astype('uint8'),cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)[0]:
            x,y,w,h=cv.boundingRect(contour)
            if not (11<=h<=48 and 80<=w<=800 and 5*h<=w<=24*h):continue
            if cv.contourArea(contour)<.94*(w-1)*(h-1):continue
            box=[x+3,y+2,x+w-3,y+h-2]
            if any(iou(box,p)>.65 for p,_ in parts):continue
            if np.mean(np.ptp(a[y:y+h,x:x+w],axis=2)>25)>.05:continue
            f=features(gray,box)
            if f is not None:parts.append((box,f))
            if len(parts)>=64:
                log['limited']=True
                break
        for (p,(s,u,v)),(q,(t,w,z)) in combinations(parts,2):
            if iou(p,q) or len(s)!=len(t):continue
            log['compared']+=1
            strength=similarity(u,w)
            if strength<.85:continue
            shape=similarity(v,z)
            edge=similarity(np.diff(s),np.diff(t))
            if shape<.85 or edge<.65:continue
            thirds=[similarity(i,j)for i,j in zip(np.array_split(s,3),np.array_split(t,3))]
            if min(thirds)<.65:continue
            hits.append(dict(method='aligned band profiles',labels=[name,name],regions=[p,q],
                orientation='direct',strength=strength,shape=shape,edges=edge,thirds=thirds,
                review_only=True,review_note='Band intensities and vertical positions agree after correcting for tilt. Check whether these lanes share a declared loading control.'))
