"""Resolve combined microscopy montages and identify channel/composite context."""
import cv2 as cv
import numpy as np
from multipanel import cc

def context(a,b):
    def profile(img):
        x=img[::max(1,img.shape[0]//130),::max(1,img.shape[1]//130)]
        diff=x.max(2)-x.min(2)
        mu=x.mean((0,1))
        return (mu/max(mu.sum(),1),float((diff>18).mean()))
    (u,f),(v,g)=map(profile,(a,b))
    return bool(np.max(np.abs(u-v))>.20 or min(f,g)<.025 and max(f,g)>.24)

def seams(a,b):
    # A gutter has to be unusually bright and common to the two fields
    # independently. Check for a regular *series* of gutters, not one peak.
    def profile(frame):
        y=frame.mean(axis=1)
        residual=y-cv.GaussianBlur(y[:,None],(1,0),sigmaX=0,sigmaY=4).ravel()
        return residual/max(2,float(1.4826*np.median(abs(residual-np.median(residual)))))
    if min(len(a),len(b))<125:return
    if min(a.shape[0]/a.shape[1],b.shape[0]/b.shape[1])<2.25:return
    p,q=map(profile,(a,b))
    def near(v,j,n):
        c=round(j*len(v)/n)
        return float(np.max(v[c-3:c+4]))
    for n in range(min(10,min(len(p),len(q))//41),2,-1):
        values=[min(near(p,t,n),near(q,t,n))for t in range(1,n)]
        if min(values)>2.5 and np.median(values)>4:return n

def assess(a,b):
    if min(*a.shape,*b.shape)<36:return
    if max(abs(r/t-1)for r,t in zip(a.shape,b.shape))>.05:return
    b=cv.resize(b,(a.shape[1],a.shape[0]),interpolation=cv.INTER_AREA)
    m=np.eye(2,3,dtype='float32')
    try:
        _,m=cv.findTransformECC(a,b,m,cv.MOTION_TRANSLATION,(cv.TERM_CRITERIA_COUNT|cv.TERM_CRITERIA_EPS,25,1e-5),None,5)
    except cv.error:return
    if abs(m[:,2]).max()>4:return
    b=cv.warpAffine(b,m,(a.shape[1],a.shape[0]),flags=cv.INTER_LINEAR|cv.WARP_INVERSE_MAP)
    def high(x):return cv.GaussianBlur(x,(0,0),.5)-cv.GaussianBlur(x,(0,0),2.5)
    rect=np.s_[6:-6,6:-6]
    u,v=high(a)[rect],high(b)[rect]
    signal=cc(a[rect],b[rect]);fine=cc(u,v)
    if signal<.78 or fine<.59 or min(u.std(),v.std())<.85:return
    shifted=max(cc(u,np.roll(v,delta,axis=axis))for axis in (0,1)for delta in (-5,5))
    if fine-shifted<.22:return
    return dict(signal=signal,fine=fine,shift=shifted,target_shift=m[:,2].tolist())

def split(hit,parts):
    a,b=[img.mean(axis=2).astype('float32')for img in parts]
    flip=a.shape[1]>a.shape[0]
    if flip:a,b=a.T,b.T
    n=seams(a,b)
    if n is None:return []
    def cut(img,i):return img[round(len(img)*i/n):round(len(img)*(i+1)/n)]
    def box(rect,i):
        x,y,r,t=rect
        if flip:return [x+round((r-x)*i/n),y,x+round((r-x)*(i+1)/n),t]
        return [x,y+round((t-y)*i/n),r,y+round((t-y)*(i+1)/n)]
    hits=[]
    for i in range(n):
        reg=assess(cut(a,i),cut(b,i))
        if reg:
            hits.append(dict(labels=hit['labels'],regions=[box(v,i)for v in hit['regions']],method='montage section',
                        original_regions=hit['regions'],parts=n,section=i+1,**reg))
    return hits
