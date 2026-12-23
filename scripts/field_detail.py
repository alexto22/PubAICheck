"""Supplementary image proposals. Confirm local detail separately from DCT similarity."""
from collections import Counter, defaultdict
from dataclasses import dataclass

import cv2 as cv
import numpy as np

from multipanel import cc, iou

SIDE = 64
BUDGET = 1200
KINDS = ("band", "channel", "texture")
LIMIT = 32


@dataclass
class View:
    name: str
    box: tuple
    kind: str
    channel: str
    sample: np.ndarray
    composite: bool = False


def empty():
    return dict(views=Counter(), skipped=Counter(), proposed=Counter(),
                rejected=Counter(), verified=Counter(), limited=Counter(),
                per_figure_per_kind=LIMIT, checks_per_kind=BUDGET, log=[])


def orientations(x):
    for reflected in (False, True):
        y = np.fliplr(x) if reflected else x
        for k in range(4):
            yield reflected, 90*k, np.ascontiguousarray(np.rot90(y, k))


def phash(x):
    small = cv.resize(x, (32,32), interpolation=cv.INTER_AREA)
    coefficients = cv.dct(small)[:8,:8].ravel()[1:]
    return int.from_bytes(np.packbits(coefficients > np.median(coefficients)).tobytes(), "big")


