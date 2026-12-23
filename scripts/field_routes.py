"""Independent panel and strip proposals using geometry and interior detail.

Use a separate bounded path so that a hash near miss or a crowded first
figure cannot remove the original proposals. Keep coordinates in source pixels.
"""
from collections import Counter
from itertools import islice

import cv2 as cv
import numpy as np

from discovery import round_robin
from field_detail import View, orientations, verify, SIDE
from multipanel import iou, cc

PER_IMAGE = 32
TOTAL = 192
VERIFY = 160
ALIGN = 32


def empty():
    return dict(per_image_per_kind=PER_IMAGE, per_kind=TOTAL,
                check_limit=VERIFY, alignment_limit=ALIGN, proposed=Counter(),
                omitted=Counter(), attempts=Counter(), outcomes=Counter(), log=[])


def boxes(rgb):
    """Look for enclosed panels separated by light gutters, including dark panels."""
    gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
    h,w = gray.shape
    ink = cv.inRange(gray,0,237)
    kernel = np.ones((3,3),np.uint8)
    contours,_ = cv.findContours(cv.morphologyEx(ink,cv.MORPH_CLOSE,kernel),
                                  cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)
    for c in contours:
        x,y,a,b = cv.boundingRect(c)
        if min(a,b) < 16 or cv.contourArea(c) < .55*a*b:
            continue
        if min(a,b) >= 40 and max(a,b) <= 3.2*min(a,b):
            yield "panel",(x,y,x+a,y+b)
        if a >= 48 and b >= 18 and 1.5 <= a/b <= 10:
            yield "band",(x,y,x+a,y+b)
    # Local contrast contours also locate isolated lanes on a common background.
    shadow = cv.subtract(cv.blur(gray,(37,37)),cv.GaussianBlur(gray,(3,3),.8))
    contours,_ = cv.findContours(cv.inRange(shadow,28,255),cv.RETR_EXTERNAL,
                                  cv.CHAIN_APPROX_SIMPLE)
    for c in contours:
        x,y,a,b = cv.boundingRect(c)
        if min(a,b)<6 or max(a,b)<14 or max(a,b)>8*min(a,b):
            continue
        if cv.contourArea(c)<.4*a*b:
            continue
        dx,dy = max(3,a//4),max(4,b//3)
        if dx<=x and dy<=y and x+a+dx<=w and y+b+dy<=h:
            yield "band",(x-dx,y-dy,x+a+dx,y+b+dy)


def extract(rgb,name,frames,scope):
    regions = {"panel":[], "band":[]}
    for kind,box in boxes(rgb):
        regions[kind].append(box)
    # Preserve later panels even when early ones contain many small features.
    for x,y,r,b in frames:
        if min(r-x,b-y)>=40 and max(r-x,b-y)<=3.2*min(r-x,b-y):
            regions["panel"].append(tuple(map(int,(x,y,r,b))))
    views = []
    for kind,regions_of_kind in regions.items():
        kept = []
        ordered = sorted(set(regions_of_kind),key=lambda t:(t[1],t[0],t[3],t[2]))
        if len(ordered)>PER_IMAGE*4:
            scope["omitted"][kind+" regions"] += len(ordered)-PER_IMAGE*4
            ordered = [ordered[i] for i in np.linspace(0,len(ordered)-1,PER_IMAGE*4,dtype=int)]
        for box in ordered:
            x,y,r,b = box
            if not (0<=x<r<=rgb.shape[1] and 0<=y<b<=rgb.shape[0]):
                continue
            if any(iou(box,q)>.90 for q in kept):
                continue
            patch = cv.resize(rgb[y:b,x:r],(SIDE,SIDE),interpolation=cv.INTER_AREA)
            gray = cv.cvtColor(patch,cv.COLOR_RGB2GRAY)
            color = np.mean(np.ptp(patch,axis=2)>20)
            if kind=="band" and color>.06:
                continue
            if gray.std()<4 or np.unique(gray).size<32:
                continue
            kept.append(box)
            composite = False
            if kind=="panel" and color>.01 and np.mean(gray<45)>.45:
                active = [i for i in range(3) if np.mean(patch[:,:,i]>32)>.018
                          and np.std(patch[:,:,i])>6]
                composite = len(active)>1
                for i in active:
                    views.append(View(name,box,"channel","RGB"[i],
                                      patch[:,:,i].astype(np.float32),len(active)>1))
            if kind=="panel" and np.mean(gray>=242)>.46:
                continue
            views.append(View(name,box,"band" if kind=="band" else "texture",
                              "gray",gray.astype(np.float32),composite))
    return views


def descriptor(patch):
    small = cv.resize(patch,(16,16),interpolation=cv.INTER_AREA)
    v = (small-small.mean()).ravel()
    return v/max(float(np.linalg.norm(v)),1e-6)


def register(x,y):
    """Fit a small residual displacement. Never wrap missing pixels into the field."""
    shift,response = cv.phaseCorrelate(x.copy(),y.copy())
    if not np.isfinite([*shift,response]).all() or response<.35 or max(map(abs,shift))>6:
        return
    dx,dy = map(round,shift)
    if not (dx or dy):
        return
    a = x[max(0,-dy):SIDE-max(0,dy),max(0,-dx):SIDE-max(0,dx)]
    b = y[max(0,dy):SIDE-max(0,-dy),max(0,dx):SIDE-max(0,-dx)]
    return (cv.resize(a,(SIDE,SIDE)),cv.resize(b,(SIDE,SIDE)),(dx,dy))


def compare(a,b,flip,angle,aligned):
    x = a.sample
    y = np.rot90(np.fliplr(b.sample) if flip else b.sample,angle//90).copy()
    delta = (0,0)
    if aligned:
        result = register(x,y)
        if result is None:
            return "unstable displacement"
        x,y,delta = result
    result = verify(x,y,a.kind)
    if isinstance(result,str):
        return result
    if a.kind=="band":
        # A common dark silhouette with unrelated surrounding grain is insufficient.
        flank = (x>x.mean()) & (y>y.mean())
        flank[:4]=flank[-4:]=False
        flank[:,:4]=flank[:,-4:]=False
        u,v = [(z-cv.GaussianBlur(z,(7,7),1.15))[flank] for z in (x,y)]
        if len(u)<256 or min(u.std(),v.std())<.65 or cc(u,v)<.70:
            return "insufficient flank agreement"
        result["flank"] = cc(u,v)
    return result,delta


def search(pages,scope):
    hits = []
    for kind in ("texture","channel","band"):
        per_page = []
        for page in pages:
            items = [v for v in page if v.kind==kind]
            scope["proposed"][kind] += len(items)
            if len(items)>PER_IMAGE:
                items = [items[i] for i in np.linspace(0,len(items)-1,PER_IMAGE,dtype=int)]
            per_page.append(iter(items))
        views = list(islice(round_robin(per_page),TOTAL))
        if scope["proposed"][kind]>len(views):
            scope["omitted"][kind] += scope["proposed"][kind]-len(views)
        if len(views)<2:
            continue
        bank = np.stack([descriptor(v.sample) for v in views])
        candidates = []
        for j,b in enumerate(views):
            best = {}
            for flip,angle,sample in orientations(b.sample):
                scores = bank[:j] @ descriptor(sample)
                for i in np.flatnonzero(scores>=.55):
                    a = views[i]
                    if a.name==b.name and iou(a.box,b.box)>.02:
                        continue
                    w,h = b.box[2]-b.box[0], b.box[3]-b.box[1]
                    if angle%180:
                        w,h = h,w
                    aspect = (a.box[2]-a.box[0])*h/((a.box[3]-a.box[1])*w)
                    if .83<aspect<1.2 and (i not in best or scores[i]>best[i][0]):
                        best[i] = float(scores[i]), flip, angle
            candidates.extend((score,int(i),j,flip,angle) for i,(score,flip,angle) in best.items())
        # Check the strongest independent proposals first. No perceptual hash gate.
        candidates.sort(key=lambda row:-row[0])
        if len(candidates)>VERIFY:
            scope["omitted"][kind+" checks"] += len(candidates)-VERIFY
        aligned = 0
        for score,i,j,flip,angle in candidates[:VERIFY]:
            a,b = views[i],views[j]
            scope["attempts"][kind] += 1
            result = compare(a,b,flip,angle,False)
            if result=="texture mismatch":
                if aligned<ALIGN:
                    aligned += 1
                    scope["attempts"][kind+" displacement"] += 1
                    result = compare(a,b,flip,angle,True)
                else:
                    scope["omitted"][kind+" displacement"] += 1
            reason = result if isinstance(result,str) else "supported"
            scope["outcomes"][reason] += 1
            if len(scope["log"])<80:
                scope["log"].append(dict(labels=[a.name,b.name],regions=[a.box,b.box],
                                         kind=kind,score=score,outcome=reason))
            if isinstance(result,str):
                continue
            details,delta = result
            row = dict(method="registered "+kind+" interior", labels=[a.name,b.name],
                       regions=[a.box,b.box], channels=[a.channel,b.channel],
                       second_flip_horizontal=flip, second_ccw_degrees=angle,
                       displacement_64px=delta, thumbnail=score, **details)
            if a.composite or b.composite:
                row["context_reason"]="Possible shared channel in a composite."
            hits.append(row)
    # Locate enclosing strips before their smaller confirmations.
    def area(row):
        return sum((r-x)*(b-y) for x,y,r,b in row["regions"])
    return sorted(hits,key=lambda row:-area(row) if row["method"]=="registered band interior" else 0)
