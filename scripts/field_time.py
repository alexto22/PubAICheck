"""Check whether the coloured signal itself repeats across labelled times."""
import cv2 as cv
import numpy as np


def _correlation(x, y):
    x = x - x.mean(axis=0)
    y = y - y.mean(axis=0)
    energy = float(np.sqrt((x*x).sum() * (y*y).sum()))
    return float(np.clip((x*y).sum()/max(energy, 1.e-9), -1, 1))


def evidence(left, right, transform):
    """Compare registered field previews. Never derive alignment from labels."""
    h,w = right.shape[:2]
    if min(h,w) < 48:
        return
    a = cv.warpAffine(left, transform[:2], (w,h))
    b = right
    # Ignore shared neutral backgrounds, white borders, and annotation edges.
    masks = [(np.ptp(x,axis=2) >= 60) & (x.max(2) >= 95) for x in (a,b)]
    both = masks[0] & masks[1]
    union = masks[0] | masks[1]
    if both.sum() < .15*h*w or both.sum() < .90*union.sum():
        return
    mask = cv.erode(both.astype('uint8'), np.ones((7,7),np.uint8)).astype(bool)
    mask[:5]=mask[-5:]=False
    mask[:,:5]=mask[:,-5:]=False
    if mask.sum() < .09*h*w:
        return
    def detail(x):
        rgb=x.astype(np.float32)
        colour=rgb-rgb.mean(axis=2,keepdims=True)
        return colour, colour-cv.GaussianBlur(colour,(0,0),2.)
    c,f=detail(a)
    d,g=detail(b)
    # Reject plain fills, outlines and a surviving channel of a changed signal.
    if min(np.linalg.norm(z[mask].std(axis=0)) for z in (c,d)) < 15:
        return
    change = np.abs(a[mask].astype(float)-b[mask]).max(axis=1)
    if (change>32).mean()>.025:
        return
    colour=_correlation(c[mask],d[mask])
    fine=_correlation(f[mask],g[mask])
    shifted=max(_correlation(f[mask],np.roll(g,k,axis=axis)[mask])
                for axis in (0,1) for k in (-6,6))
    supported=[]
    for i in range(3):
        for j in range(3):
            tile=np.s_[i*h//3:(i+1)*h//3,j*w//3:(j+1)*w//3]
            m=mask[tile]
            u,v=f[tile][m],g[tile][m]
            if m.sum()>=80 and min(u.std(),v.std())>=2 and _correlation(u,v)>.65:
                supported.append((i,j))
    return dict(colour=colour, fine=fine, shifted=shifted,
                pixels=int(mask.sum()),tiles=supported)


def confirm(item, left, right, transform):
    e=evidence(left,right,transform)
    if not e or e['colour']<.95 or e['fine']<.70 or e['fine']-e['shifted']<.35:
        return False
    if len(e['tiles'])<4 or any(len(set(axis))<2 for axis in zip(*e['tiles'])):
        return False
    item['time_signal']=e
    return True


def recheck(kept, scope, load):
    """Bounded second look only at well-registered, time-deferred fields."""
    from field_context import matrix, crop_to_box, TIME_BACKGROUND
    from multipanel import iou
    def pair(h):
        return tuple(sorted((name,tuple(box or region)) for name,box,region
                            in zip(h['labels'],h.get('fields') or h['regions'],h['regions'])))
    seen={pair(h) for h in kept if h.get('regions') and h.get('labels')}
    checked=added=0
    rest=[]
    group=max((h.get('review_group',0) for h in kept),default=0)
    for item in scope['context']:
        rest.append(item)
        if item.get('reason')!=TIME_BACKGROUND:
            continue
        if item['method']!='corresponding field detail' or not item.get('accepted'):
            continue
        if item['labels'][0]!=item['labels'][1] or not all(item['fields']):
            continue
        s,t=item['fields']
        if iou(s,t)>.0 or pair(item) in seen or item.get('anchors',0)<28:
            continue
        if any(min(x2-x,y2-y)<48 or max(x2-x,y2-y)>1024 for x,y,x2,y2 in (s,t)):
            continue
        align=item.get('alignment',{})
        if align.get('shared',0)<.75 or align.get('stable',0)<.80:
            continue
        if checked>=32:
            scope['triage']['time_limit']=True
            continue
        M=matrix(item)
        if M is None:
            continue
        checked+=1
        image=load(item['labels'][0])
        a,b=[image[y:y2,x:x2] for x,y,x2,y2 in (s,t)]
        if not a.size or not b.size:
            continue
        tm=np.linalg.inv(crop_to_box(t,*b.shape[:2][::-1]))@M@crop_to_box(s,*a.shape[:2][::-1])
        if not confirm(item,a,b,tm):
            continue
        seen.add(pair(item))
        rest.pop()
        item['initial_deferral']=item.pop('reason')
        item['reason']='Registered colour detail repeats across time labels. Check for a shared reference or control.'
        added+=1
        item['review_group']=group+added
        kept.append(item)
    scope['context']=rest
    scope['triage'].update(time_checked=checked,time_promotions=added,review=len(kept))
    scope['triage']['field_pairs']+=added