def bands(gray):
    # Candidate outlines are never used as confirmation. Accept either axis
    # so that a rotated strip can be paired with a horizontal band.
    smooth = cv.GaussianBlur(gray, (5,5), 1)
    contrast = cv.subtract(cv.blur(smooth, (39,39)), smooth)
    mask = np.uint8(contrast >= 25)
    candidates, _ = cv.findContours(mask, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
    for contour in sorted(candidates, key=cv.contourArea, reverse=True)[:256]:
        x,y,w,h = cv.boundingRect(contour)
        if min(w,h)<7 or max(w,h)<20 or not 1.5<=max(w,h)/min(w,h)<=9:
            continue
        if cv.contourArea(contour)<.38*w*h:
            continue
        a,b = max(2,w//5),max(2,h//5)
        yield x-a,y-b,x+w+a,y+h+b


def windows(plane, boxes):
    h,w = plane.shape
    yield 0,0,w,h
    yield from boxes[:18]
    # A shared local maximum survives cropping even if the outer field changes.
    if min(h,w)<80:
        return
    scale = max(1., max(h,w)/1400.)
    small = cv.resize(plane, (max(1,round(w/scale)),max(1,round(h/scale))), interpolation=cv.INTER_AREA)
    corners = cv.goodFeaturesToTrack(small, 48, .025, 24, blockSize=7)
    if corners is None:
        return
    for x,y in corners[:,0]:
        i,j = round(float(x)*scale), round(float(y)*scale)
        yield i-36,j-36,i+36,j+36


def extract(rgb, name, boxes, scope):
    h,w = rgb.shape[:2]
    gray = cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
    output = []
    counts = Counter()
    def add(plane, region, kind, channel, composite=False):
        if counts[kind]>=LIMIT:
            scope["limited"][kind]+=1
            return
        x,y,u,v = box = tuple(int(i) for i in region)
        if not (0<=x<u<=w and 0<=y<v<=h) or min(u-x,v-y)<(10 if kind=="band" else 32):
            scope["skipped"]["border or size"]+=1
            return
        if kind!="band" and max(u-x,v-y)>4*min(u-x,v-y):
            return
        if any(p.kind==kind and p.channel==channel and iou(p.box,box)>.88 for p in output):
            return
        raw = plane[y:v,x:u]
        # Ignore patches completely explained by a flat page, axes or a grid,
        # before resampling introduces artificial edge texture.
        if kind=="texture":
            sample = raw[::max(1,raw.shape[0]//160),::max(1,raw.shape[1]//160)]
            if np.sort(np.bincount(sample.ravel()))[-3:].sum() > .76*sample.size:
                scope["skipped"]["uniform graphics"]+=1
                return
        a = cv.resize(raw, (SIDE,SIDE), interpolation=cv.INTER_AREA).astype(np.float32)
        if a.std()<3 or np.unique(a).size<24:
            scope["skipped"]["flat"]+=1
            return
        if kind=="band":
            patch = rgb[y:v,x:u]
            if np.mean(np.ptp(patch,axis=2)>20)>.06:
                return
        if kind=="channel":
            if np.mean(a<32)<.42 or np.mean(a>35)<.018:
                return
            patch = rgb[y:v,x:u]
            composite = sum(np.mean(patch[:,:,i]>36)>.04 for i in range(3))>1
        counts[kind]+=1
        scope["views"][kind]+=1
        output.append(View(name,box,kind,channel,a,composite))

    for box in bands(gray):
        add(gray,box,"band","gray")
    for box in windows(gray, boxes):
        add(gray,box,"texture","gray")
    preview = rgb[::max(1,h//300),::max(1,w//300)]
    if np.mean(np.ptp(preview,axis=2)>20)>.002:
        # Round-robin across channels, including dim fluorescence.
        from discovery import round_robin
        def per_channel(i):
            plane = rgb[:,:,i]
            for box in windows(plane,boxes):
                yield plane,box,"channel","RGB"[i]
        for args in round_robin([per_channel(i) for i in range(3)]):
            add(*args)
    return output


def verify(a,b,kind):
    # Alignments are fixed by the proposal. Standardize intensity per view.
    # Mask sharp axes and their immediate surroundings before checking texture.
    def details(z):
        z = (z-z.mean())/max(float(z.std()),1e-6)
        fine = z-cv.GaussianBlur(z,(7,7),1.15)
        edge = cv.morphologyEx(z,cv.MORPH_GRADIENT,np.ones((3,3),np.uint8))
        return z,fine,edge
    x,p,ex = details(a)
    y,q,ey = details(b)
    mask = (ex<3.8)&(ey<3.8)
    for z in (x,y):
        for axis in (0,1):
            # Mask long straight rules before scoring the remaining signal.
            grad = np.diff(z,axis=axis,prepend=z.take([0],axis=axis))
            lines = (np.mean(grad>.4,axis=1-axis)>.75)|(np.mean(grad<-.4,axis=1-axis)>.75)
            strip = np.convolve(lines.astype(int),np.ones(7),mode="same")>0
            if axis==0:
                mask[strip,:]=False
            else:
                mask[:,strip]=False
    mask[:4]=mask[-4:]=False
    mask[:,:4]=mask[:,-4:]=False
    if mask.sum()<900:
        return "insufficient interior"
    # Icons, rectangular fills, axes and grid lines can have perfect edges.
    # Require variation beyond those edges in both views.
    if any(np.mean((edge>.045)&mask)<.12 for edge in (ex,ey)):
        return "mostly flat graphics"
    if min(p[mask].std(),q[mask].std())<.035:
        return "little interior detail"
    if kind=="band":
        # Require fine agreement inside the band itself as well as its margins.
        core = cv.erode(np.uint8((x<-.25)&(y<-.25)),np.ones((9,9),np.uint8)).astype(bool)&mask
        if (core.sum()<140 or min(p[core].std(),q[core].std())<.009 or
                cc(p[core],q[core])<.80):
            return "band silhouette only"
    raw = cc(x[mask],y[mask])
    fine = cc(p[mask],q[mask])
    if raw<.88 or fine<.78:
        return "texture mismatch"
    shifted = max(cc(p[mask],np.roll(q,d,axis=k)[mask]) for d in (-3,3) for k in (0,1))
    if fine-shifted<.32:
        return "ambiguous alignment"
    tiles = []
    for j in range(4):
        for i in range(4):
            region = np.s_[j*16:j*16+16,i*16:i*16+16]
            m = mask[region]
            if m.sum()<90:
                continue
            u,v = p[region][m],q[region][m]
            if min(u.std(),v.std())>.035 and cc(u,v)>.68:
                tiles.append([i,j])
    if len(tiles)<4 or min(len(set(t)) for t in zip(*tiles))<2:
        return "localized support only"
    return dict(detail=raw, fine=fine, shifted=shifted, supported_tiles=tiles,
                pixels=int(mask.sum()))


def search(views, scope):
    # Eight byte buckets retrieve all signatures differing by <=7 bits.
    output = []
    for kind in KINDS:
        index = defaultdict(list)
        chosen = [v for v in views if v.kind==kind]
        codes = [phash(v.sample) for v in chosen]
        for j,v in enumerate(chosen):
            if j:
                best = {}
                for flip, angle, sample in orientations(v.sample):
                    code = phash(sample)
                    ids = set()
                    for shift in range(0,64,8):
                        ids.update(index.get((shift,(code>>shift)&255), ()))
                    if kind=="band":
                        ids.update(range(j))
                    for i in sorted(ids):
                        a = chosen[i]
                        if a.name==v.name and iou(a.box,v.box)>.02:
                            continue
                        distance = (code^codes[i]).bit_count()
                        if distance<=(13 if kind=="band" else 7) and (i not in best or best[i][0]>distance):
                            best[i] = (distance,flip,angle,sample)
                for i in sorted(best,key=lambda i: best[i][0]):
                    a = chosen[i]
                    scope["proposed"][kind]+=1
                    if scope["proposed"][kind]>BUDGET:
                        scope["limited"]["verification "+kind]+=1
                        continue
                    distance,flip,angle,sample = best[i]
                    record = dict(method="local "+kind+" detail", labels=[a.name,v.name],
                                  regions=[a.box,v.box], channels=[a.channel,v.channel],
                                  second_flip_horizontal=flip, second_ccw_degrees=angle,
                                  hash_distance=distance)
                    aspect = lambda b:(b[2]-b[0])/(b[3]-b[1])
                    ratio = aspect(a.box)/(1/aspect(v.box) if angle%180 else aspect(v.box))
                    check = verify(a.sample,sample,kind) if .83<ratio<1.2 else "shape mismatch"
                    if isinstance(check,str):
                        scope["rejected"][check]+=1
                    else:
                        scope["verified"][kind]+=1
                        record.update(check)
                        if kind=="channel" and (a.composite or v.composite):
                            record["context_reason"]="Possible shared channel in a composite."
                        output.append(record)
                    if len(scope["log"])<120:
                        scope["log"].append(dict(labels=record["labels"],regions=record["regions"],
                                                 kind=kind,outcome=check if isinstance(check,str) else "matched"))
            for shift in range(0,64,8):
                index[shift,(codes[j]>>shift)&255].append(j)
    return output


def same_alignment(row, earlier):
    """Check the four corners, including orientation, against a wider registration."""
    if row["labels"]!=earlier["labels"] or row["method"] in ("local band detail","registered band interior"):
        return False
    if "source_to_target" not in earlier and "panel_matrix" not in earlier:
        return False
    for local, parent in zip(row["regions"],earlier["regions"]):
        x,y,r,b = local
        u,v,s,t = parent
        if x<u-2 or y<v-2 or r>s+2 or b>t+2:
            return False
    from field_context import matrix
    m = matrix(earlier)
    if m is None:
        return False
    def corners(box):
        x,y,r,b = box
        return np.array([[[x,y],[r-1,y]],[[x,b-1],[r-1,b-1]]])
    first, second = map(corners,row["regions"])
    if row["second_flip_horizontal"]:
        second = np.fliplr(second)
    second = np.rot90(second,row["second_ccw_degrees"]//90)
    mapped = first @ m[:2,:2].T + m[:2,2]
    return bool(np.max(np.abs(mapped-second))<=2)


def nested_band(row, parent):
    """Both subregions must follow the same mapping inside the larger strip."""
    if (row["method"]!="registered band interior" or parent.get("method")!=row["method"]
            or row["labels"]!=parent["labels"] or any(row["displacement_64px"])
            or any(parent["displacement_64px"])
            or row["second_ccw_degrees"]!=parent["second_ccw_degrees"]
            or row["second_flip_horizontal"]!=parent["second_flip_horizontal"]):
        return False
    positions = []
    for box,outer in zip(row["regions"],parent["regions"]):
        x,y,r,b = outer
        u,v,s,t = box
        # Lane proposals can include a rim of background outside the strip.
        overlap = max(0,min(r,s)-max(x,u))*max(0,min(b,t)-max(y,v))
        if overlap < .5*(s-u)*(t-v) or not (2*x<=u+s<=2*r and 2*y<=v+t<=2*b):
            return False
        positions.append(((u-x)/(r-x),(v-y)/(b-y),(s-x)/(r-x),(t-y)/(b-y)))
    u,v,s,t = positions[1]
    if row["second_flip_horizontal"]:
        u,s = 1-s,1-u
    for _ in range(row["second_ccw_degrees"]//90):
        u,v,s,t = v,1-s,t,1-u
    return all(abs(a-b)<=.025 for a,b in zip(positions[0],(u,v,s,t)))


def merge(kept, new, scope):
    """Attach overlapping local confirmations to existing panel groups."""
    by_pair = defaultdict(list)
    def key(r):
        return tuple(sorted(r["labels"]))
    serial = max((h.get("review_group",0) for h in kept),default=0)
    transforms = {}
    for row in kept:
        by_pair[key(row)].append(row)
    for row in new:
        if row.get("context_reason"):
            row["reason"]=row.pop("context_reason")
            scope["context"].append(row)
            continue
        group = None
        transform = None
        if row["method"] not in ("local band detail","registered band interior"):
            a,b = row["regions"]
            angle = row["second_ccw_degrees"]
            flip = row["second_flip_horizontal"]
            w,h = b[2]-b[0],b[3]-b[1]
            if angle%180:
                w,h = h,w
            if not any(row.get("displacement_64px",())) and (a[2]-a[0],a[3]-a[1])==(w,h):
                x,y = b[0]+b[2], b[1]+b[3]
                if flip:
                    x = -x
                for _ in range(angle//90):
                    x,y = y,-x
                transform = (tuple(row["labels"]),flip,angle,a[0]+a[2]-x,a[1]+a[3]-y)
                group = transforms.get(transform)
        for earlier in by_pair[key(row)]:
            if group is not None:
                break
            if nested_band(row,earlier) or (not any(row.get("displacement_64px",())) and same_alignment(row, earlier)):
                group=earlier["review_group"]
                break
            for order in ((0,1),(1,0)):
                if all(row["labels"][i]==earlier["labels"][j] and
                       iou(row["regions"][i],earlier["regions"][j])>=.55
                       for i,j in enumerate(order)):
                    group = earlier["review_group"]
                    break
            if group is not None:
                break
        if group is None:
            serial+=1
            group=serial
        row["review_group"]=group
        if transform is not None:
            transforms[transform]=group
        kept.append(row)
        by_pair[key(row)].append(row)
    scope["triage"]["review"]=len(kept)
    scope["triage"]["field_pairs"]=len({h["review_group"] for h in kept})
    scope["triage"]["context_by_reason"]=dict(Counter(h["reason"] for h in scope["context"]))
    if scope["local_detail"]["limited"]:
        scope["gaps"].append(["local detail","View or verification limit reached. Inspect local_detail."])
