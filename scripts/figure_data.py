"""Look for copied plotted data inside a single figure.

Keep plotted geometry separate from photographic texture. Legends, common axes,
and shared grids do not suffice. A match is a reason to verify the source data.
Derived pixel positions are not exact observations. Renderings and repeated
displays of the same measurements can also produce a valid match.
"""
from collections import Counter
from itertools import combinations
import cv2 as cv
import numpy as np
from scipy.signal import find_peaks
from scipy.ndimage import gaussian_filter1d
from multipanel import cc,iou


def smooth_lines(frame):
    # Locate horizontal traces by relative ink occupancy within a colour group.
    chroma=frame.max(2)-frame.min(2)
    counts=(chroma>24).sum(1)
    rows=find_peaks(counts,height=frame.shape[1]*.33,distance=12)[0]
    if len(rows)<2:return []
    hue=cv.cvtColor(frame,cv.COLOR_RGB2HSV)[:,:,0]
    out=[]
    for j,y in enumerate(rows[:65]):
        space=min(np.diff(rows[max(0,j-1):j+2]))
        d=min(36,max(6,round(space*.43)))
        loc=np.s_[max(0,y-d):y+d,:]
        c=chroma[loc]
        mask=c>20
        color=hue[loc].astype('int16')
        if not np.any(mask):continue
        center=np.bincount(color[mask]).argmax()
        diff=np.abs(color-center)
        keep=mask & (np.minimum(diff,180-diff)<10)
        n=keep.sum(axis=0)
        weight=keep*c
        delta=np.arange(c.shape[0])+max(0,y-d)-y
        shift=(weight*delta[:,None]).sum(0)/np.maximum(1.,weight.sum(0))
        # Omit long vertical peaks and unobserved portions, recording gaps.
        valid=(n>=2)&(n<d*.65)&(abs(shift)<d*.8)
        if valid.sum()<max(160,.62*len(valid)):continue
        # Interpolation serves only as support for the high pass filter. Test
        # observations where both trace centroids are independently visible.
        pos=np.interp(np.arange(len(shift)),np.flatnonzero(valid),shift[valid])
        a=np.clip(pos-gaussian_filter1d(pos,4),-1.4,1.4)
        b=np.clip(pos-gaussian_filter1d(pos,1.3),-1.1,1.1)
        if min(a[valid].std(),b[valid].std())<.09:continue
        out.append((int(y),d,pos,valid,a,b))
    return out


def curves(frame,key,parts,scope):
    output=[]
    for x,y,w,h,area in parts:
        if w<255 or h<56 or area>.46*w*h or area<1.5*w:continue
        series=smooth_lines(frame[y:y+h,x:x+w])
        for first,second in combinations(series,2):
            ya,da,u,p,a,b=first
            yb,db,v,q,c,d=second
            valid=p&q
            if valid.sum()<max(170,w*.52):continue
            scope['traces']+=1
            def sim(l,r):return cc(l[valid],r[valid])
            detail=sim(a,c);fine=sim(b,d)
            if detail<.82 or fine<.68:continue
            delta=(u-v)[valid]
            err=float(np.quantile(abs(delta-np.median(delta)),.80))
            if err>.45:continue
            shift=max(sim(a,np.roll(c,j))for j in (-8,-4,4,8))
            if detail-shift<.25:continue
            segments=[]
            for j,z in enumerate(np.array_split(np.flatnonzero(valid),6)):
                if min(a[z].std(),c[z].std())>.18 and cc(a[z],c[z])>.61:segments.append(j)
            if len(segments)<4:continue
            output.append(dict(method='repeated trace detail',labels=[key,key],
                regions=[[x,max(0,y+t-r),x+w,min(len(frame),y+t+r)]for t,r in ((ya,da),(yb,db))],
                detail=detail,fine=fine,shift=shift,segments=segments,columns=int(valid.sum()),
                residual_80_px=err,vertical_delta_px=float(yb-ya-np.median(delta)),
                check='Compare plotted data values, processing and reference traces.'))
    return output


