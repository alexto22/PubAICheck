"""Local copy-move search within a single bounded field or short blot.

The residual is measured independently of the broad background and, for
blots, of the intensity profile of the shared horizontal stripe.
"""
from PIL import Image
import numpy as np
import cv2 as cv
from multipanel import cc, iou, rgb


PROBES = 5400

def fields(gray,color):
    out=[]
    for mask in [gray<222,color>14,gray<245]:
        g=cv.morphologyEx(mask.astype('uint8'),cv.MORPH_CLOSE,np.ones((4,4),'uint8'))
        for contour in cv.findContours(g,cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)[0]:
            x,y,w,h=cv.boundingRect(contour)
            if min(w,h)<44 or max(w,h)>640 or max(w,h)>3*min(w,h):continue
            if cv.contourArea(contour)<.78*w*h:continue
            box=[x+4,y+4,x+w-4,y+h-4]
            if any(iou(box,r)>.8 for r in out):continue
            a=gray[y+4:y+h-4,x+4:x+w-4]
            if np.mean((a<5)|(a>248))>.61 or a.std()<6:continue
            out.append(box)
            if len(out)>=36:return out
    return out

def local(image,color,box,log):
    x,y,r,t=box
    gray=image[y:t,x:r].astype(np.float32)
    height,width=gray.shape
    if min(height,width)<17 or width<42:return
    a=gray-cv.GaussianBlur(gray,(0,0),1.)
    w,h=16,14
    step=5
    for top in range(1,height-h,step):
        for left in range(1,width-w,step):
            if log['probes']>=PROBES:
                log['limited']=True
                return
            u=a[top:top+h,left:left+w]
            if u.std()<1.7:continue
            lower=min(height-h,top+92)
            upper=max(0,top-12)
            start=max(0,left-92)
            stop=min(width-w,left+92)
            if stop<=start:continue
            sample=a[upper:lower+h,start:stop+w]
            m=cv.matchTemplate(sample,u,cv.TM_CCOEFF_NORMED)
            log['probes']+=1
            m[max(0,top-upper-h+2):top-upper+h-1,max(0,left-start-w+2):left-start+w-1]=-1
            _,peak,_,(s,p)=cv.minMaxLoc(m)
            if peak<.61:continue
            m[max(0,p-2):p+3,max(0,s-2):s+3]=-1
            alt=cv.minMaxLoc(m)[1]
            b,d=s+start,p+upper
            v=a[d:d+h,b:b+w]
            if v.shape!=u.shape:continue
            one=gray[top:top+h,left:left+w]
            two=gray[d:d+h,b:b+w]
            z=[round(cc(l,k),3)for l,k in zip(np.array_split(u,2),np.array_split(v,2))]
            z+=[round(cc(l,k),3)for l,k in zip(np.array_split(u,2,axis=1),np.array_split(v,2,axis=1))]
            regs=[[x+i,y+j,x+i+w,y+j+h] for i,j in ((left,top),(b,d))]
            level=min(float(np.mean((g>6)&(g<248)))for g in (one,two))
            bright=cc(one,two)
            item=dict(method='matching local detail within a field',
                      regions=regs,orientation='direct',fine=round(peak,4),halves=z,
                      next_best=round(alt,4),tone=round(bright,4),interior=round(level,3))
            log['above_floor']=log.get('above_floor',0)+1
            # Require residual similarity over an extended window and high contrast
            # in both directions. Small repeated characters in labels are not fields.
            j1,k1=max(0,min(3,top,d)),max(0,min(4,left,b))
            j2,k2=max(0,min(3,height-h-max(top,d))),max(0,min(4,width-w-max(left,b)))
            l1=a[top-j1:top+h+j2,left-k1:left+w+k2]
            l2=a[d-j1:d+h+j2,b-k1:b+w+k2]
            item['extended']=round(cc(l1,l2),4)
            item['mixed']=round(cc(np.diff(np.diff(u,axis=1),axis=0),np.diff(np.diff(v,axis=1),axis=0)),4)
            if min(z)<.28 or level<.56:continue
            if peak<.62 or bright<.23 or item["extended"]<.40:continue
            if peak-alt<.18:continue
            # Require texture in both dimensions. A repeating dash on a dashed
            # line or a panel boundary is concentrated on a few rows or columns.
            def focus(t):
                energy=t*t
                return float(max(np.max(energy.sum(i))/max(1.,float(energy.sum())) for i in (0,1)))
            item["concentration"]=round(max(focus(u),focus(v)),4)
            if item["concentration"]>.225 or item["mixed"]<.37:continue
            # A separate chroma signal can confirm an otherwise ambiguous
            # match. For monochrome material require stronger detail agreement.
            ca,cb=[color[j:n,i:m].astype(np.float32) for i,j,m,n in regs]
            item['color_detail']=round(cc(ca,cb),4)
            if np.std(ca)>6 and np.std(cb)>6:
                if item['color_detail']<.35 and peak<.86: continue
            elif peak<.84 or item['extended']<.70:continue
            yield item

def scan(names,hits,scope):
    for name in names:
        with Image.open(name)as im:
            a=rgb(im)
        gray=cv.cvtColor(a,cv.COLOR_RGB2GRAY)
        color=np.ptp(a,axis=2)

        objects=fields(gray,color)
        log=scope[name]=dict(objects=objects,probes=0,limited=False,proposals=[])
        pool=[]
        for box in sorted(objects,key=lambda b:(b[2]-b[0])*(b[3]-b[1])):
            pool.extend(local(gray,color,box,log))
            if log['limited']:break
        log['qualified']=len(pool)
        if pool:
            chosen=[]
            for h in sorted(pool,key=lambda v:v['fine']+.20*min(v['halves'])-.25*v['next_best']+.5*v['mixed']+.2*v['extended'],reverse=True):
                if any(min(iou(a,b) for a,b in zip(h['regions'],p['regions'][::order]))>.1 for p in chosen for order in (1,-1)):continue
                if len(chosen)>=3:
                    log["limited"]=True
                    break
                h.update(labels=[name,name],review_only=True,review_note='Verify both locations and check whether the repetition is expected.')
                chosen.append(h)
            hits.extend(chosen)
