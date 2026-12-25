"""Check internal texture in grids of circular wells, without matching rims."""
import cv2 as cv
import numpy as np
from itertools import combinations


# A dark boundary must surround most of the interior. Reject letters,
# rectangular blots and diagrams before searching for interior matches.
_angles=np.arange(48)*2*np.pi/48
_ring=tuple(np.rint(19.5+np.outer(f(_angles),np.arange(11,20))).astype(int)
            for f in (np.sin,np.cos))


def dark_rim(patch):
    rays=patch[_ring]
    return np.mean(rays[:,:4].mean(1)-rays[:,5:].min(1)>20)>=.8


def refine(im,x,y,r):
    ang=np.arange(64)*np.pi/32
    w=np.arange(max(6,r-4),r+5)
    yy,xx=np.mgrid[y-3:y+4,x-3:x+4]
    i=xx.reshape(-1,1,1)+np.rint(np.outer(w,np.cos(ang))).astype(int)
    j=yy.reshape(-1,1,1)+np.rint(np.outer(w,np.sin(ang))).astype(int)
    v=im[j,i].astype(float)
    k,h=np.unravel_index(v.mean(2).argmin(),v.shape[:2])
    return xx.ravel()[k],yy.ravel()[k],w[h],v[k,h].mean()

def tiles(rgb,name):
    gray=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
    factor=min(1.,1250/max(gray.shape))
    small=cv.resize(gray,None,fx=factor,fy=factor,interpolation=cv.INTER_AREA)
    smooth=cv.GaussianBlur(small,(3,3),.65)
    found=[]
    for low,high in [(13,25),(26,46),(47,80)]:
        if min(small.shape)<low*3:continue
        circles=cv.HoughCircles(smooth,cv.HOUGH_GRADIENT,1,low*1.78,param1=65,
                                    param2=max(18,low),minRadius=low,maxRadius=high)
        if circles is None:continue
        pts=np.rint(circles[0,:160]).astype(int)
        for x,y,r in pts:
            if min(x,y,small.shape[1]-x,small.shape[0]-y)<r:continue
            # Prefer close-packed rows. A single circular icon is not a grid.
            delta=np.abs(pts[:,:2]-[x,y])
            near=(delta.min(1)<.28*r)&(delta.max(1)>1.55*r)&(delta.max(1)<2.55*r)&(abs(pts[:,2]-r)<.26*r)
            if not near.any():continue
            box=[int(round(v/factor)) for v in (x-r,y-r,x+r,y+r)]
            l,t,u,v=box
            patch=cv.resize(gray[t:v,l:u],(40,40),interpolation=cv.INTER_AREA)
            if not dark_rim(patch):
                # Narrow high-contrast rims are sensitive to radius rounding.
                # Re-centre using the rim alone, without any paired image.
                if min(x,y,small.shape[1]-x,small.shape[0]-y)<=r+7:continue
                cx,cy,rad,level=refine(small,x,y,r)
                if level>100:continue
                box=[int(round(v/factor)) for v in (cx-rad,cy-rad,cx+rad+1,cy+rad+1)]
                l,t,u,v=box
                patch=cv.resize(gray[t:v,l:u],(40,40),interpolation=cv.INTER_AREA)
                if not dark_rim(patch):continue
            centre=patch[8:32,8:32]
            if centre.std()<10 or np.mean(centre>246)>.55:continue
            hp=cv.GaussianBlur(patch.astype(np.float32),(3,3),.55)
            hp-=cv.GaussianBlur(hp,(0,0),1.8)
            if hp[8:32,8:32].std()<5:continue
            found.append((name,box,int(r),patch,hp))
            if len(found)>=72:return found
    return found


def compare(a,b):
    p,r,ra,x,f=a
    q,s,rb,y,g=b
    if p==q and min(r[2],s[2])>max(r[0],s[0])+4 and min(r[3],s[3])>max(r[1],s[1])+4:return
    if max(ra,rb)>min(ra,rb)*1.6:return
    if abs(float(x[8:32,8:32].mean())-y[8:32,8:32].mean())>40:return
    best=None
    for mirror in (False,True):
        z=f[:,::-1] if mirror else f
        for size in range(20,29):
            src=cv.resize(z[9:31,9:31],(size,size))
            _,score,_,(l,t)=cv.minMaxLoc(cv.matchTemplate(g[4:36,4:36],src,cv.TM_CCOEFF_NORMED))
            if best is None or score>best[0]:best=score,mirror,size,l+4,t+4,src
    score,mirror,size,l,t,src=best
    if score<.78:return
    dst=g[t:t+size,l:l+size]
    scores=[]
    for i in (0,size//2):
        for j in (0,size//2):
            sl=np.s_[i:(size if i else size//2),j:(size if j else size//2)]
            scores.append(float(cv.matchTemplate(dst[sl],src[sl],cv.TM_CCOEFF_NORMED)[0,0]))
    return dict(method='well interior texture',labels=[p,q],fields=[r,s],regions=[r,s],fine=score,mirror=mirror,quadrants=scores,fit=[size,l,t])


def screen(items,kept,scope):
    counts=scope['well_detail']
    for a,b in combinations(items,2):
        if counts['tested']>=12000 or counts['added']>=30:
            scope['gaps'].append(['well interiors','Pair or alert limit reached'])
            break
        counts['tested']+=1
        h=compare(a,b)
        if not h or h['fine']<.78 or min(h['quadrants'])<.68:continue
        if any(same_pair(h,k) for k in kept):continue
        h['review_group']=1+max((k.get('review_group',0) for k in kept),default=0)
        kept.append(h)
        counts['added']+=1
    scope['triage']['review']=len(kept)
    scope['triage']['field_pairs']+=counts['added']


def same_pair(h,k):
    if len(k.get('regions') or [])!=2:return False
    def close(r,s):
        return max(abs(i-j) for i,j in zip(r,s))<.3*(r[2]-r[0])
    return any(all(h['labels'][i]==k['labels'][j] and close(h['regions'][i],k['regions'][j])
                   for i,j in enumerate(order)) for order in ((0,1),(1,0)))
