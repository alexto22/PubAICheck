"""Compare stained lane runs, including rescaled gels and isolated loading strips."""
from itertools import combinations
import cv2 as cv
import numpy as np
from PIL import Image
from multipanel import rgb,iou,cc
from row_fragments import boxes

def blocks(gray,color):
    out=[]
    for b in boxes(gray,color):
        x,y,r,t=b
        if not (75<=t-y<=280 and 60<=r-x<=450 and .42<(r-x)/(t-y)<2.3):continue
        a=gray[y:t,x:r]
        if (a<115).mean()<.07 or (a>165).mean()<.25:continue
        if np.std(a.mean(axis=0))<14:continue
        out.append(b)
    return out

def strips(gray,chroma):
    done=[]
    for threshold in (165,222):
        mask=((gray<threshold)&(chroma<30)).astype('uint8')
        for c in cv.findContours(mask,cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)[0]:
            x,y,w,h=cv.boundingRect(c)
            if w<42 or not 12<=h<=52 or w<2.25*h or w>13*h:continue
            if cv.contourArea(c)<.91*(w-1)*(h-1):continue
            p=[x+3,y+3,x+w-3,y+h-3]
            if any(iou(p,b)>.6 for b in done):continue
            values=gray[y+3:y+h-3,x+3:x+w-3]
            if (values>227).mean()<.45:continue
            done.append(p)
            dark=(values<162).astype('uint8')
            lanes=[]
            for d in cv.findContours(dark,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
                i,j,u,v=cv.boundingRect(d)
                if 13<=u<=95 and 2<=v<=15 and u>=v*2.6:
                    lanes.append([x+3+max(i-2,0),y+3,x+3+min(i+u+2,w-6),y+h-3])
            if 2<=len(lanes)<=12:
                for k,b in enumerate(sorted(lanes)):yield b,k,len(lanes),p

def isolated(gray,chroma):
    seen=[]
    for threshold in (193,143):
        mask=((gray<threshold)&(chroma<30)).astype('uint8')
        for part in cv.findContours(mask,cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)[0]:
            x,y,w,h=cv.boundingRect(part)
            if not (10<=w<=58 and 2.6*w<h<7*w and 38<=h<=225):continue
            if not .39<cv.contourArea(part)/(w*h)<.95:continue
            b=[max(0,x-2),max(0,y-2),min(gray.shape[1],x+w+2),min(gray.shape[0],y+h+2)]
            if any(iou(b,z)>.54 for z in seen):continue
            if np.std(gray[y:y+h,x:x+w])<22:continue
            seen.append(b)
            if len(seen)>=40:break
    return seen

def norm(a,w=48,h=96):
    z=cv.resize(a.astype(np.float32),(w,h))
    return z,cv.GaussianBlur(z,(0,0),.9)-cv.GaussianBlur(z,(0,0),3.2)

def crop(a,b):
    x,y,r,t=b
    return a[y:t,x:r]

def fit(u,v,flip=False):
    if flip:u=u[:,::-1]
    x,f=norm(u);y,g=norm(v)
    _,_,_,(i,j)=cv.minMaxLoc(cv.matchTemplate(g,f[9:-9,5:-5],cv.TM_CCOEFF_NORMED))
    gx=g[j:j+78,i:i+38]
    ux=f[9:-9,5:-5]
    dx,dy=i-5,j-9
    by=y[j:j+78,i:i+38]
    ax=x[9:-9,5:-5]
    parts=[round(cc(a,b),3) for a,b in zip(np.array_split(ux,3),np.array_split(gx,3))]
    diff=[round(cc(np.diff(ux,axis=k),np.diff(gx,axis=k)),3)for k in (0,1)]
    return dict(tone=round(cc(ax,by),4),fine=round(cc(ux,gx),4),parts=parts,shift=[dx,dy],
                slopes=diff,orientation='horizontal' if flip else 'direct')

def ladder(a,b,gray):
    def lane_windows(box):
        x,y,r,t=box
        profile=(255-gray[y+5:t-5,x:r]).mean(0).astype(np.float32)
        # Use the intervening light gaps to infer the lane pitch, including
        # a lightly stained or empty lane. Optional outer borders are ignored.
        # Estimate spacing from the dominant frequencies rather than counting
        # darkness peaks inside a lane. Adjacent peaks may form one lane.
        freq=np.abs(np.fft.rfft(profile-profile.mean()))/len(profile)
        valid=[n for n in range(2,min(11,len(freq))) if 18<=(r-x)/n<=76]
        if not valid:return
        guesses=[i for i in sorted(valid,key=lambda i:-freq[i])[:2] if freq[i]>=max(8,.75*max(freq[k]for k in valid))]
        for count in sorted(guesses):
            if count>10:continue
            pitch=(r-x)/count
            for start in range(count-1):
                for margin in (0,.10):
                    span=[int(x+(start+margin)*pitch),y+4,int(x+(start+2-margin)*pitch),t-4]
                    yield span
    aa=list(lane_windows(a));bb=list(lane_windows(b))
    if len(aa)*len(bb)>900:return
    for p in aa:
        for q in bb:
            if not .55<(p[2]-p[0])/(q[2]-q[0])<1.86:continue
            u=crop(gray,p);v=crop(gray,q)
            for flip in (False,True):
                info=fit(u,v,flip)
                if info['tone']>.63 and info['fine']>.38:
                    yield dict(method='rescaled adjacent gel lanes',regions=[p,q],**info)

def scan(names,hits,scope):
    for name in names:
        with Image.open(name)as im:a=rgb(im)
        gray=cv.cvtColor(a,cv.COLOR_RGB2GRAY)
        chroma=np.ptp(a,axis=2)
        frames=blocks(gray,chroma);short=list(strips(gray,chroma));long=isolated(gray,chroma)
        log=scope[name]=dict(frames=frames,short=short,long=long,limited=False,proposals=[])
        pool=[]
        for i,(a,b) in enumerate(combinations(frames,2)):
            if i>=24:log['limited']=True;break
            if iou(a,b)>.02:continue
            for h in ladder(a,b,gray):
                log['proposals'].append(h)
                if h['fine']>.63 and h['tone']>.81 and sum(h['slopes'])>1. and min(h['parts'])>.22:pool.append(h)
        for i,(p,q) in enumerate(combinations(long,2)):
            if i>=190:log['limited']=True;break
            if abs(p[3]-q[3])>11 or not .79<(p[3]-p[1])/(q[3]-q[1])<1.25:continue
            if iou(p,q)>.05:continue
            h=dict(method='reflected single gel lane',regions=[p,q],**fit(crop(gray,p),crop(gray,q),True))
            log['proposals'].append(h)
            if h['fine']>.90 and h['tone']>.96 and min(h['parts'])>.79 and min(h['slopes'])>.65:pool.append(h)
        for i,((p,k,m,a),(q,l,n,b)) in enumerate(combinations(short,2)):
            if i>=400:log['limited']=True;break
            if a==b or k!=l or m!=n or abs((p[2]-p[0])-(q[2]-q[0]))>5:continue
            x=crop(gray,p).astype(np.float32);y=crop(gray,q).astype(np.float32)
            d=min(len(x),len(y))//2
            if d<3:continue
            px=cv.copyMakeBorder(x,3,3,3,3,cv.BORDER_CONSTANT,value=255)
            py=cv.copyMakeBorder(y,3,3,3,3,cv.BORDER_CONSTANT,value=255)
            u=px[len(px)//2-d:len(px)//2+d,4:-4]
            if u.shape[1]>py.shape[1]:continue
            _,tone,_,(left,top)=cv.minMaxLoc(cv.matchTemplate(py,u,cv.TM_CCOEFF_NORMED))
            v=py[top:top+len(u),left:left+u.shape[1]]
            fine=cc(np.diff(u,axis=1),np.diff(v,axis=1))
            halves=[cc(l,r)for l,r in zip(np.array_split(np.diff(u,axis=1),2,axis=1),np.array_split(np.diff(v,axis=1),2,axis=1))]
            h=dict(method='isolated strip detail',regions=[p,q],orientation='direct',fine=round(fine,4),tone=round(tone,4),halves=halves)
            log['proposals'].append(h)
            if tone>.88 and fine>.75 and min(halves)>.55:pool.append(h)
        keep=[]
        for h in sorted(pool,key=lambda h:h['fine']+h['tone'],reverse=True):
            if any(min(iou(p,q)for p,q in zip(h['regions'],r['regions']))>.21 for r in keep):continue
            if len(keep)>=7:log['limited']=True;break
            h.update(labels=[name,name],review_only=True,review_note='Compare the original lane edges and the sample labels. The same loading control may be expected.')
            keep.append(h)
        log["proposed"]=len(log["proposals"])
        log["proposals"]=log["proposals"][:8]
        hits.extend(keep)
