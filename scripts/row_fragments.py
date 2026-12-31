"""Find portions of a gel strip, including two lanes inside a single detected row.

Generate local alignments without first requiring two separately segmented bands.
Use fine texture along the lane axis, not the darkness profile alone.
"""
import cv2 as cv
import numpy as np
from PIL import Image

from multipanel import cc, iou, rgb

METHOD = 'repeated detail within a gel row'
MAX_BOXES = 65
MAX_PROBES = 8000
MAX_REVIEW = 8


def boxes(gray, chroma):
    # Rectangular panel interiors and long, low-saturation blot backgrounds.
    found = []
    for level in (248, 225, 192):
        mask = ((gray < level) & (chroma < 25)).astype(np.uint8)
        solid = cv.morphologyEx(mask, cv.MORPH_OPEN, np.ones((3,5), 'uint8'))
        for plane in (mask,solid):
            contours, _ = cv.findContours(plane,cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)
            for c in contours:
                x,y,w,h = cv.boundingRect(c)
                if not (13 <= h <= 210 and 40 <= w <= 1400 and .68 <= w/h <= 36):
                    continue
                if cv.contourArea(c) < .77*(h-1)*(w-1):
                    continue
                b = [x+2,y+2,x+w-2,y+h-2]
                if any(iou(b,p)>.8 for p in found):
                    continue
                a = gray[y+2:y+h-2,x+2:x+w-2]
                if np.mean(chroma[y+2:y+h-2,x+2:x+w-2]>32)>.05:
                    continue
                if np.std(a)<5 or np.ptp(a.mean(axis=1))<7:
                    continue
                if np.mean((a>248)|(a<6))>.68:
                    continue
                found.append(b)
                if len(found)>MAX_BOXES:
                    return found
    return found


def details(a):
    f = a.astype(np.float32)
    return cv.GaussianBlur(f,(0,0),.58)-cv.GaussianBlur(f,(0,0),2.1)


