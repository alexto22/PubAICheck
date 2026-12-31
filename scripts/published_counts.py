"""Check printed counts against explicit denominators in original JATS tables."""
from pathlib import Path
import re
from defusedxml import ElementTree as ET
from reader_access import require_source

# Do not parse thousands separators as decimal points or impute a denominator.
RATIO=re.compile(r'^(\d{1,8})\s*(?:/\s*(\d{1,8}))?\s*\(\s*(\d{1,3}(?:\.\d{1,4})?)\s*(%?)\s*\)$')
HEADER=re.compile(r'(?i)\bN\s*=\s*(\d{1,8})\b')

def tag(e):
    return e.tag.rsplit('}',1)[-1]

def text(e):
    return ' '.join(''.join(e.itertext()).split())

def check_table(t,where):
    """Use only unambiguous headers, no merged cells or censored percentages."""
    rows=[]
    for tr in t.iter():
        if tag(tr)!='tr':continue
        if len(rows)>=500:return [],'row limit'
        cells=[c for c in tr if tag(c) in ('td','th')]
        if not cells:continue
        if any(c.get('rowspan','1')!='1' or c.get('colspan','1')!='1' for c in cells):
            return [],'merged cells'
        rows.append([text(c)[:256] for c in cells])
    if len(rows)<2 or len(rows[0])>80 or any(len(r)!=len(rows[0])for r in rows):return [],'irregular or empty'
    results=[]
    explicit=any(re.search(r'(?i)\bn\s*\(\s*%\s*\)',r[0]) for r in rows)
    for j,header in enumerate(rows[0][1:],1):
        ns=HEADER.findall(header)
        den=int(ns[0]) if len(ns)==1 else None
        trials=[]
        for i,row in enumerate(rows[1:],2):
            m=RATIO.fullmatch(row[j])
            if not m:continue
            n,k,p,percent=m.groups()
            if not percent and not explicit:continue
            size=int(k) if k else den
            if not size:continue
            expected=100*int(n)/size
            margin=.5*10**-len(p.partition('.')[2])+1e-7
            ok=abs(float(p)-expected)<=margin and int(n)<=size and float(p)<=100
            trials.append((ok,k,dict(**where,row=i,column=j+1,heading=header,label=row[0],
                    printed=row[j],denominator=size,expected_percent=round(expected,6),
                    use='Check the denominator, missing observations and weighting before interpreting the difference.')))
        # A header N need not apply to every row. Require independent support
        # in the same column and keep explicitly printed fractions separate.
        agree=sum(ok for ok,k,h in trials if not k)
        count=sum(not k for ok,k,h in trials)
        for ok,k,h in trials:
            if not ok and (k or (agree>=3 and agree>=.70*count)):
                results.append(h)
    return results,None

def scan(inputs):
    out=dict(review=[],gaps=[],tables=0)
    for name in inputs:
        p=Path(name)
        if p.suffix.lower() not in ('.xml','.nxml'):continue
        require_source(name)
        if p.stat().st_size>14_000_000:
            out['gaps'].append([name,'over 14 MB'])
            continue
        try:
            root=ET.fromstring(p.read_bytes())
        except ValueError as exc:
            out['gaps'].append([name,str(exc)[:130]])
            continue
        except ET.ParseError as exc:
            out['gaps'].append([name,str(exc)[:130]])
            continue
        if tag(root)!='article':continue
        for wrap in root.iter():
            if tag(wrap)!='table-wrap':continue
            label=next((text(c)[:96] for c in wrap if tag(c)=='label'),wrap.get('id',''))
            for t in wrap.iter():
                if tag(t)!='table':continue
                if out['tables']>=120 or len(out['review'])>=80:
                    out['gaps'].append([name,'table or review limit'])
                    return out
                out['tables']+=1
                items,why=check_table(t,dict(source=name,table=label,table_number=out['tables']))
                if why:out['gaps'].append([name,label,why])
                room=80-len(out['review'])
                if len(items)>room:out['gaps'].append([name,label,'review limit'])
                out['review'].extend(items[:room])
    return out
