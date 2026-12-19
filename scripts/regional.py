"""Translation-only rescue using texture outside high-contrast graphics."""
import cv2 as cv
import numpy as np
from patches import corr, detail


def planes(a):
    edge = cv.morphologyEx(a, cv.MORPH_GRADIENT, np.ones((3,3),np.uint8))
    mask = cv.dilate((edge>=64).astype("uint8"),np.ones((7,7),np.uint8))==0
    residual = cv.Laplacian(a, cv.CV_32F)
    return np.clip(residual,-12,12)*mask, mask, detail(a)


def regional(x,y,log,labels):
    # Dense overlapping view of the entire source, including final edge tiles.
    h,w=x.shape
    size=48
    if min(h,w,*y.shape)<size:
        return
    a,ma,ha=planes(x)
    b,mb,hb=planes(y)
    def starts(n):
        return np.unique(np.linspace(0,n-size,min(9,1+int(np.ceil((n-size)/32)))).astype(int))
    proposals=[]
    for i in starts(h):
        for j in starts(w):
            u=a[i:i+size,j:j+size]
            if u.std()<.18:
                continue
            log["windows"]+=1
            _,peak,_,(cx,cy)=cv.minMaxLoc(cv.matchTemplate(b,u,cv.TM_CCORR_NORMED))
            if peak>=.30:
                proposals.append((peak,int(j),int(i),cx,cy))
    for peak,j,i,cx,cy in sorted(proposals,reverse=True):
        src=np.s_[i:i+size,j:j+size]
        dst=np.s_[cy:cy+size,cx:cx+size]
        mask=ma[src]&mb[dst]
        count=int(mask.sum())
        r=corr(a[src][mask],b[dst][mask]) if count>=256 else 0.
        hp=corr(ha[src][mask],hb[dst][mask]) if count>=256 else 0.
        # Reject aligned lettering or smooth silhouettes without matching noise.
        controls=[]
        for axis in (0,1):
            for step in (-6,6):
                v=np.roll(b[dst],step,axis=axis)
                controls.append(corr(a[src][mask],v[mask]) if count>=256 else 0.)
        ok=r>=.68 and hp>=.68 and max(map(abs,controls))<=r-.18
        rec=dict(locations=labels,source_xy=[j,i],target_xy=[cx,cy],side=size,
                 peak=peak,retained=count,noise_r=r,detail_r=hp,shifted=controls,accepted=ok)
        log["raw"]+=1
        log["rejected"]+=int(not ok)
        if len(log["checks"])<200:
            log["checks"].append(rec)
        else:
            log["unlogged"]+=1
        if ok:
            mat=np.array([[1.,0.,cx-j],[0.,1.,cy-i]])
            p=np.float32([[j,i],[j+47,i],[j+47,i+47],[j,i+47]])
            return mat,p,p+np.float32([cx-j,cy-i]),dict(method="regional translation",region=rec)
