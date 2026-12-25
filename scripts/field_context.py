"""Prioritise source regions with distributed evidence. Retain excluded matches."""
from collections import Counter
import numpy as np
import cv2 as cv
import field_words as fw
from pathlib import Path
from PIL import Image
from field_quality import profile,assignments,rough,classify
from multipanel import iou,rgb
from read_series import sha

TIME_BACKGROUND = 'Matching background across labelled times. Check the time series'

def crop_to_box(area,w=210,h=210):
    x,y,x1,y1=area
    a=(x1-x)/w;b=(y1-y)/h
    return np.float64([[a,0,x+(a-1)*.5],[0,b,y+(b-1)*.5],[0,0,1]])

def matrix(h):
    if 'source_to_target'in h:
        s,t=h['preview_scales']
        return np.diag([1/t,1/t,1])@np.vstack([h['source_to_target'],[0,0,1]])@np.diag([s,s,1])
    if 'panel_matrix'in h:
        a,b=h['regions']
        return crop_to_box(b)@np.vstack([h['panel_matrix'],[0,0,1]])@np.linalg.inv(crop_to_box(a))

def summarize(pic):
    p=profile(pic)
    # Constant regions, saturated graphic colours and rectangular gutters
    # are measured before any warp or interpolation.
    lo=pic.min(2);hi=pic.max(2)
    hsv=cv.cvtColor(pic,cv.COLOR_RGB2HSV)
    p.update(saturated=float(np.mean((hsv[:,:,1]>150)&(hi>150))),hard=float(np.mean((lo<20)|(hi>236))),
             gray=float(np.mean((hi-lo)<12)))
    if min(hi.shape)>4:
        a=cv.erode(hi,np.ones((3,3),np.uint8));b=cv.dilate(hi,np.ones((3,3),np.uint8))
        p['smooth']=float(np.mean((b-a)<8))
        p['edges']=float(np.mean((b-a)>90))
    return p

def surrounding_paper(pic, field, region):
    """Fraction of the surrounding field that is near-white in every channel."""
    x,y,u,v=field
    l,t,r,b=region
    if not (x<=l<r<=u and y<=t<b<=v):
        return None
    height,width=pic.shape[:2]
    yy,xx=np.ogrid[:height,:width]
    px=x+(xx+.5)*(u-x)/width
    py=y+(yy+.5)*(v-y)/height
    outside=(px<l)|(px>=r)|(py<t)|(py>=b)
    if outside.mean()<.75:
        return None
    return float(np.mean(pic[outside].min(axis=1)>=245))


def measure(a,b,h,fields):
    M=matrix(h)
    if M is None:return {}
    # Wrapped, constant and border content are not evidence.
    s,t=fields
    def cent(x):return [(x[0]+x[2])*.5,(x[1]+x[3])*.5,1]
    v=np.asarray(cent(t))
    z=M@np.array(cent(s))
    offset=float(max(abs(z[0]-v[0])/(t[2]-t[0]),abs(z[1]-v[1])/(t[3]-t[1])))
    hh,ww=b.shape[:2]
    tm=np.linalg.inv(crop_to_box(t,ww,hh))@M@crop_to_box(s,a.shape[1],a.shape[0])
    mask=np.zeros(a.shape[:2],np.uint8)
    mask[4:-4,4:-4]=1
    valid=cv.warpAffine(mask,tm[:2],(ww,hh),flags=cv.INTER_NEAREST)>0
    valid[:4]=valid[-4:]=False;valid[:,:4]=valid[:,-4:]=False
    if valid.sum()<180:return dict(displacement=offset)
    lhs=cv.warpAffine(a,tm[:2],(ww,hh),flags=cv.INTER_LINEAR)
    p=cv.GaussianBlur(lhs,(5,5),1.2)[valid].astype('float32')
    q=cv.GaussianBlur(b,(5,5),1.2)[valid].astype('float32')
    err=p-q;chrom=np.ptp(err,axis=1)
    u,v=p-p.mean(0),q-q.mean(0)
    c=((u*v).mean(0)/np.maximum(3.,p.std(0)*q.std(0)))
    return dict(displacement=offset,shared=float(valid.mean()),scales=np.linalg.svd(tm[:2,:2],compute_uv=False).tolist(),
                overlay=float((chrom>32).mean()),marks=float((chrom>67).mean()),changed=float((abs(err).max(1)>32).mean()),
                stable=float((abs(err).max(1)<12).mean()),channel_correlation=c.tolist(),
                dominant=float(max(np.mean(err>22),np.mean(err<-22))),mean_delta=err.mean(0).tolist())

