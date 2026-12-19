"""Optional on-device label context. OCR text can defer a lead, never create it."""
import sys,subprocess,shutil,tempfile,json,re
from pathlib import Path
from functools import lru_cache
from read_series import sha

@lru_cache(maxsize=1)
def reader():
    if sys.platform!='darwin' or not Path('/usr/bin/swiftc').is_file():return None
    directory=tempfile.TemporaryDirectory(prefix='local-labels-')
    binary=Path(directory.name)/'labels'
    program=Path(__file__).with_name('figure_words.swift')
    subprocess.run(['/usr/bin/swiftc','-O',str(program),'-o',str(binary)],check=True,
                   stdin=subprocess.DEVNULL,capture_output=True,timeout=150)
    return directory,binary

def lookup(paths,inputs,scope):
    selected=sorted(set(paths))
    scope.update(attempted=len(selected),available=0,omitted=[],engine='on-device printed labels')
    if not selected:return {}
    try:
        program=reader()
        if program is None:
            scope['omitted'].append('No local Apple Vision compiler');return {}
        lines=subprocess.run([str(program[1])]+[str(Path(p).resolve())for p in selected],check=True,
                             capture_output=True,timeout=35*len(selected),stdin=subprocess.DEVNULL).stdout.splitlines()
        if len(lines)!=len(selected):raise ValueError('Incomplete label scan')
        outputs={}
        for p,line in zip(selected,lines):
            if sha(Path(p))!=inputs[p]:raise ValueError('Input changed during label review')
            result=json.loads(line)
            if result.get('error'):scope['omitted'].append([p,'unreadable labels']);continue
            outputs[p]=result['items']
        scope['available']=len(outputs)
        return outputs
    except (ValueError,OSError,subprocess.SubprocessError)as exc:
        scope['omitted'].append(type(exc).__name__)
        return {}

def overlap(r,z):
    x,y,u,v=r;a,b,c,d=z
    return max(0,min(u,c)-max(x,a))*max(0,min(v,d)-max(y,b))

def indicators(area,region,words):
    x,y,u,v=area
    w=u-x;h=v-y
    marks=[];channels=[];text=[];timing=[]
    for obj in words:
        rect=obj['rect'];part=overlap(rect,region)
        s=' '.join(obj['text'].split())[:100]
        if part>0 and len(s)>1:
            text.append((part,s))
        a,b,c,d=rect;t=(a+c)/2;k=(b+d)/2
        if x-.5*w<t<u+.5*w and y-max(110,.8*h)<k<v+.25*h:
            if re.search(r'(?i)\b(?:time|[0-9o]+\s*(?:h|sec|s|min))\b',s):timing.append(s)
        if not (x-.16*w<t<u+.16*w and y-5.5*h<=k<=v+.3*h or
                y-.16*h<k<v+.16*h and x-2.5*w<=t<=u+.25*w):continue
        if re.search(r'\b(?:merge[d]?|composite|overlay|combined|superimposed|overview|zoom|magnified|inset)\b',s,re.I):marks.append(s)
        if re.search(r'\b(?:DAPI|DIC|bright\s*field|Hoechst|GFP|RFP|FITC|DRAQ5|BF|phase|Cy[35])\b',s,re.I):channels.append(s)
    x,y,u,v=region
    return dict(text_fraction=min(1.,sum(t for t,s in text)/max((u-x)*(v-y),1)),text=[s for _,s in sorted(text,reverse=True)[:5]],
                montage=marks[:6],channels=channels[:6],timing=timing[:4])

def sequence(words):
    # Anything from two to several figures may share the same setup.
    times=set()
    for t in words:
        s=' '.join(t['text'].split())
        for n,u in re.findall(r'(?i)(?<![0-9.])([0-9]+(?:[.][0-9]+)?)\s*(s|sec|min|h|hrs?)\b',s):
            times.add((float(n),u.lower()))
    return any(len({n for n,v in times if v==u})>=3 for _,u in times)
