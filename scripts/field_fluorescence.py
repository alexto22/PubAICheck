"""Recheck deferred fields using the interiors of all active colour channels."""
from pathlib import Path
from PIL import Image
from functools import lru_cache
import cv2 as cv
import numpy as np
from field_context import matrix,crop_to_box
from multipanel import cc,iou
def confirm(h,source):
    if h['method'] not in ('distributed texture','corresponding field detail'):return
    if h.get('anchors',0)<28 or h.get('fine',0)<.50 or h.get('detail',0)<.74:return
    r,s=h['regions']
    same=h['labels'][0]==h['labels'][1]
    if same and (iou(r,s)>.02 or h['fine']<.83 or h.get('pixels',0)<1700):return
    if any(a in h.get('reason','')for a in ['time','labelled composite','parent','inset']):return
    M=matrix(h)
    if M is None:return
    if np.min(np.linalg.svd(M[:2,:2],compute_uv=False))<.72 or np.max(np.linalg.svd(M[:2,:2],compute_uv=False))>1.38:return
    def get(name,box):
        l,t,a,b=box
        return source(name)[t:b,l:a]
    a,b=[get(n,z)for n,z in zip(h['labels'],[r,s])]
    if same:
        # Refuse a match to a composite containing a second bright channel.
        def colours(img):return np.mean((img>75)&(img.min(2,keepdims=True)<45),axis=(0,1))
        pa,pb=colours(a),colours(b)
        if np.any((pa>.02)&(pb<.003)) or np.any((pb>.02)&(pa<.003)):return
    if min(*a.shape[:2],*b.shape[:2])<24 or max(a.mean(),b.mean())>58:return
    if max(np.mean(x.min(2)>160)for x in [a,b])>.08:return
    tm=np.linalg.inv(crop_to_box(s,*b.shape[:2][::-1]))@M@crop_to_box(r,*a.shape[:2][::-1])
    a=cv.warpAffine(a,tm[:2],b.shape[:2][::-1],borderValue=(255,255,255))
    mask=(a.min(2)<120)&(b.min(2)<120)
    mask=cv.erode(mask.astype('uint8'),np.ones((5,5),'uint8')).astype(bool)
    mask[:4]=mask[-4:]=False;mask[:,:4]=mask[:,-4:]=False
    if mask.sum()<510:return
    aa,bb=[np.float32(x)for x in (a,b)]
    dev=np.stack([x[mask].std(0)for x in (aa,bb)])
    if dev.max()<7:return
    active=np.flatnonzero(dev.max(0)>.48*dev.max())
    if any(dev[:,j].min()<dev[:,j].max()*.48 for j in active):return
    evidence=[]
    for j in active:
        f,g=[x[:,:,j]for x in (aa,bb)]
        u,v=[q-cv.GaussianBlur(q,(0,0),2.)for q in (f,g)]
        fine=cc(u[mask],v[mask]);rho=cc(f[mask],g[mask])
        shifted=max(cc(u[mask],np.roll(v,k,axis=ax)[mask])for ax in (0,1) for k in (-5,5))
        if rho<.70 or fine<.48 or fine-shifted<.29:return
        evidence.append([int(j),rho,fine,shifted])
    if same and min(z[1] for z in evidence)<.90:return
    return evidence

def recheck(kept,scope):
    @lru_cache(maxsize=2)
    def load(k):
        with Image.open(k)as im:return np.asarray(im.convert('RGB'))
    rest=[];n=0
    for h in scope['context']:
        evidence=confirm(h,load) if n<120 else None
        if h.get('anchors',0)>=28 and h.get('fine',0)>=.5:n+=1
        if not evidence:rest.append(h);continue
        h['initial_deferral']=h.pop('reason')
        h['interior_channels']=evidence
        h['review_group']=1+max((j.get('review_group',0)for j in kept),default=0)
        kept.append(h)
    load.cache_clear()
    scope['triage']['channel_promotions']=len(scope['context'])-len(rest)
    scope['triage']['channel_limit']=n>=120
    scope['triage']['review']=len(kept)
    scope['triage']['field_pairs']+=scope['triage']['channel_promotions']
    scope['context']=rest