def attested(h,boxes):
    """Return a short, explicit deferral reason, or the empty string."""
    how=h['method']
    if how in ('registered strip detail','band texture','lane texture'):
        # Letters inside cells and repeated high-contrast hatch patterns are
        # not band evidence. Strips with only broad shapes should stay visible
        # in the audit trail but do not warrant an alert.
        if how=='registered strip detail' and h.get('distinct_bands')==0:
            return 'No separate band maximum away from the ends of the strip'
        if h.get('texture',0)>15:return 'Sharp graphic or lettering in a candidate strip'
        if how=='band texture' and any(w['text_fraction']>.03 for w in h.get('words',[])):
            return 'Printed characters or a size label inside a candidate strip'
        if how=='band texture' and any(v and v['smooth']>.66 and v['constant']>.68 for v in h.get('context_profiles',[])):
            return 'High contrast marks on a nearly flat background'
        if how=='band texture' and h['signal']<.99:
            return 'Strip agreement limited to the broad shape of the bands'
        return ''
    prof=h['context_profiles']
    if how in ('matching bar heights','repeated trace detail','matching colours at registered sites','band texture'):return classify(h,boxes,prof)
    if not rough(h)or not all(prof):return 'Small or isolated feature'
    p,q=prof
    m=h.get('alignment',{})
    if not all(boxes):return 'No two distinct bounded fields identified'
    annotations=h.get('words',[])
    same=h['labels'][0]==h['labels'][1]
    # Repeated schematic symbols or rectangular colormap swatches can be
    # reproduced precisely. They do not identify repeated raw measurements.
    if all(v['paper']>.20 and v['constant']>.36 and v['smooth']>.32 and
           v['flat']>.24 and v['active']<.90 for v in prof):
        return 'Repeated diagram, flat swatch or icon on white'
    displaced=m.get('displacement',0)>.14 and m.get('shared',0)>.025
    trans=h.get('source_to_target')
    turned=trans is not None and (abs(trans[1][0])>.16 or trans[0][0]<0)
    registered=how=='corresponding field detail' and h.get('pixels',0)>550
    if how=='translation' and h.get('detail',0)<.68:
        return 'Broad luminance pattern without strong fine-scale support'
    if same and m and not turned:
        scale=m.get('scales',[1.,1.])
        if (m.get('shared',0)>.70 and m.get('stable',0)>.80 and
                (min(scale)>1.46 or max(scale)<1/1.46)):
            return 'A smaller field is contained in an enlarged view. Check inset or magnification labels'
    # Label evidence only defers leads. No text can originate a positive.
    if annotations:
        if max(w['text_fraction']for w in annotations)>.11 or all(len(w['text'])>=2 and w['text_fraction']>.04 for w in annotations):
            return 'Registration dominated by printed lettering or table labels'
        channel=any(w['montage'] for w in annotations)
        if same and channel and not (displaced and m.get('shared',1)<.56) and (m.get('shared',0)>.56 or all(w['montage']for w in annotations)):
            return 'Check source view against a labelled composite or inset'
        if same and all(w['timing'] for w in annotations) and m.get('shared',0)>.64:
            if set(annotations[0]['timing'])!=set(annotations[1]['timing']):
                return TIME_BACKGROUND
        if same and any(w['timing'] for w in annotations)and m.get('shared',0)>.64:
            if h.get('fine',0)<.64 and (m.get('stable',0)<.86 or any('time' in t.lower() or 'sec' in t.lower() for w in annotations for t in w['timing'])):
                return 'Check the time-series labels and whether the same field is expected'
    if (same and max(s['color']for s in prof)>.15 and all(s['dark']>.27 for s in prof)
           and max(abs(x-y) for x,y in zip(p['tone'],q['tone']))>.22):
        return 'Similar objects recorded in different colour channels'
    if same and how=='affine' and (h.get('detail',0)<.72 or
        (h.get('fine',0)<.54 and min(s['color'] for s in prof)>.68 and m.get('shared',0)>.67)):
        return 'Low agreement beyond the overall shape'
    if same and m and all(v['gray']>.94 and v['entropy']<4.7 and v['constant']>.39 for v in prof):
        if min(v['active'] for v in prof)>.71 and m.get('stable',0)>.9:
            return 'Registration across a regular monochrome grid'
    if same and m and m.get('stable',0)>.75 and how not in ('lane texture','band texture'):
        # Repeated fields at timed acquisition or annotated magnification.
        if h.get('sequence_context') and m.get('shared',0)>.25:
            return 'Check repeated view in a labelled time sequence'
    if registered:
        # A detector that actively searches hundreds of approximate pairings
        # must verify changes in geometry separately from unchanged templates.
        if not turned:
            overlap=m.get('shared',0);scale=m.get('scales',[1.,1.])
            if same and (min(scale)>1.76 or max(scale)<.57) and h['detail']<.97:
                return 'Same-figure inset or zoom. Inspect marked region'
            if same and (max(scale)>1.5 or min(scale)<.66) and m.get('stable',0)>.72:
                return 'Magnification structure within one figure'
            if same and overlap>.6 and h['detail']<.79:
                return 'Similar low-frequency structure or repeated alignment'
            if same and overlap>.6 and m.get('stable',0)>.93 and min(v['dark']for v in prof)>.14:
                return 'Check a common fluorescence channel across the same field'
            if max(v['smooth'] for v in prof)>.8 and min(v['color'] for v in prof)>.18:
                return 'Broad solid colour with a repeated symbol'
            if m.get('overlay',0)>.22 and h['detail']<.8 and min(v['mean']for v in prof)>80:
                return 'Repeated overlay with a different colour pattern'
            if same and m.get('stable',0)>.74 and overlap>.48 and (min(scale)>1.35 or max(scale)<.76):
                return 'Check magnified view or nested field'
            if overlap>.48 and m.get('stable',0)>.89:
                if (abs(max(scale)-1)>.03 or overlap<.79 or m.get('marks',0)>.0003):
                    return 'Check inset, crop, alternate annotation or shared view'
            if min(scale)<.6 and min(v['texture']for v in prof)<2.2:return 'Repeated small-scale object'
            if (m.get('overlay',0)>.10 and overlap>.47) or (m.get('marks',0)>.001 and overlap>.64):
                return 'Distinct colour labels or shared background'
            if overlap>.62 and h['fine']<.55 and h['detail']<.8:
                return 'Low fine-detail agreement in corresponding views'
            if not displaced and min(v['entropy'] for v in prof)<4.0 and h['detail']<.9 and h['fine']<.65:
                return 'Low texture and little displacement'
        if all(v['smooth']>.28 and v['color']>.20 and v['palette']>=3 for v in prof):
            return 'Repeated multicolour diagram'
        if (all(v['constant']>.28 and v['color']>.16 for v in prof)and
                m.get('overlay',0)>.02 and m.get('stable',0)>.4):
            return 'Colour changes on a common drawing'
    if registered and (displaced or turned or (m.get('displacement',0)>.62 and h['fine']>.84 and h['pixels']>=800)):
        displaced=displaced or m.get('displacement',0)>.62
        interior=h.get('interior',{})
        if (turned and h['anchors']>=14 and h['fine']>.36 and h['detail']>.5 and
                interior.get('detail',0)>.48 and interior['detail']>interior['shift']+.33 and
                sum(r>.4 for r in interior['regions'])>=3 and min(x['gray']for x in prof)>.8):
            return ''
        if displaced and h['anchors']>=7 and h['local_detail']>.74 and h['local_fine']>.45 and m.get('shared',1)<.65:
            if (h['detail']>.52 and all(v['active']>.8 and v['entropy']>3.35 and v['smooth']<.55 and
                 v['constant']<.32 and v['texture']>2.5 for v in prof)and
                 (min(v['color']for v in prof)>.15 or h['anchors']>=18)):
                return ''
        # Rotated dishes or displaced fields may differ markedly in overall
        # brightness. Require rich texture or independently aligned sparse
        # objects, not a repeated border, common legend, shared channel or line.
        if h['local_detail']>.74 and h['local_fine']>.46 and min(v['active'] for v in prof)>.65 and all(
            v['entropy']>4.15 and v['smooth']<.39 and v['constant']<.36 for v in prof):
            if h['detail']>.65 and min(v['texture']for v in prof)>1.65:return ''
        if h['local_detail']>.71 and h['local_fine']>.385 and h['anchors']>=7 and m.get('shared',1)<.62:
            if min(s['color']for s in prof)>.02 and max(s['mean']for s in prof)<78 and h['spread']>1250:return ''
        if h['detail']>.89 and h['fine']>.72 and min(v['paper']for v in prof)>.42:
            if all(.035<v['color']<.55 and v['palette']<=3 and v['active']>.22 and v['entropy']>2.7 for v in prof):return ''
    if how=='narrow field overlap':
        if max(s['saturated']for s in prof)>.32 or max(s['constant']for s in prof)>.55:
            return 'Registration in a saturated graphic or repeating labels'
        return ''
    if min(s['texture'] for s in prof)>36 and min(s['constant'] for s in prof)>.15 and min(s['color']for s in prof)>.15:
        return 'Hard repeating coloured outlines'
    # Sparse pale transmitted-light fields can have extensive flat regions.
    # Look for distributed off-grid landmarks and preserved local detail.
    if how=='distributed texture' and min(s['gray']for s in prof)>.96:
        if (h['anchors']>=20 and h['fine']>.62 and h['detail']>.94 and m.get('stable',0)>.95
          and all(140<s['mean']<224 and s['paper']<.18 and s['active']<.80 for s in prof)):
            return ''
        if (h['anchors']>=10 and h['fine']>.54 and h['detail']>.9 and all(s['entropy']>6. and s['active']>.8 and s['smooth']<.52 for s in prof) and
            all((r[2]-r[0])/(r[3]-r[1])>2.6 for r in h['regions'])):
            return ''
    if all(s['smooth']>.48 and s['constant']>.49 for s in prof) and all(s['dark']<.2 for s in prof):
        return 'Line art, solid colours or a repeated background grid'
    if all(s['smooth']>.32 and s['constant']>.34 and s['dark']<.12 for s in prof):
        if not displaced or m.get('shared',0)>.4 or min(s['color'] for s in prof)>.08:
            return 'Fine variation concentrated along graphic boundaries'
    if same and iou(*boxes)>.2:
        # Small dispersed coloured marks on light paper. Require sufficient
        # high-frequency agreement, not just shared axes or a plotting grid.
        if (iou(*h['regions'])<.02 and h.get('anchors',0)>=14 and h.get('fine',0)>.90
            and h.get('detail',0)>.91 and all(.17<v['paper']<.69 and .16<v['color']<.69
            and v['saturated']>.017 and v['palette']<=3 and v['smooth']<.48 for v in prof)):
            return ''
        if min(s['active'] for s in prof)<.9 or max(s['paper']for s in prof)>.16:return 'Common parent or figure template'
    for s,t in zip(prof,boxes):
        x,y,u,v=t
        if min(u-x,v-y)<33 or max((u-x)/(v-y),(v-y)/(u-x))>5.5:return 'Narrow label or nonphotographic strip'
        if s['dark']>.25 and s['color']>.08:continue
        if s['smooth']>.17 and s['color']>.52 and s['constant']>.19 and s['dark']<.1:
            return 'Smooth colour fills consistent with icons or diagrams'
        if s['smooth']>.24 and s['constant']>.29 and s['edges']>.12 and s['std']>39 and s['paper']<.25:
            return 'Hard outlines on solid fills'
        if not same and s['smooth']>.37 and s['flat']<.22 and s['texture']<2 and s['edges']<.06:
            return 'Low-detail views embedded at different scales. Check equipment and inset labels'
        if s['std']>83 and (s['paper']>.17 or s['dark']>.14):return 'Hard edges on flat background'
        if s['saturated']>.24 and s['hard']>.35 and (s['smooth']>.16 or s['hard']>.52):return 'Flat or saturated graphics'
        if s['palette']>=4 and s['active']<.72:return 'Sparse multicolour drawing'
        if s['paper']>.7 or s['flat']>.82:return 'Flat content dominates'
    partial=m.get('displacement',0.)>.145 and m.get('shared',0.)>.09
    def corner(z,r):
        l,t,u,v=z;x,y,a,b=r
        w=u-l;h=v-t
        return ((a-x)*(b-y)<.075*w*h and min(abs(x-l),abs(a-u))<.06*w and min(abs(y-t),abs(b-v))<.06*h)
    if same and m.get('displacement',1)<.045 and all(corner(z,r)for z,r in zip(boxes,h['regions'])):
        return 'Small corner symbol in the same relative position'
    if m and not partial:
        # Near-congruent views with a strongly conserved component and added
        # colour are common in composites, annotations and map templates.
        channel=m.get('channel_correlation',[0])
        if (max(channel)-min(channel)<.055 and min(channel)>.77 and m.get('changed',1)<.12
            and min(s['active']for s in prof)>.83 and min(s['texture']for s in prof)>3
            and max(s['flat']for s in prof)<.36 and max(s['paper']for s in prof)<.26):
            return ''
        if (m.get('overlay',0)>.012 and m.get('stable',0)>.50 and max(channel)>.72
             and (max(channel)-min(channel)>.09 or m.get('marks',0)>.004)):
            return 'Near-congruent view with additional colour or markings'
        if m.get('stable',0)>.76 and m.get('marks',0)>.002:return 'Common image with local overlays'
        if max(s['mean']for s in prof)<85 and m.get('overlay',0)>.015:return 'Check individual channels against the composite'
        if min(s['flat']for s in prof)>.34 and max(s['color']for s in prof)>.4:return 'Repeated diagram or shared channel'
    if partial and h.get('detail',0)>.8 and h.get('fine',0)>.45:
        if min(s['active']for s in prof)>.52 and max(s['flat']for s in prof)<.73 and min(s['entropy']for s in prof)>3.3:return ''
        if min(s['color']for s in prof)>.18 and max(s['mean']for s in prof)<70:return ''
    if registered and h['anchors']>=28 and h['pixels']>=3500 and h['detail']>.69 and h['fine']>.63:
        if all(v['active']>.33 and v['smooth']<.66 and v['entropy']>4.1 and v['paper']<.18 and v['dark']<.08 for v in prof):return ''
    return classify(h,boxes,prof)

