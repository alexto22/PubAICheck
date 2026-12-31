"""Review leads only. Never change a reported measurement."""
import re
from statistics import median
from math import sqrt, isfinite

# Only compare named outcomes conventionally reported on a 100-point scale.
# Differences and confidence bounds can legitimately be small.
NUM=r'[-+]?\d+(?:\.\d+)?'
ROW=re.compile(r'([A-Za-z][A-Za-z0-9 :/-]{1,65})[‡†§*]*\s+(\d+)\s*\(\d+\)\s+(\d+)\s*\(\d+\)\s+('+NUM+r')\s*\(('+NUM+r')\s+to\s+('+NUM+r')\)',re.I)
def outcomes(text):
    for tab in re.split(r'(?i)\bTable\s+(?=\d+\s+[A-Za-z])',text.replace('−','-')):
        rows=[]
        hagos=False
        for m in ROW.finditer(tab):
            label=m[1].strip()
            if 'HAGOS' in tab[max(0,m.start()-25):m.end(1)]:
                hagos=True
            if not (re.search(r'\b(?:iHOT(?:-\d+)?|NAHS|HOS sports subscale|EQ[- ]?5D(?:-\dL)? VAS|HAGOS\b.*)$',label,re.I)
                    or hagos and label.lower() in ('pain','activities of daily living','sport','participation in physical activities','quality of life')):
                continue
            a,b,v,lo,hi=map(float,m.groups()[1:])
            if min(a,b)>=20 and lo<v<hi and all(map(isfinite,(a,b,v,lo,hi))):
                rows.append((label,v,lo,hi,(hi-lo)/sqrt(1/a+1/b)))
        if len(rows)<5: continue
        typical=median(r[-1] for r in rows)
        for label,v,lo,hi,width in rows:
            if max(abs(lo),abs(hi))<=10 and 0.045<=width/typical<=0.2:
                yield dict(outcome=label,estimate=v,interval=[lo,hi],peer_count=len(rows)-1,
                           relative_width=round(width/typical,3),table_start=tab[:60],
                           review='Check 0–10 versus 0–100 units. Sample-size adjusted interval width is unusually small among comparable scales. Verify raw scoring and model precision before rescaling.')

def baseline(previous,row,n):
    if not previous or len(row)<8 or not re.search(r'(?i)\b(weight|mass|volume|size|growth)\b.*%',row[0]):return
    if not re.fullmatch(r'(?i)(weeks?|days?|months?|hours?|time)',previous[1].strip()) or not re.fullmatch(r'0(?:\.0+)?',row[1]):return
    values=[float(x)for x in row[2:] if re.fullmatch(NUM,x) and 0<float(x)<200]
    if len(values)<6 or not 80<median(values)<120 or len(set(values))<3:return
    off=sum(abs(x-100)>1 for x in values)
    if off<len(values)/2:return
    yield_data=dict(row=n,measure=row[0],time=previous[1],nonzero=len(values),away_from_100=off,
                    range=[min(values),max(values)],review='Check for a shared denominator instead of each subject’s starting value. At time zero, individual normalization should give 100%. A group reference may be intentional.')
    return yield_data

def axes(im):
    """Repeated minus-prefixed labels at both ends of adjacent centred plots."""
    import cv2
    import numpy as np
    if min(im.size)<150 or max(im.size)>3200:return
    ink=(np.asarray(im.convert('L'))<150).astype('uint8')
    flat=ink & (1-cv2.dilate(ink,np.array([[1],[0],[1]],dtype="uint8")))
    _,_,stats,_=cv2.connectedComponentsWithStats(flat)
    if len(stats)>50000:return
    marks={}
    for x,y,w,h,area in stats[1:].tolist():
        if not (2<=w<=10 and w>=2*h and area>=w*h*.8 and y>w and x+6*w<im.width):continue
        if ink[y-w:y+w+1,x:x+w].sum()!=area or x<w or ink[y-w:y+w+1,x-w:x].any():continue
        patch=ink[y-w:y+w+1,x+w:x+6*w]
        if patch.sum()>=w*w*2:marks.setdefault((y,w),[]).append(x)

    for (y,w),xs in marks.items():
        xs=sorted(xs)
        for a,c,d in zip(xs,xs[1:],xs[2:]):
            b=a+d-c
            if not any(ink[y,x:x+w].all() and ink[y-w:y+w+1,x:x+w].sum()==w and not ink[y-w:y+w+1,x-w:x].any() for x in range(b-w,b+w+1)):continue
            if not (25*w<b-a<120*w and 6*w<c-b<(b-a)*.6):continue
            if not all(ink[y-w:y+w+1,(l+r)//2-3*w:(l+r)//2+3*w].sum()>3*w*w for l,r in [(a,b),(c,d)]):continue
            yield dict(y=y,x=[a,b,c,d],review='Both ends of neighbouring axes appear to have minus signs. Inspect the tick labels and verify the span against the plotting window. Pixel shapes cannot establish the correct range.')
            return

def sheet_leads(a,name,sheet):
    visible,hidden_rows,hidden_cols=a.formulas.visibility.get(name+'::'+sheet.title,(False,set(),set()))
    if not visible:return
    if (sheet.max_row or 0)>2000 or (sheet.max_column or 0)>150:
        a.skip('baseline',name+'::'+sheet.title,'Outside small-sheet review limit')
        return
    prev=None
    for n,r in enumerate(sheet.iter_rows(values_only=True),1):
        if n>2000 or len(r)>150:
            a.skip('baseline',name+'::'+sheet.title,'Small-sheet review truncated')
            break
        if n in hidden_rows:
            prev=None
            continue
        row=[str(v).strip() if i not in hidden_cols and v is not None else '' for i,v in enumerate(r,1)]
        if len(row)>1 and prev and len(prev)>1:
            lead=baseline(prev,row,n)
            if lead:a.scale_leads.append(('baseline denominator',[name,sheet.title],lead))
        prev=row

def text_leads(a,p):
    if p.stat().st_size>2000000:
        a.skip('scale review',str(p),'Text over 2 MB')
        return
    for lead in outcomes(' '.join(p.read_text(encoding='utf-8').split())):
        a.scale_leads.append(('outcome scale',[str(p),lead['outcome']],lead))

def image_leads(a,name,im):
    for lead in axes(im):
        a.scale_leads.append(('axis endpoints',[name],lead))