def histograms(gray,key,scope):
    contours,_=cv.findContours((gray<180).astype('uint8'),cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)
    items=[]
    for c in contours:
        x,y,w,h=cv.boundingRect(c)
        if h>3 and w>5 and w<.06*gray.shape[1] and cv.contourArea(c)>.67*w*h:items.append((x,y,w,h))
        if len(items)>6000:
            scope['limits'].append('Over 6000 rectangular shapes');return []
    if len(items)<24:return []
    regs=[]
    for base,n in Counter((y+h)//4 for x,y,w,h in items).most_common(40):
        if n<8:break
        aligned=sorted(t for t in items if abs(t[1]+t[3]-base*4)<5)
        buf=[]
        for x,y,w,h in aligned+[(0,0,0,0)]:
            if buf:
                ox,oy,ow,oh=buf[-1]
                if not (.69*ow<w<ow*1.42 and .77*ow<x-ox<1.57*ow):
                    if len(buf)>=12 and len({t[3]for t in buf})>=6:
                        rect=[min(t[0]for t in buf),min(t[1]for t in buf),max(t[0]+t[2]for t in buf),max(t[1]+t[3]for t in buf)]
                        if not any(iou(rect,r)>.8 for r,z in regs):regs.append((rect,buf))
                    buf=[]
            buf.append((x,y,w,h))
    output=[]
    for (r,z),(s,k)in combinations(regs,2):
        if iou(r,s)>.02 or abs(len(z)-len(k))>2:continue
        n=min(len(z),len(k));scope['histograms']+=1
        for i in range(len(z)-n+1):
            for j in range(len(k)-n+1):
                a,b=[np.float64([t[3]for t in trial])for trial in (z[i:i+n],k[j:j+n])]
                # A shared extreme bar does not imply identical frequencies.
                # Exclude the top fifth and compare irregular steps independently.
                mid=(a<=np.quantile(a,.8)) & (b<=np.quantile(b,.8))
                if mid.sum()<9 or min(a[mid].std(),b[mid].std())<1.75:continue
                p=cc(a[mid],b[mid])
                if p<.92:continue
                gain=float(np.dot(a,b)/np.dot(b,b))
                if not .4<gain<2.5:continue
                error=np.abs(a-gain*b)
                if np.max(error)>2.75 or np.median(error)>.92:continue
                diff=np.diff(np.log(a));peer=np.diff(np.log(b))
                fine=cc(diff,peer)
                shifted=max(cc(a[mid],np.roll(b[mid],z1))for z1 in (-1,1))
                if fine<.96 or p-shifted<.18:continue
                output.append(dict(method='matching bar heights',labels=[key,key],regions=[r,s],fine=fine,
                    detail=p,shift=shifted,heights_pixels=[a.tolist(),b.tolist()],scale=gain,
                    median_error_px=float(np.median(error)),common_bars=n,omitted_bars=[len(z)-n,len(k)-n]))
    return output


def markers(img,key,scope):
    # Small coloured disks in a repeated coordinate system. Compare *colour
    # content* independently of locations, which often correspond by design.
    mono=img.min(2)
    m=((img.max(2)-mono>55)&(mono<200)).astype('uint8')
    n,_,stats,centres=cv.connectedComponentsWithStats(m)
    if n<42:return []
    x,y,w,h,count=stats.T
    ids=np.flatnonzero((w>6)&(count>36)&(h>.55*w)&(h<1.7*w)&(count>.5*w*h)&(w<42))
    if len(ids)>960:
        scope['limits'].append('Over 960 candidate markers');return []
    if len(ids)<42:return []
    pts=np.float32(centres[ids])
    col=img[pts[:,1].astype(int),pts[:,0].astype(int)].astype('int16')
    dx=pts[None,:,0]-pts[:,None,0];dy=pts[None,:,1]-pts[:,None,1]
    good=((abs(dx)<.12*img.shape[1])&(dy>.2*img.shape[0]))|((abs(dy)<.12*img.shape[0])&(dx>.2*img.shape[1]))
    coarse=Counter(zip(np.rint(dx[good]/20).astype(int).tolist(),np.rint(dy[good]/20).astype(int).tolist()))
    out=[]
    for (j,k),n in coarse.most_common(12):
        if n<16:break
        q=good&(abs(dx-j*20)<40)&(abs(dy-k*20)<40)
        inds=np.transpose(np.where(q))
        a,b=inds.T
        M,inside=cv.estimateAffinePartial2D(pts[a],pts[b],method=cv.RANSAC,ransacReprojThreshold=3)
        if M is None or inside.sum()<20:continue
        p,q=inds[inside.flatten()>0].T
        if min(len(set(p)),len(set(q)))<.96*len(p):continue
        if min(np.ptp(pts[p],axis=0))<84:continue
        same=abs(col[p]-col[q]).max(1)<22
        colours=np.uint8(col[p]//48)
        freqs=Counter([tuple(v)for v in colours.tolist()])
        if len(freqs)<3 or max(freqs.values())>.76*len(p):continue
        # A shifted label assignment is an internal check against common legend colours.
        shift=max(float(np.mean(abs(col[p]-np.roll(col[q],z,axis=0)).max(1)<22))for z in (1,-1,2,-2))
        regions=[np.r_[pts[z].min(0),pts[z].max(0)].round().astype(int).tolist()for z in (p,q)]
        if iou(*regions)>.04:continue
        scope['marker_grids']+=1
        if np.mean(same)<.94 or np.mean(same)-shift<.25:
            scope['different_values'].append(dict(source=key,regions=regions,positions=len(p),same_colour=int(same.sum())))
            continue
        if any(iou(r['regions'][0],regions[0])>.6 and iou(r['regions'][1],regions[1])>.6 for r in out):continue
        out.append(dict(method='matching colours at registered sites',labels=[key,key],regions=regions,
                        fine=float(same.mean()),shift=shift,total=len(p),matches=int(same.sum()),
                        registration=M.tolist(),paired_centres=[pts[z].round(1).tolist()for z in (p,q)]))
    return out


def extract(frame,key,scope):
    if min(frame.shape[:2])<130:return []
    cv.setRNGSeed(382)
    hi=frame.max(2)
    mask=((hi-frame.min(2)>24)&(frame.min(2)<208)).astype('uint8')
    # Isolate candidate graph regions. Dense tissue and fields of continuous
    # colour are unsuitable for this procedure.
    if mask.mean()>.39:return []
    _,_,stats,_=cv.connectedComponentsWithStats(cv.morphologyEx(mask,cv.MORPH_CLOSE,np.ones((3,10),np.uint8)))
    parts=[tuple(map(int,x))for x in stats[1:][stats[1:,2]>=255]]
    return [*histograms(hi,key,scope),*curves(frame,key,parts,scope),*markers(frame,key,scope)]

def empty():
    return dict(traces=0,histograms=0,marker_grids=0,different_values=[],limits=[])
