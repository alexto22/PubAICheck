"""Test intensity and band detail in whole strips and within the same blot.

Find boxes from the image, not the journal legend. Record reverse orientations
and displaced controls. A local match may be an intentionally shared control.
"""
import cv2 as cv
import numpy as np
from multipanel import cc,iou
from collections import defaultdict
LIMIT=140
MAX_CHECKS=420
TARGET=(232,56)

def normalize(z):
    return cv.resize(z.astype(np.float32),TARGET,interpolation=cv.INTER_LINEAR)[7:-7,10:-10].copy()

def candidates(gray,spread,known):
    boxes=list(known)
    for level in [248,224]:
        mask=cv.morphologyEx(np.uint8((gray<level)&(spread<25)),cv.MORPH_OPEN,np.ones((3,5),np.uint8))
        contours,_=cv.findContours(mask,cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x,y,w,h=cv.boundingRect(contour)
            if min(w,h)<12 or w<67 or w*h<1100 or not 2.3<=w/h<=32:continue
            if cv.contourArea(contour)<.71*w*h:continue
            r=[x,y,x+w,y+h]
            if any(iou(r,p)>.83 for p in boxes):continue
            boxes.append(r)
            if len(boxes)>220:break
    return boxes

def is_strip(z):
    h,w=z.shape
    if h<10 or w<48 or w/h<1.74:return False
    a=normalize(z)
    if not (8<a.mean()<249)or np.std(a)<3.2:return False
    if (a>252).mean()>.4 or (a<3).mean()>.4:return False
    # Identify a dark band against local background, ignoring borders.
    profiles=a.mean(1)[4:-4]
    pos=int(np.argmin(profiles))
    if pos<3 or pos>=len(a)-3:return False
    delta=float((profiles[:4].mean()+profiles[-4:].mean())*.5-profiles[pos])
    if delta<max(.25*a.std(),1.25):return False
    col=a.mean(0)
    if col.std()<.13*a.std():return False
    return True

def collect(im,label,known,scope):
    gray=cv.cvtColor(im,cv.COLOR_RGB2GRAY)
    boxes=candidates(gray,im.max(2)-im.min(2),known)
    strips=[]
    for q in boxes:
        x,y,r,t=q
        area=gray[y:t,x:r]
        # Exclude coloured legends and diagrams. Small compression fringes remain eligible.
        region=im[y:t,x:r]
        if np.mean((region.max(2)-region.min(2))>27)>.07:continue
        if not is_strip(area):continue
        if len(strips)>=LIMIT:scope['omitted']+=1;continue
        pic=normalize(area)
        part=[cv.resize(pic,(40,12),interpolation=cv.INTER_AREA)]
        part.extend(cv.resize(v,(40,12),interpolation=cv.INTER_AREA)for v in (pic[:,:159],pic[:,-159:]))
        strips.append(dict(label=label,box=q,view=pic,raw=area.copy(),part=np.stack(part)))
    scope['boxes'][label]=[a['box']for a in strips]
    return strips

def equivalent(a,b):
    h,w=a.shape
    score=cv.matchTemplate(a,b[8:-8,22:-22],cv.TM_CCOEFF_NORMED)
    _,peak,_,(x,y)=cv.minMaxLoc(score)
    if peak<.52:return
    ini=np.float32([[1,0,x-22],[0,1,y-8]])
    try:
        fit,M=cv.findTransformECC(b,a,ini.copy(),cv.MOTION_AFFINE,(3,45,1.e-5),None,5)
    except cv.error:return
    if not .58<M[0,0]<1.6 or not .55<M[1,1]<1.65 or abs(M[0,1])>.48 or abs(M[1,0])>.08:return
    def reg(q):return cv.warpAffine(q,M,(w,h),flags=cv.INTER_LINEAR|cv.WARP_INVERSE_MAP)
    keep=reg(np.ones((h,w),np.float32))>.99
    keep[:2]=keep[-2:]=False;keep[:,:5]=keep[:,-5:]=False
    if keep.sum()<.5*h*w:return
    u=reg(a)
    def compare(x,y):return cc(x[keep],y[keep])
    signal=compare(u,b)
    if signal<.95:return
    def details(t,d):
        q=t-cv.GaussianBlur(t,(0,0),d)
        cap=max(.5,float(np.percentile(abs(q[keep]),75)))
        return np.clip(q,-cap,cap)
    x,y=[details(z,2.)for z in [u,b]]
    p,q=[details(z,4.)for z in [u,b]]
    fine=compare(x,y);detail=compare(p,q)
    if fine<.4 or detail<.58:return
    shift=[compare(x,np.roll(y,dx,axis=axis))for axis,dx in ((0,-7),(0,7),(1,-16),(1,16))]
    spread=min(float(t[keep].std())for t in (x,y))
    blocks=[]
    for i in range(6):
        sl=np.s_[:,i*35:(i+1)*35]
        sel=keep[sl]
        if sel.sum()<370:continue
        if min(z[sl][sel].std()for z in (x,y))<.4:continue
        if cc(x[sl][sel],y[sl][sel])>.48 and cc(p[sl][sel],q[sl][sel])>.6:blocks.append(i)
    accepted=(signal>=.985 and fine>.62 and detail>.68 and fine-max(shift)>.15 and spread>=.4
              and len(blocks)>=3 and blocks[-1]-blocks[0]>=3)
    # Compare brighter pixels separately. A repeated dark oval or border can
    # agree even when the intervening texture clearly differs.
    bg=keep&(u>np.median(u[keep]))&(b>np.median(b[keep]))
    backing=[]
    if bg.sum()>420:
        for radius in (1.2,2.4):
            backing.append(cc(*[(z-cv.GaussianBlur(z,(0,0),radius))[bg]for z in (u,b)]))
    from scipy.signal import find_peaks
    def count_peaks(z):
        # Subtract each lane's local background before comparing the peaks.
        profile=z[12:-12].mean(0)-.5*(z[:5].mean(0)+z[-5:].mean(0))
        return len(find_peaks(-profile,prominence=max(3.,np.ptp(profile)*.1),distance=26,width=12)[0])
    npeak=min(count_peaks(a),count_peaks(b))
    corroborates=(len(backing)==2 and backing[0]>.15 and backing[1]>.32)
    multiple=(npeak>=3 and len(blocks)>=4 and signal>=.99)
    accepted=accepted and (corroborates or multiple) and min(np.mean(a>35),np.mean(b>35))>.78
    return dict(accepted=bool(accepted),signal=signal,fine=fine,detail=detail,texture=spread,
                background=backing,distinct_bands=npeak,
                shift=shift,sections=blocks,strip_target_to_oriented_source=M.tolist(),view_size=[212,42],
                method='registered strip detail')

def rank(rows,scope):
    def norm(x):
        x=x.reshape(len(x),-1)
        y=x-x.mean(1,keepdims=True)
        return y/np.maximum(1.e-7,np.linalg.norm(y,axis=1,keepdims=True))
    if len(rows)<2:return []
    z=np.stack([r['part']for r in rows])
    ranked={}
    # Screen whole and displaced sections from either end for partial matches.
    for flip in [0,1]:
        a=norm(z[:,0,2:-2,3:-3])
        for part in range(3):
            q=z[:,part,:,::-1]if flip else z[:,part]
            for v in [1,2,3]:
                for s in (2,3,4):
                    b=norm(q[:,v:v+8,s:s+34])
                    for start in range(0,len(rows),300):
                        m=a[start:start+300]@b.T
                        ii,jj=np.where(m>.81)
                        for i,j in zip(ii,jj):
                            u=int(start+i);w=int(j)
                            if u==w:continue
                            left,right=rows[u],rows[w]
                            if left['label']==right['label']and iou(left['box'],right['box'])>.04:continue
                            w0,h0=left['raw'].shape[::-1];w1,h1=right['raw'].shape[::-1]
                            if not .46<(w0*h1)/(w1*h0)<2.18:continue
                            k=(min(u,w),max(u,w),flip)
                            value=(float(m[i,j]),u,w,flip)
                            if k not in ranked or value>ranked[k]:ranked[k]=value
    scope['pair_candidates']=len(ranked)
    return sorted(ranked.values(),reverse=True)

def match(rows,scope,log=None):
    guesses=rank(rows,scope)
    scope['unverified']=max(0,len(guesses)-MAX_CHECKS)
    out=[]
    for score,i,j,flip in guesses[:MAX_CHECKS]:
        a,b=rows[i],rows[j]
        u=a['view'][:,::-1]if flip else a['view']
        h=equivalent(u,b['view'])
        if not h:continue
        h.update(labels=[a['label'],b['label']],regions=[a['box'],b['box']],flipped=bool(flip),rank=score)
        if log is not None:log.append(h)
        if h['accepted']:out.append(h)
    return out

def empty():return dict(boxes={},omitted=0,pair_candidates=0,unverified=0)

def local_strip(arr,origin,other,transform,width):
    # Use actual image pixels for all checks on an isolated lane, with a
    # different search area for alignment from the high frequency test.
    a=arr[:,origin-width:origin+width]
    b=arr[:,other-width:other+width]
    if min(*a.shape,*b.shape)<12 or a.shape!=b.shape or a.shape[1]<.8*a.shape[0]:return
    if transform:a=np.ascontiguousarray(a[::-1,::-1])
    for patch in (a,b):
        y0=patch.mean(1)
        strength=np.ptp(y0)
        if strength<5 or np.mean(patch<32)>.13:return
        # Opposite margins must lie outside the most intense part of the band.
        if min(y0[:3].mean(),y0[-3:].mean())-min(y0)<.22*strength:return
    nz=min(a.shape)//6
    _,peak,_,(s,t)=cv.minMaxLoc(cv.matchTemplate(a,b[nz:-nz,nz:-nz],cv.TM_CCOEFF_NORMED))
    if peak<.78:return
    ini=np.float32([[1,0,s-nz],[0,1,t-nz]])
    choices=[ini]
    try:
        c,M=cv.findTransformECC(b,a,ini.copy(),cv.MOTION_AFFINE,(3,32,1.e-5),None,3)
        if .79<M[0,0]<1.24 and .75<M[1,1]<1.34 and max(abs(M[1,0]),abs(M[0,1]))<.18:
            choices.append(M)
    except cv.error:pass
    best=None
    for matrix in choices:
        def warp(z):return cv.warpAffine(z,matrix,a.shape[::-1],flags=cv.INTER_LINEAR|cv.WARP_INVERSE_MAP)
        r=warp(a)
        mask=warp(np.ones(a.shape,np.float32))>.98
        mask[[0,-1]]=False;mask[:,[0,-1]]=False
        if mask.sum()<max(208,.52*a.size):continue
        def corr(u,v):return cc(u[mask],v[mask])
        signal=corr(r,b)
        if signal<.9:continue
        def detail(y,s):
            z=y-cv.GaussianBlur(y,(0,0),s)
            cap=max(1.,float(np.percentile(abs(z[mask]),88)))
            return np.clip(z,-cap,cap)
        x,y=detail(r,1.),detail(b,1.)
        u,v=detail(r,2.),detail(b,2.)
        fine=corr(x,y);medium=corr(u,v)
        if fine<.41 or medium<.57:continue
        shifted=[corr(u,np.roll(v,d,axis=j))for d in [-3,3]for j in [0,1]]
        texture=min(float(s[mask].std()) for s in (x,y))
        parts=[]
        for n,(start,end)in enumerate(((0,width),(width,2*width))):
            sl=np.s_[:,start:end]
            valid=mask[sl]
            if valid.sum()<80:continue
            if cc(u[sl][valid],v[sl][valid])>.75 and cc(x[sl][valid],y[sl][valid])>.52:parts.append(n)
        score=signal+fine+medium
        # Thin strips have little independent information. Do not allow
        # silhouettes or small isolated dots to pass solely by their shape.
        bright=mask&(r>np.median(r[mask]))&(b>np.median(b[mask]))
        background=cc(x[bright],y[bright])if bright.sum()>=70 else 0.
        ok=background>.25 and signal>.965 and fine>.76 and medium>.78 and medium-max(shifted)>.27 and texture>.85 and len(parts)==2
        rec=dict(accepted=bool(ok),signal=signal,fine=fine,detail=medium,shift=shifted,texture=texture,
                 sections=parts,strip_target_to_oriented_source=matrix.tolist(),view_size=list(a.shape[::-1]),
                 rotated=bool(transform),brighter_pixels=int(bright.sum()),background=background,method='lane texture',verified_pixels=int(mask.sum()))
        key=(ok,score)
        if best is None or key>best[0]:best=key,rec
    return best[1]if best else None

def within(item,scope,log=None):
    from scipy.signal import find_peaks
    x,y,r,t=item['box']
    h,w=item['raw'].shape
    if w<max(86,h*4.) or h<17:return []
    margin=max(2,round(.13*h))
    a=item['raw'][margin:-margin].astype(np.float32)
    if min(a.shape)<12:return []
    profile=(np.median(a)-a).mean(0)
    sig=cv.GaussianBlur(profile[None,:],(0,0),max(a.shape[0]*.06,1)).ravel()
    positions,data=find_peaks(sig,prominence=max(2.,.04*np.ptp(sig)),distance=max(6,int(a.shape[0]*.48)),width=1.2)
    if len(positions)>36:
        scope['peak_truncated']=scope.get('peak_truncated',0)+1
        positions=positions[np.argsort(-data['prominences'],kind='stable')[:36]]
    positions=sorted(int(i)for i in positions if sig[i]>4.)
    found=[]
    for i,s in enumerate(positions):
        for u in positions[i+1:]:
            if u-s<max(24,.85*h):continue
            if min(sig[u],sig[s])<.47*max(sig[u],sig[s]):continue
            width=min(max(round(h*.50),11),s,w-u,(u-s)//2)
            if width<9:continue
            if scope.get('comparisons',0)>=3500:
                scope['within_limit']=True;return found
            for transform in (False,True):
                scope['comparisons']=scope.get('comparisons',0)+1
                h0=local_strip(a,s,u,transform,width)
                if h0:
                    h0.update(labels=[item['label']]*2,
                              regions=[[x+j-width,y+margin,x+j+width,t-margin]for j in (s,u)])
                    if log is not None:log.append(h0)
                    if h0['accepted']:found.append(h0);break
    return found
