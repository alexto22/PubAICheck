"""Search neutral grayscale strips for matches of *band detail*.

Rectangles and approximate silhouettes are proposals only. Preserve coordinates
and an independent translation check. Similar bands or a repeated loading
control can be legitimate. Never infer a label or an experiment from this score.
"""
import numpy as np
import cv2 as cv
from multipanel import cc, iou

W,H=220,48
MAX_STRIPS=90
MAX_REGISTRATIONS=500

def collect(img):
    gray=img.max(2)
    spread=gray-img.min(2)
    shapes=[]
    # Both enclosing rules and gutter separated patches. Keep narrow strips,
    # which are commonly dropped by filters intended for microscopy.
    for level in (244,205):
        mono=((gray<level)&(spread<23)).astype('uint8')
        for mode in (0,1):
            if mode:mask=cv.morphologyEx(mono,cv.MORPH_OPEN,np.ones((5,min(19,max(5,len(img)//100))),np.uint8))
            else:mask=cv.morphologyEx(mono,cv.MORPH_CLOSE,np.ones((3,3),np.uint8))
            contours,_=cv.findContours(mask,cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)
            for c in contours:
                x,y,w,h=cv.boundingRect(c)
                if h<11 or w<58 or not 1.7<w/h<27 or cv.contourArea(c)<.7*w*h:continue
                box=(x,y,x+w,y+h)
                if any(iou(box,r)>.7 for r in shapes):continue
                rect=cv.resize(gray[y:y+h,x:x+w],(W,H))
                ins=rect[6:-6,10:-10]
                if cv.resize(spread[y:y+h,x:x+w],(W,H))[6:-6,10:-10].mean()>10:continue
                if ins.std()<2.5 or np.mean(ins>250)>.68:continue
                # Reject high-occupancy flat fills. A soft density scale allows
                # compressed scans as well as faint strips and stained bands.
                hist=np.bincount(ins.ravel(),minlength=256)
                if hist.max()>.58*ins.size or np.count_nonzero(hist)<12:continue
                shapes.append(box)
                if len(shapes)>MAX_STRIPS*2:break
    # A standalone letter, single band, or diagram often has an elongated
    # outline. Require a stack of independently separated strips.
    def other(v):
        x,y,r,b=v
        for l,t,z,h in shapes:
            if max(y,t)<min(h,b):continue
            if min(abs(t-b),abs(y-h))>1.55*(b-y):continue
            if not .6<(h-t)/(b-y)<1.65:continue
            if max(abs(l-x),abs(z-r))<.09*(r-x):return True
        return False
    return sorted([v for v in shapes if other(v)],key=lambda v:(v[1],v[0])),gray

def extract(img,key,scope):
    shapes,gray=collect(img)
    scope['strips'][key]=shapes[:MAX_STRIPS]
    if len(shapes)>MAX_STRIPS:scope['omitted_strips']+=len(shapes)-MAX_STRIPS
    output=[]
    for box in shapes[:MAX_STRIPS]:
        x,y,r,b=box
        for i,(l,z)in enumerate([(x,r)]+([(x,(x+r)//2),((x+r)//2,r)] if r-x>=max(130,5*(b-y))else [])):
            a=cv.resize(gray[y:b,l:z].astype('float32'),(W,H),interpolation=cv.INTER_LINEAR)[6:-6,6:-6]
            if a.std()<2.4 or a.mean()<20:continue
            sample=cv.resize(a,(34,10),interpolation=cv.INTER_AREA)
            output.append(dict(label=key,box=(l,y,z,b),parent=box,view=a,thumb=sample,partial=bool(i),ratio=(z-l)/(b-y)))
    return output

def propose(strips,scope):
    # Rank tiny strip previews in batches. Share a single registration budget.
    if len(strips)<2:return []
    def normalize(z):
        z=z.reshape(len(z),-1)
        z=z-z.mean(1,keepdims=True)
        return z/np.maximum(np.linalg.norm(z,axis=1,keepdims=True),1.e-4)
    small=np.stack([x['thumb']for x in strips])
    rows=[]
    anchors=normalize(small[:,2:-2,2:-2])
    for flip in (0,1):
        search=small if not flip else small[:,:,::-1]
        # Allow an offset in either axis for different crops.
        for start in range(0,len(small),256):
            batch=anchors[start:start+256]
            best=np.zeros((len(batch),len(small)),np.float32)
            for y in (0,1,2,3,4):
                for x in (1,2,3):
                    col=normalize(search[:,y:y+6,x:x+30])
                    np.maximum(best,batch@col.T,out=best)
            ii,jj=np.where(best>.62)
            for a,b in zip(ii.tolist(),jj.tolist()):
                i=a+start;j=b
                if i>=j:continue
                u,v=strips[i],strips[j]
                if u['label']==v['label']and iou(u['parent'],v['parent'])>.02:continue
                if not .52<u['ratio']/v['ratio']<1.92:continue
                rows.append((float(best[a,b]),i,j,flip))
    scope.update(strip_proposals=len(rows),unverified_strips=max(0,len(rows)-MAX_REGISTRATIONS))
    return sorted(rows,reverse=True)[:MAX_REGISTRATIONS]

def warp(a,b):
    init=cv.matchTemplate(a,b[4:-4,12:-12],cv.TM_CCOEFF_NORMED)
    _,peak,_,(i,j)=cv.minMaxLoc(init)
    if peak<.53:return
    T=np.float32([[1,0,i-12],[0,1,j-4]])
    try:
        score,T=cv.findTransformECC(b,a,T.copy(),cv.MOTION_AFFINE,(cv.TERM_CRITERIA_EPS|cv.TERM_CRITERIA_COUNT,42,1e-5),None,5)
    except cv.error:return
    if not .74<T[0,0]<1.3 or not .59<T[1,1]<1.56 or abs(T[1,0])>.11 or abs(T[0,1])>.5:return
    def d(f):return cv.warpAffine(f,T,(b.shape[1],b.shape[0]),flags=cv.INTER_LINEAR|cv.WARP_INVERSE_MAP)
    x=d(a)
    mask=d(np.ones(a.shape,np.float32))>.99
    mask[:3]=mask[-3:]=False;mask[:,:8]=mask[:,-8:]=False
    if mask.sum()<a.size*.47:return
    signal=cc(x[mask],b[mask])
    if signal<.84:return
    def details(s,q):
        diff=q-cv.GaussianBlur(q,(0,0),s)
        height=max(float(np.percentile(abs(diff[mask]),80)),.5)
        return np.clip(diff,-height,height)
    def sim(u,v):return cc(u[mask],v[mask])
    fx,fy=details(1.8,x),details(1.8,b)
    dx,dy=details(4.,x),details(4.,b)
    fine=sim(fx,fy);detail=sim(dx,dy)
    if fine<.33 or detail<.45:return
    contrast=min(float(u[mask].std())for u in (fx,fy))
    shifts=[sim(dx,np.roll(dy,s,axis=j))for s,j in ((5,0),(-5,0),(-10,1),(10,1))]
    sections=[]
    for i in range(0,6):
        sl=np.s_[:,i*34:(i+1)*34]
        valid=mask[sl]
        if valid.sum()<364:continue
        if min(t[sl][valid].std()for t in [dx,dy])<.45:continue
        if cc(dx[sl][valid],dy[sl][valid])>.6 and cc(fx[sl][valid],fy[sl][valid])>.42:sections.append(i)
    # Multiple separated details support the correspondence even when the strip
    # is reversed. Require agreement beyond the broad shape of the bands.
    ok=bool(signal>=.98 and fine>=.65 and detail>=.65 and detail-max(shifts)>.2
           and contrast>=.35 and len(sections)>=3 and sections[-1]-sections[0]>=3)
    return dict(signal=signal,detail=detail,fine=fine,texture=contrast,shift=shifts,sections=sections,
                accepted=ok,strip_target_to_oriented_source=T.tolist(),view_size=[208,36])

def match(strips,scope,log=None):
    results=[]
    for rank,i,j,flip in propose(strips,scope):
        s,t=strips[i],strips[j]
        a=s['view'];b=t['view']
        hit=warp(a[:,::-1]if flip else a,b)
        if not hit:continue
        hit.update(labels=[s['label'],t['label']],regions=[s['box'],t['box']],
                   flipped=bool(flip),partial=[s['partial'],t['partial']],threshold_rank=rank,method='band texture')
        if log is not None:log.append(hit)
        if hit['accepted']:results.append(hit)
    return results

def empty():
    return dict(strips={},omitted_strips=0,strip_proposals=0,unverified_strips=0)
