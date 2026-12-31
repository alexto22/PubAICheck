"""Retest deferred correspondences using native pixels. Never infer misconduct."""
from functools import lru_cache
from pathlib import Path
import cv2 as cv
import numpy as np
from PIL import Image
from field_context import matrix
from read_series import sha

LIMIT = 96
MAX_LEADS = 8

def similarity(x,y):
    x=x.astype(float)-x.mean()
    y=y.astype(float)-y.mean()
    return round(float((x*y).sum()/max(1e-10,np.linalg.norm(x)*np.linalg.norm(y))),4)

def channel_info(x):
    intensity=x.max(axis=2)
    active=x[intensity>40]
    if len(active)<100:
        return None
    med=np.median(active,axis=0)
    if np.mean(intensity<20)>.55 and np.ptp(med)>40:
        return med/(med.max()+.01)
    return None

def check(h,load,expanded=False):
    if len(h.get('regions',[]))!=2 or 'preview_scales' not in h or 'source_to_target' not in h:
        return 'no native alignment',{}
    if h.get('method') not in ('distributed texture','corresponding field detail','local texture'):
        return 'other detector',{}
    if h.get('anchors',0)<12 or h.get('detail',0)<(.70 if expanded else .74) or h.get('fine',0)<.50:
        return 'weak registration',{}
    M=matrix(h)
    if M is None or not np.isfinite(M).all():
        return 'missing transform',{}
    l,t,r,b=h['regions'][0];L,T,R,B=h['regions'][1]
    if min(r-l,b-t,R-L,B-T)<21 or max(r-l,b-t,R-L,B-T)>740:
        return 'size',{}
    p,q=h['labels']
    if p==q and min(r,R)-max(l,L)>4 and min(b,B)-max(t,T)>4:
        return 'same pixels',{}
    # Exclude margins, decorations and anything outside the proposed partner.
    y,x=np.mgrid[t+3:b-3,l+3:r-3].astype('float32')
    u=(M[0,0]*x+M[0,1]*y+M[0,2]).astype('float32')
    v=(M[1,0]*x+M[1,1]*y+M[1,2]).astype('float32')
    valid=(u>=L+2)&(v>=T+2)&(u<R-2)&(v<B-2)
    if valid.sum()<375:
        return 'insufficient overlap',{}
    a=load(p)[t+3:b-3,l+3:r-3]
    c=cv.remap(load(q),u,v,cv.INTER_LINEAR)
    ca,cb=channel_info(a),channel_info(c)
    cross=ca is not None and cb is not None and np.linalg.norm(ca-cb)>.72
    def plane(z):
        return (z.max(2) if cross else cv.cvtColor(z,cv.COLOR_RGB2GRAY)).astype('float32')
    m,n=plane(a),plane(c)
    def band(z):
        return cv.GaussianBlur(z,(0,0),.55)-cv.GaussianBlur(z,(0,0),2)
    f,g=band(m),band(n)
    # Count texture displaced from near-white backgrounds, saturated areas and text.
    active=valid & (m>6)&(m<246)&(n>6)&(n<246)
    occupied=(np.abs(f)>1.5)|(np.abs(g)>1.5)
    mask=active & occupied
    proof=dict(pixels=int(mask.sum()),cross_channel=bool(cross))
    if not cross and max(np.mean(m[valid]>245),np.mean(n[valid]>245))>.35:
        return 'mostly paper or labels',proof
    if not cross and not all(h.get('fields') or [None]):
        # For unsegmented bands, require a continuous tonal background in both.
        if (min(m.shape)<25 and max(m.shape)<3*min(m.shape)) or active.sum()<.61*valid.sum() or not all(35 < np.median(z[valid]) < 230 for z in (m,n)):
            return 'no continuous field',proof
    if mask.sum()<180 or (not cross and active.sum()<.25*valid.sum()):
        return 'flat or clipped',proof
    rho=similarity(f[mask],g[mask])
    offsets=[similarity(f[mask],np.roll(g,d,axis=k)[mask]) for d in (-4,4) for k in (0,1)]
    # Require dispersed support, not a single sharp line or shared border.
    support=0
    for rows in np.array_split(np.arange(len(f)),3):
        for cols in np.array_split(np.arange(f.shape[1]),3):
            s=np.ix_(rows,cols); z=mask[s]
            if z.sum()>=20 and similarity(f[s][z],g[s][z])>.48:
                support+=1
    proof.update(detail=rho,offsets=offsets,tiles=support)
    if support<4 or rho-max(offsets)<.17:
        return 'limited independent texture',proof
    if cross:
        if rho<.5 or h['anchors']<25 or support<5:
            return 'limited channel agreement',proof
        return 'aligned channels',proof
    if expanded:
        if (rho>=.60 and rho-max(offsets)>.30 and support>=6 and mask.sum()>=650
                and h['fine']>=.60 and not cross):
            return 'repeated detail',proof
        return 'no wider support',proof
    if min(m.shape)<20 or rho<.65 or h['fine']<.6 or support<5 or mask.sum()<500:
        return 'insufficient interior detail',proof
    return 'repeated detail',proof