def profile(a, b):
    # Reject horizontally uniform edges. Changes in x must agree in both images.
    u,v = details(a), details(b)
    x,y = np.diff(u,axis=1),np.diff(v,axis=1)
    slope=cc(x,y)
    texture=cc(u-u.mean(axis=1,keepdims=True), v-v.mean(axis=1,keepdims=True))
    shifted=max(cc(u,np.roll(v,i,axis=1)) for i in (-4,4))
    halved=[round(cc(x[:,sl],y[:,sl]),4) for sl in (slice(None,x.shape[1]//2),slice(x.shape[1]//2,None))]
    high=[a-cv.GaussianBlur(a,(3,3),.70),b-cv.GaussianBlur(b,(3,3),.70)]
    curvature=cc(np.diff(a,2,axis=1),np.diff(b,2,axis=1))
    # Genuine copies often agree in a faint background as well as the dark band.
    mask=(a>np.median(a))&(b>np.median(b))
    bg=cc(high[0][mask],high[1][mask]) if mask.sum()>=55 else 0
    return dict(curvature=round(curvature,4),micro=round(cc(*high),4),bg=round(bg,4),signal=round(cc(a,b),4),fine=round(cc(u,v),4),slope=round(slope,4),
                texture=round(texture,4),shifted=round(shifted,4),halves=halved,
                spread=round(min(float(np.std(x)),float(np.std(y))),4))


def within(gray, box, log):
    x,y,r,t=box
    a=gray[y:t,x:r].astype(np.float32)
    h,w=a.shape
    edge=max(2, min(8, round(h*.12)))
    if w<36 or h<16:return
    # A generous margin in y lets vertically displaced lanes align.
    band=details(a)
    curvature=np.diff(a,2,axis=1)
    for width in (24, 18, 36):
        if width*2>w:continue
        for i in range(0,w-2*width+1,max(4,width//4)):
            if log['probes']>=MAX_PROBES:
                log['limited']=True
                return
            f=a[edge:-edge,i:i+width]
            if f.std()<6 or np.ptp(f.mean(1))<12:continue
            if (f<5).mean()>.40 or (f>248).mean()>.52:continue
            # Align the texture and edge changes, instead of the broad black profiles.
            for flip in (False,True):
                u=f[:,::-1] if flip else f
                def response(layer,size):
                    lo=i+width
                    f0=layer[edge:-edge,i:i+size]
                    b0=layer[:,lo:min(layer.shape[1],lo+size+155)]
                    return cv.matchTemplate(b0, f0[:,::-1] if flip else f0, cv.TM_CCOEFF_NORMED)
                q=response(curvature,width-2)
                g=response(band,width)
                log['probes']+=1
                # Weight local structure more when coarse JPEG blocks dominate.
                weighted=.30*q+.70*g
                _,peak,_,(dx,dy)=cv.minMaxLoc(weighted)
                weighted[:,max(0,dx-7):dx+8]=-1
                contrast=peak-max(.0,cv.minMaxLoc(weighted)[1])
                if peak<.55:continue
                j=i+width+dx
                v=a[dy:dy+len(u),j:j+width]
                if cc(u,v)<.925:continue
                z=profile(u,v)
                z['specificity']=round(contrast,4)
                flags=[]
                if not (z['texture']>.73 and z['slope']>.63 and z['fine']>.82 and min(z['halves'])>.38):
                    flags.append('insufficient distributed detail')
                if z['fine']-z['shifted']<.1:flags.append('nearby offset')
                regions=[[x+i,y+edge,x+i+width,t-edge],[x+j,y+dy,x+j+width,y+dy+len(u)]]
                ori='horizontal' if flip else 'direct'
                if min(float(np.mean((u>6)&(u<246))),float(np.mean((v>6)&(v<246))))<.63:
                    flags.append('clipping')
                # Require either independent texture in the brighter surroundings,
                # or highly similar curvature over multiple parts of an entire lane.
                if not ((z['micro']>.85 and z['bg']>.24 and z['signal']>.974) or
                        (z['curvature']>.63 and z['micro']>.70 and z['texture']>.80 and z['signal']>.95)):
                    if not(z['texture']>.84 and z['signal']>.985 and z['micro']>.9 and z['curvature']>.36):
                        flags.append('fine confirmation')
                # Test independent y-bands for localized evidence. A shared mean
                # stripe or vertically streaked interior is insufficient.
                def residual(f):
                    c=details(f)
                    return c-c.mean(axis=0,keepdims=True)-c.mean(axis=1,keepdims=True)+c.mean()
                left,right=map(residual,(u,v))
                tiles=[cc(k,g) for k,g in zip(np.array_split(left,3),np.array_split(right,3))]
                z['residual']=round(cc(left,right),4)
                z['tiles']=[round(n,4)for n in tiles]
                z['column_variance']=round(float(np.std(u.mean(0))),4)
                z['extent']=round(float(np.ptp(u.mean(1))),4)
                if z['residual']<.72 or sorted(tiles)[1]<.62:
                    flags.append('limited texture')
                # Strong detail across three independent vertical sections can
                # corroborate a band even when JPEG quantization blurs its edges.
                if (not flip and z['signal']>.985 and z['fine']>.94 and min(tiles)>.82
                        and z['micro']>.74 and z['curvature']>.30):
                    flags=[a for a in flags if a not in ('insufficient distributed detail','fine confirmation')]
                if flags:
                    for key in flags:log['reject'][key]=log['reject'].get(key,0)+1
                    if len(log['sample'])<24:
                        log['sample'].append(dict(regions=regions,orientation=ori,reason=flags,**z))
                    continue
                yield dict(method=METHOD,regions=regions,orientation=ori,**z)


def scan(names,hits,scope):
    for name in names:
        with Image.open(name) as im:
            a=rgb(im)
        gray=cv.cvtColor(a,cv.COLOR_RGB2GRAY)
        rects=boxes(gray,np.ptp(a,axis=2))
        log=scope[name]=dict(boxes=rects[:MAX_BOXES],probes=0,limited=len(rects)>MAX_BOXES,reject={},sample=[],added=0,alternatives=[])
        pool=[]
        for rect in log['boxes']:
            pool.extend(within(gray,rect,log))
            if log['probes']>=MAX_PROBES:break
        selected=[]
        # Merge overlapping probes agreeing on the same displacement and row.
        bins={}
        for z in pool:
            p,q=z['regions']
            d=q[0]-p[0] if z['orientation']=='direct' else q[0]+p[2]
            bins.setdefault((p[1],p[3],d,q[1],z['orientation']),[]).append(z)
        potentials=[]
        for group in bins.values():
            for z in group:
                p,q=z['regions']
                cluster=[h for h in group if iou(p,h['regions'][0])>.18]
                limits=[min(h['regions'][0][0] for h in cluster),max(h['regions'][0][2] for h in cluster)]
                extent=limits[1]-limits[0]
                z['support']=len(cluster)
                z['support_regions']=[[min(h['regions'][i][0]for h in cluster),b[1],
                                       max(h['regions'][i][2]for h in cluster),b[3]]for i,b in enumerate(z['regions'])]
                z['width']=extent
                if len(cluster)<2 and z['signal']<.995:continue
                if z['orientation']=='horizontal' and (z['micro']<.9 or z['signal']<.99):continue
                if min(z['tiles'])<.71:continue
                if z['support']<3 and z['specificity']<.15 and min(z['tiles'])<.84: continue
                if p[3]-p[1]<17:continue
                potentials.append(z)
        def priority(z):
            return 2*min(z['tiles'])+z['residual']+z['signal']+.04*min(5,z['support'])+.35*z['specificity']+.003*min(z['width'],36)
        for z in sorted(potentials,key=priority,reverse=True):
            if any(abs(z['regions'][0][1]-h['regions'][0][1])<8 and z['orientation']==h['orientation'] for h in selected):
                if len(log['alternatives'])<16:
                    log['alternatives'].append(dict(regions=z['regions'],orientation=z['orientation'],fine=z['fine'],reason='another alignment shown in row'))
                log['collapsed']=log.get('collapsed',0)+1
                continue
            if any(min(iou(a,b) for a,b in zip(z['regions'],h['regions']))>.13 for h in selected):
                continue
            if len(selected)>=MAX_REVIEW:
                log['limited']=True
                break
            z.update(labels=[name,name],review_only=True,
                     review_note='Check the two lane positions and whether the same control was shown twice.')
            selected.append(z)
        log.update(qualified=len(pool),passed=len(potentials),added=0,flat_artwork=[])
        for z in selected:
            # Use only contiguous overlapping windows agreeing on one motion.
            a,b=z['support_regions']
            if a[2]<=b[0]:
                z['peak_regions']=z['regions']
                z['regions']=z['support_regions']

            # Keep alignments in very low-palette artwork available to reviewers.
            # Exact geometry alone cannot distinguish repeated drawing symbols.
            tones=[int(np.unique(gray[y:t,x:r]).size)for x,y,r,t in z['regions']]
            if max(tones)<=4:
                log['flat_artwork'].append(dict(**z,levels=tones,
                    reason='Four or fewer gray levels on both sides. Check for schematic symbols or thresholded data.'))
            else:
                hits.append(z)
                log['added']+=1
