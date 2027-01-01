"""Bounded within-page comparisons for data panels separated by white space."""
import cv2 as cv
import numpy as np
import pypdfium2 as pdf
from pathlib import Path

def render(page):
    scale=min(3.,1800/max(page.get_size()))
    bitmap=page.render(scale=scale)
    try:return bitmap.to_pil().convert('RGB').copy()
    finally:bitmap.close()

def picture(path,number):
    with pdf.PdfDocument(str(path)) as doc:
        page=doc[number-1]
        try:return render(page)
        finally:page.close()

def boxes(g):
    mask=(g<238).astype('uint8')
    solid=cv.morphologyEx(mask,cv.MORPH_OPEN,np.ones((4,4),np.uint8))
    contours=cv.findContours(solid,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]
    regions=[]
    for c in contours:
        x,y,w,h=cv.boundingRect(c)
        if min(w,h)<18 or max(w,h)<70 or w*h<2700:continue
        if cv.contourArea(c)<.52*w*h:continue
        if g[y:y+h,x:x+w].std()<7:continue
        regions.append((x,y,w,h))
    return sorted(regions,key=lambda r:(-r[2]*r[3],r[1],r[0]))

def pairs(g,scope):
    areas=boxes(g)
    if len(areas)>48:scope['region_caps']+=1
    regions=areas[:48]
    for i,(x,y,w,h) in enumerate(regions):
        dx,dy=max(3,w//10),max(3,h//10)
        a=g[y+dy:y+h-dy,x+dx:x+w-dx]
        if a.std()<7:continue
        for l,t,u,v in regions[i+1:]:
            if abs(w-u)>.12*w or abs(h-v)>.18*h:continue
            if x<l+u and l<x+w and y<t+v and t<y+h:continue
            b=g[t:t+v,l:l+u]
            if any(j<k for j,k in zip(b.shape,a.shape)):continue
            _,score,_,(sx,sy)=cv.minMaxLoc(cv.matchTemplate(b,a,cv.TM_CCOEFF_NORMED))
            if score<.92:continue
            z=b[sy:sy+a.shape[0],sx:sx+a.shape[1]]
            def detail(p):
                f=p.astype(np.float32)
                return f-cv.GaussianBlur(f,(0,0),2.)
            r,s=detail(a),detail(z)
            if min(r.std(),s.std())<2:continue
            fine=float(cv.matchTemplate(r,s,cv.TM_CCOEFF_NORMED)[0,0])
            if fine<.67:continue
            yield dict(method='PDF panel detail',regions=[[x,y,x+w,y+h],[l,t,l+u,t+v]],
                       detail=score,fine=fine,review_note='Check shared controls, labels and adjacent sections.')

def search(inputs):
    scope=dict(pages=0,region_caps=0,gaps=[],hits=0)
    hits=[]
    for path in sorted(inputs):
        if Path(path).suffix.lower()!='.pdf':continue
        try:
            with pdf.PdfDocument(str(path)) as doc:
                for i in range(len(doc)):
                    if scope['pages']>=80 or len(hits)>=64:
                        scope['gaps'].append([path,i+1,'page or match budget reached'])
                        break
                    page=doc[i]
                    try:
                        scope['pages']+=1
                        if not any(page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE])):continue
                        gray=np.asarray(render(page).convert('L'))
                        for hit in pairs(gray,scope):
                            hit.update(labels=[path,path],pdf_page=i+1)
                            hits.append(hit)
                            if len(hits)>=64:
                                scope['gaps'].append([path,i+1,'match cap'])
                                break
                    except (ValueError,RuntimeError,cv.error,pdf.PdfiumError) as e:
                        scope['gaps'].append([path,i+1,str(e)[:120]])
                    finally:page.close()
        except (ValueError,RuntimeError,OSError,pdf.PdfiumError) as e:
            scope['gaps'].append([path,0,str(e)[:120]])
    scope['hits']=len(hits)
    return hits,scope