def overlap(a,b):
    w=max(0,min(a[2],b[2])-max(a[0],b[0]))
    h=max(0,min(a[3],b[3])-max(a[1],b[1]))
    return w*h/max(1,(a[2]-a[0])*(a[3]-a[1]))

def repeated(h,prior):
    for k in prior:
        if len(k.get('regions',[]))!=2:continue
        for step in (1,-1):
            if list(h['labels'])!=list(k['labels'])[::step]:continue
            if min(overlap(a,b) for a,b in zip(h['regions'],k['regions'][::step]))>.72:
                return True
    return False

def review(kept,scope,inputs):
    @lru_cache(maxsize=2)
    def load(name):
        if name not in inputs or sha(Path(name))!=inputs[name]:
            raise ValueError('Source image changed')
        with Image.open(name) as image:
            return np.asarray(image.convert('RGB'))
    rows=[];candidates=[];tested=0
    scope['deferred_review']=dict(decisions=rows,budget=LIMIT,max_leads=MAX_LEADS)
    for index,h in enumerate(scope['context']):
        rec=dict(context_index=index,initial_reason=h.get('reason','unclassified'))
        rows.append(rec)
        if tested>=LIMIT:
            rec['decision']='budget'
            continue
        status,proof=check(h,load)
        if proof or status=='insufficient overlap':tested+=1
        if (status=='weak registration' and h.get('reason')=='Colour overlay differs between views'
                and h.get('anchors',0)>=12 and h.get('detail',0)>=.70 and all(h.get('fields') or [None])):
            regions=[]
            for (x,y,r,b),(l,t,u,v) in zip(h['regions'],h['fields']):
                pad=max(4,round(min(r-x,b-y)*.2))
                regions.append([max(l,x-pad),max(t,y-pad),min(u,r+pad),min(v,b+pad)])
            if len(regions)==2 and all(min(r-x,b-y)>=30 for x,y,r,b in regions):
                tested+=1
                status,proof=check(dict(h,regions=regions),load,expanded=True)
                proof['expanded_regions']=regions
        rec.update(decision=status,evidence=proof)
        if status in ('repeated detail','aligned channels'):
            candidates.append((proof['tiles'],proof['detail']*min(1,proof['pixels']/1400),index))
    added=0
    for _,_,i in sorted(candidates,reverse=True):
        row=rows[i];h=scope['context'][i]
        if repeated(h,kept):
            row['decision']='already represented'
            continue
        if added>=MAX_LEADS:
            row['decision']='review cap'
            continue
        item=h.copy()
        item['initial_deferral']=item.pop('reason','')
        item['second_check']=row['evidence']
        item['review_only']=True
        item['review_note']=('Check shared channels and disclosed overlays. Wider texture agrees despite colour differences.' if 'expanded_regions' in row['evidence'] else 'Different colour channels may show the same field. Verify the legend and original channels.'
            if row['decision']=='aligned channels' else 'Check whether a control, template or repeated view explains the matching detail.')
        item['review_group']=1+max((a.get('review_group',0) for a in kept),default=0)
        row['panel_index']=len(kept)
        kept.append(item);added+=1
    if any(r['decision'] in ('budget','review cap') for r in rows):
        scope['gaps'].append(['deferred review','Candidate or review budget reached'])
    scope['deferred_review'].update(tested=tested,added=added)
    scope['triage']['review']=len(kept)
    scope['triage']['field_pairs']+=added
