"""Create an after-first-pass index from existing scanner evidence, never from answer keys."""
from pathlib import Path
import json,hashlib,sys
from collections import defaultdict
from functools import lru_cache
import numpy as np
import cv2
from PIL import Image,ImageDraw
from strip_profile import features
from field_context import matrix
from field_rescue import similarity

def digest(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()

def representative(matches,ids):
    def strength(i):
        h=matches[i]
        return ('second_check' in h, 'source_to_target' in h and 'preview_scales' in h,
                'thirds' in h and 'shape' in h, float(h.get('fine') or h.get('detail') or 0))
    return max(ids,key=strength)

def select(matches,limit=6):
    groups=defaultdict(list)
    for i,h in enumerate(matches):
        groups[(h.get('pdf_page'),tuple(sorted(zip(h['labels'],map(tuple,h['regions'])))))].append(i)
    def rank(ids):
        checks=[matches[i]for i in ids]
        return (any('second_check'in x or 'thirds'in x and 'shape'in x for x in checks),
                len({x['method']for x in checks})>1,
                any(x.get('priority')=='first'for x in checks),
                max(float(x.get('fine')or x.get('detail')or 0)for x in checks))
    order=sorted(groups.values(),key=rank,reverse=True)
    chosen=[];seen=set()
    for ids in order:
        tag=matches[representative(matches,ids)]['method']
        if any(rank(ids)[:2]) or tag not in seen:
            chosen.append(ids);seen.add(tag)
        if len(chosen)==limit:break
    return (chosen+[g for g in order if g not in chosen])[:limit]

def name(x):return x.replace(chr(92),'/').split('/')[-1]

def off_overlay(a,b,valid):
    """Sensitivity check only. Bright neutral pixels can also be genuine signal."""
    bright=lambda im:(im.min(axis=2)>=170)&(np.ptp(im,axis=2)<=70)
    blocked=cv2.dilate((bright(a)|bright(b)|~valid).astype('uint8'),np.ones((5,5),'uint8'))
    keep=blocked==0
    def corr(x,y):
        if len(x)<64 or min(x.std(),y.std())<1:return None
        return round(float(np.corrcoef(x,y)[0,1]),3)
    x,y=[cv2.cvtColor(im,cv2.COLOR_RGB2GRAY)for im in (a,b)]
    return dict(fraction_retained=round(float(keep.sum())/int(valid.sum()),3) if valid.any() else None,overlap=int(valid.sum()),remaining=int(keep.sum()),gray_before=corr(x[valid],y[valid]),gray_after=corr(x[keep],y[keep]))

def card(paths,h,file):
    boxes=h.get('second_check',{}).get('expanded_regions',h['regions'])
    if 'pdf_page' in h:
        from pdf_pairs import picture
        pics=[picture(paths[0],h['pdf_page'])]*2
    else:pics=[getpic(p)for p in paths]
    canvas=Image.new('RGB',(840,386),'white');pen=ImageDraw.Draw(canvas)
    def place(im,x,y,w,h):
        ratio=min(w/im.width,h/im.height)
        W,H=max(1,round(im.width*ratio)),max(1,round(im.height*ratio))
        canvas.paste(im.resize((W,H),Image.Resampling.NEAREST),(x+(w-W)//2,y+(h-H)//2))
    for i,(pic,box) in enumerate(zip(pics,boxes)):
        x,y,r,b=box
        pad=max(60,min(160,r-x))
        l,t=max(x-pad,0),max(y-85,0)
        context=pic.crop((l,t,min(r+pad,pic.width),min(b+85,pic.height)))
        ImageDraw.Draw(context).rectangle((x-l-2,y-t-2,r-l+1,b-t+1),outline='#fa5630',width=2)
        pen.text((10+420*i,2),'AB'[i]+'   '+str(box),'black')
        place(context,i*420+5,20,410,165)
        place(pic.crop(tuple(box)),i*420+5,188,410,90)
    extra={}
    if 'source_to_target'in h and 'preview_scales'in h:
        x,y,r,b=boxes[0];L,T,R,B=boxes[1];M=matrix(h)
        yy,xx=np.mgrid[y:b,x:r].astype('float32')
        u,v=[(row[0]*xx+row[1]*yy+row[2]).astype('float32') for row in M[:2]]
        aligned=cv2.remap(np.asarray(pics[1]),u,v,cv2.INTER_LINEAR)
        valid=(u>=L)&(v>=T)&(u<R)&(v<B)&(u>=0)&(v>=0)&(u<pics[1].width)&(v<pics[1].height)
        extra['bright_neutral_mask']=off_overlay(np.asarray(pics[0].crop((x,y,r,b))),aligned,valid)
        aligned[~valid]=255
        pen.text((8,279),'A original / B mapped to A using saved transform (white outside overlap)','black')
        place(pics[0].crop((x,y,r,b)),5,296,410,88)
        place(Image.fromarray(aligned),425,296,410,88)
    elif h['method']=='aligned band profiles':
        rows=[features(np.asarray(pic.convert('L')),box)for pic,box in zip(pics,boxes)]
        if all(z is not None for z in rows):
            pen.text((8,280),'Band position after linear tilt removal. A blue / B orange. Same vertical scale.','black')
            scale=35/max(1,max(np.max(abs(z[2]))for z in rows))
            for z,color in zip(rows,['#18489b','#e76d22']):
                pen.line([(10+815*i/(len(z[2])-1),340+float(y)*scale)for i,y in enumerate(z[2])],fill=color,width=2)
    else:
        a,b=[np.array(p.crop(tuple(r)).convert('L'),dtype=float) for p,r in zip(pics,boxes)]
        if a.shape==b.shape and min(a.shape)>6:
            dx=min(5,a.shape[1]//5)
            extra['direct_gray_and_horizontal_controls']=[similarity(a,b),similarity(a[:,dx:],b[:,:-dx]),similarity(a[:,:-dx],b[:,dx:])]
            pen.text((8,290),'Direct grayscale agreement and two horizontal shifts: '+str(extra['direct_gray_and_horizontal_controls']),'black')
    canvas.save(file)
    return extra

@lru_cache(maxsize=2)
def getpic(p):
    with Image.open(p)as im:return im.convert('RGB')

def make(reader,scan,out):
    if out.exists():raise FileExistsError(out)
    f=json.loads((scan/'fields/fields.json').read_bytes())
    a=json.loads((scan/'audit/audit.json').read_bytes())
    out.mkdir(exist_ok=False)
    files=defaultdict(list)
    for p in reader.rglob('*'):
        if p.is_file() and not p.is_symlink():files[p.name].append(p)
    rows=[];matches=f['panel_matches']
    groups=select(matches,limit=len(matches)) if matches else []
    pdf_groups=[g for g in groups if 'pdf_page' in matches[g[0]]]
    ordinary=[g for g in groups if 'pdf_page' not in matches[g[0]]]
    for ids in ordinary[:6]+pdf_groups[:8]:
        index=representative(matches,ids);h=matches[index];key='I'+str(ids[0])
        data={k:h[k]for k in ('regions','review_note','detail','fine','shape','edges','thirds','second_check','initial_deferral','anchors','flipped','orientation')if k in h}
        data.update(id=key,source_index=index,files=list(map(name,h['labels'])),checks=[matches[i]['method'] for i in ids],indices=ids)
        if 'pdf_page' in h:
            data['pdf_page']=h['pdf_page']
            data['files']=[n+' page '+str(h['pdf_page']) for n in data['files']]
        paths=[]
        for n in h['labels']:
            candidates=[p for p in files[name(n)] if digest(p)==f['inputs'].get(n)]
            if len(candidates)!=1:break
            paths.append(candidates[0])
        if len(paths)==2:
            data.update(card(paths,h,out/(key+'.png')))
        else:data['gap']='Check the original manually. Image unavailable or ambiguous.'
        rows.append(data)
    for h in a['signals']:
        if h['test'].startswith('Review /'):
            rows.append(dict(id=h['id'],locations=list(map(name,h['locations'])),check=h['test'],evidence=h['details']))
    from review_numbers import augment
    rows=augment(rows,a["signals"])
    (out/'review.json').write_text(json.dumps(rows,indent=1,ensure_ascii=False),encoding='utf8')
    return len(rows)
if __name__=='__main__':print(make(*map(Path,sys.argv[1:])))
