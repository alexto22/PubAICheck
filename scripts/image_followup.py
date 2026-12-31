"""Append bounded checks after the original gallery. Keep previous indices stable."""
import time
import cv2 as cv
from PIL import Image
import strip_profile,row_fragments,round_fields,patch_reuse,gel_geometry
from multipanel import iou

def same(a,b):
    if a.get('orientation')!=b.get('orientation') or a.get('angle_ccw',0)!=b.get('angle_ccw',0):return False
    for order in (1,-1):
        if a['labels']==b['labels'][::order] and min(iou(r,s) for r,s in zip(a['regions'],b['regions'][::order]))>.6:
            return True
    return False

def scan(names,hits,scope):
    start=time.monotonic()
    added=[]
    logs=scope['image_followup']={}
    modules=[round_fields,gel_geometry,row_fragments,patch_reuse,strip_profile]
    for mod in modules:
        route=mod.__name__
        log=logs[route]=dict(added=0,linked=0,items={})
        batches=[list(names)] if mod is round_fields else [[n]for n in names]
        for batch in batches:
            if time.monotonic()-start>=70:
                scope['gaps'].append([route,'Supplementary image check reached its time limit'])
                break
            raw=[]
            try:
                mod.scan(batch,raw,log['items'])
            except (ValueError,cv.error,OSError,Image.DecompressionBombError) as ex:
                scope['gaps'].append([batch,route,str(ex)[:120]])
                continue
            state=log['items'] if mod is round_fields else log['items'][batch[0]]
            if state.get('limited'):
                scope['gaps'].append([batch,route,'Candidate or output limit reached'])
            for h in raw:
                previous=next((p for p in added if same(h,p)),None)
                if previous:
                    previous.setdefault('supporting_checks',[]).append(h)
                    log['linked']+=1
                else:
                    log['added']+=1
                    added.append(h)
    hits.extend(added)