def screen(hits,frames,inputs,scope):
    memo={};status={}
    for h in hits:
        h['fields']=h.get('matched_fields') or assignments(h['regions'],h['labels'],frames)
        if not rough(h):
            h['reason']='Small or isolated feature';continue
        if h['method']in ('registered strip detail','lane texture'):continue
        for j,(name,b) in enumerate(zip(h['labels'],h['regions'])):
            box=h['fields'][j]or b
            status.setdefault(name,set()).add((tuple(b),tuple(box)))
    count=0
    for name,tasks in status.items():
        with Image.open(name)as im:a=rgb(im)
        for b,z in sorted(tasks):
            if (name,b)not in memo:
                x,y,u,v=b
                pic=a[y:v,x:u]
                memo[name,b]=summarize(pic) if min(pic.shape[:2])>=3 else None
            if ('pixel',name,z)not in memo:
                x,y,u,v=z
                pic=a[y:v,x:u]
                if min(pic.shape[:2])>=5 and count<2100:
                    memo['pixel',name,z]=cv.resize(pic,(104,104),interpolation=cv.INTER_AREA)
                    count+=1
        del a
        if sha(Path(name))!=inputs[name]:raise ValueError('Figure changed in triage')
    keep=[]
    scope['printed_labels']={}
    # Restrict OCR to figures with live candidates. Don't process a source
    # workbook or supplementary prose to label a field.
    viable={name for h in hits if 'reason' not in h and h['method'] not in
            ('band texture','registered strip detail','lane texture') for name in h['labels']}
    words=fw.lookup(viable,inputs,scope['printed_labels'])
    for h in hits:
        if 'reason'not in h:
            if h['method'] not in ('registered strip detail','lane texture'):
                h['context_profiles']=[memo.get((p,tuple(z)))for p,z in zip(h['labels'],h['regions'])]
                z=h['fields']
                if all(z):
                    pics=[memo.get(('pixel',p,tuple(b)))for p,b in zip(h['labels'],z)]
                    if all(t is not None for t in pics):
                        h['alignment']=measure(*pics,h,z)
                        if h['method']=='corresponding field detail':
                            h['surrounding_paper']=[
                                surrounding_paper(pic,field,region)
                                for pic,field,region in zip(pics,z,h['regions'])]
                h['words']=[fw.indicators(box or r,r,words.get(name,[]))for name,box,r in zip(h['labels'],z,h['regions'])]
                h['sequence_context']=fw.sequence(words.get(h['labels'][0],[]))
                h['reason']=attested(h,z)
            else:h['reason']=attested(h,h['fields'])
        if h['reason']:scope['context'].append(h)
        else:keep.append(h)
    # Keep original coordinates for independent reproduction of all
    # correspondences. Pool duplicate representations only in the review count.
    groups={}
    for h in keep:
        group=tuple(sorted((label,tuple(r or box)) for label,r,box in zip(h['labels'],h['fields'],h['regions'])))
        h['review_group']=groups.setdefault(group,len(groups)+1)
    for h in scope['context']:
        # Per-pixel histograms and OCR text for rejected candidates need
        # not be duplicated thousands of times in the review log.
        for field in ('context_profiles','stats','tiles','words','supported_tiles'):
            h.pop(field,None)
    scope['triage']=dict(registered=len(hits),review=len(keep),field_pairs=len(groups),field_previews=count,budget_reached=count>=2100,
                         context_by_reason=dict(Counter(r['reason']for r in scope['context'])))
    return keep
