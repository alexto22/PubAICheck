"""Compare explicit panel-level sample counts with visible source data.

Bounded, literal evidence only. Never use correction text, infer that each
row is an independent subject, or assign a discrepancy to a person. An
analysis may have an exclusion rule or a different unit of replication.
"""
from pathlib import Path
import re
from html.parser import HTMLParser
from collections import Counter,defaultdict
from zipfile import ZipFile
import math
from defusedxml import ElementTree as ET
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from raw import archive_ok
from sweep_inputs import columns_and_rows
from reader_access import require_source
from read_series import sha

FIG=r'(?:fig(?:ure)?[.]?\s*)([1-9][0-9]?)'
AMEND=r'(?i)\b(?:erratum|corrigendum|correction to|retracted|previously incorrectly|incorrectly stated|has been corrected|should have read)\b'

class Captions(HTMLParser):
    """Restrict markup to figure captions and emphasis. Never execute content."""
    def __init__(self):
        super().__init__()
        self.inside=False;self.groups=[]
    def handle_starttag(self,tag,attrs):
        if tag=='figure':
            self.inside=True;self.buf=[];self.bold=None;self.skip=False
        if not self.inside:return
        if tag in ('script','style'):self.skip=True
        if tag in ('b','strong'):self.bold=[]
        if tag in ('p','br','figcaption'):self.buf.append(' ')
    def handle_endtag(self,tag):
        if not self.inside:return
        if tag in ('script','style'):self.skip=False
        if tag in ('b','strong') and self.bold is not None:
            self.buf.append(mark(''.join(self.bold)));self.bold=None
        if tag=='figure':
            self.inside=False
            self.groups.append(''.join(self.buf))
    def handle_data(self,data):
        if self.inside and not self.skip:
            if self.bold is not None:self.bold.append(data)
            else:self.buf.append(data)

def mark(text):
    v=text.strip().strip('().,:; ').strip()
    if re.fullmatch(r'[A-Za-z](?:\s*[,–-]\s*[A-Za-z]){0,5}',v) and v.lower() not in ('p','n'):
        return ' ⟦'+v+'⟧ '
    return text
def xmltext(q):
    if len(q)==0:return q.text or ''
    ret=[q.text or '']
    for x in q:
        t=x.tag.split('}')[-1]
        if t=='bold':ret.append(mark(''.join(x.itertext())))
        elif t not in ('xref','graphic','inline-graphic','ext-link'):ret.append(xmltext(x))
        ret.append(x.tail or '')
        if t in ('title','p','label'):ret.append(' ')
    return ''.join(ret)
def captions(p):
    if p.stat().st_size>14_000_000:raise ValueError('Caption source over 14 MB')
    if p.suffix.lower() in ('.xml','.nxml'):
        root=ET.fromstring(p.read_bytes())
        for x in root.iter():
            if x.tag.split('}')[-1]!='fig':continue
            yield ' '.join(xmltext(q) for q in x if q.tag.split('}')[-1] in ('label','caption'))
    else:
        src=Captions()
        src.feed(p.read_text(encoding='utf8'));src.close()
        yield from src.groups

def targets(s):
    ref=re.findall(r'⟦([A-Za-z])⟧',s)
    if len(ref)==2 and re.search(r'⟧\s*[-–]\s*⟦',s):
        l,t=map(ord,[x.upper()for x in ref])
        if 0<=t-l<=8:return [chr(x)for x in range(l,t+1)]
        return []
    return [x.upper()for x in ref]

def parse(raw):
    raw=' '.join(raw.split())
    if re.search(AMEND,raw):return
    m=re.match(r'(?i)^'+FIG+r'(?!\d)',raw)
    if not m:return
    ix=m[1]
    # Match an explicitly typographically separated letter. Avoid using
    # single-letter words in free prose to infer panel boundaries.
    # A common format lists the group sizes for several earlier panels
    # together. An explicit trailing reference supersedes proximity.
    toks=list(re.finditer(r'(?i)(?<!\w)n\s*=\s*(\d{1,3})(?!\d|[.,]\d|\s*(?:[-–—/~−]|and |,\s*\d|to\s+\d))',raw))
    assigned=[]
    for ixnum,entry in enumerate(toks):
        tail=raw[entry.end():toks[ixnum+1].start()if ixnum+1<len(toks)else None][:100]
        r=re.match(r'(?i)\s*(?:biological(?:ly)?(?: independent)?|independent)\s+(?:samples?|replicates?|experiments?|mice|animals?|subjects?)\s*(?:in|for|from|per)\s*(?:panels?\s*)?[(]?\s*(⟦[a-z]⟧(?:\s*[-–,]\s*⟦[a-z]⟧){0,6})',tail)
        if not r:continue
        value=int(entry[1])
        if 3<=value<=180:
            assigned.extend((ix+p,value)for p in targets(r[1]))
    if assigned:
        yield from assigned
        return
    pieces=re.split('⟦([^⟧]+)⟧',raw[m.end():])
    for letter,body in zip(pieces[1::2],pieces[2::2]):
        if len(letter)>1:continue
        if re.search(r'^[ )]*[,.–—-]',body.strip())and not body.strip().startswith(', '):continue
        if re.search(r'(?i)\b(?:representative (?:of|from)|technical replicates?|pooled|except|per (?:animal|patient|mouse|experiment)|individual (?:cells|fields))\b',body):continue
        values=re.findall(r'(?i)(?<!\w)n\s*=\s*(\d{1,3})(?!\d|[.,]\d|\s*(?:[-–—/~−]|and |,\s*\d|to\s+\d))',body)
        if len(values)!=1:continue
        if len(re.findall(r'(?i)(?<!\w)n\s*=',body))!=1:continue
        expected=int(values[0])
        if not 2<=expected<=180:continue
        if not re.search(r'(?i)\b(?:biological(?:ly)?(?: independent)? (?:replicates?|samples?|experiments?|repeats?)|independent (?:samples?|replicates?|experiments?|animals?|mice|donors?|patients?|subjects?|measurements?|repeats?)|(?:animals?|mice|donors?|patients?|subjects?|samples?) (?:in|per|for) (?:each )?(?:group|condition))\b',body):continue
        yield ix+letter.upper(),expected

def panel(s):
    m=re.fullmatch(r'(?i)\s*'+FIG+r'[\s._:-]*[\(\[]?([a-z])[\]\)]?[\s:;,.]*',s.strip())
    if m:return m[1]+m[2].upper()
    z=re.match(r'(?i)^\s*'+FIG+r'[\s._:-]*([a-z])(?=\s+[-\w(])',s)
    if z and not re.search(r'(?i)\b(?:and|with|to)\s+(?:fig|[a-z](?:\s|$))',s[z.end():z.end()+12]):
        return z[1]+z[2].upper()
def number(z):
    return isinstance(z,(int,float)) and not isinstance(z,bool) and math.isfinite(z)
def replicate_headers(rows,start,stop):
    """Explicit numbered repeats across columns take priority over row count."""
    for i in range(start,min(stop-1,start+8)):
        columns=[]
        for j,z in enumerate(rows[i]):
            m=re.fullmatch(r'(?i)\s*(?:biological )?(?:rep(?:licate)?|sample|mouse|subject|donor)[._ #:-]*(\d{1,3})\s*',str(z))
            if m:columns.append((j,int(m[1])))
        if len(columns)<4:continue
        groups=[]
        for j,index in columns:
            if index==1:groups.append([])
            if not groups or index!=len(groups[-1])+1 or (index>1 and groups[-1][-1]+1!=j):return []
            groups[-1].append(j)
        if len(groups)<2 or len(set(map(len,groups)))!=1:return []
        r=i+1
        while r<stop and all(j<len(rows[r])and number(rows[r][j])for j,_ in columns):r+=1
        if r==i+1:return []
        if any(j<len(row)and number(row[j])for row in rows[r+1:stop]for j,_ in columns):return []
        return [(get_column_letter(q[0])+str(i+2)+':'+get_column_letter(q[-1])+str(r),len(q))for q in groups]

def numeric_runs(rows,start,stop,reach=9):
    alternate=replicate_headers(rows,start,stop)
    if alternate is not None:return alternate
    for r in rows[start:min(start+4,stop)]:
        if any(isinstance(z,str) and re.fullmatch(r'(?i)\s*(?:time|hours?|min(?:ute)?s?|days?|time ?points?|weeks?|dates?|conc(?:entration)?|dose|age|years?)\s*(?:[(\[].{1,18}[)\]])?',z.strip())for z in r):return []
    spans=[]
    for i in range(start,min(stop,start+reach)):
        now=[j for j,z in enumerate(rows[i]) if number(z)]
        if len(now)<2:continue
        if i+1>=stop:continue
        data=[j for j in now if j<len(rows[i+1]) and number(rows[i+1][j])]
        if len(data)<2:continue
        # Columns need printed labels before the data. A left-hand day,
        # dose, serial number or time point is not a group measurement.
        selected=[]
        for j in data:
            heads=[str(row[j]).strip()for row in rows[max(start,i-3):i] if j<len(row)and isinstance(row[j],str)and row[j].strip()]
            if not heads:continue
            name=heads[-1]
            if re.search(r'(?i)^(?:id|\d+|[nt]|sample(?: id| number)?|day|dose|time|index|group|no\.?|patient|subject|date|concentration)(?:\W|$)|\b(?:sem|sd|stdev|mean|median|error|average|ci|sum|total)\b',name):continue
            if panel(name):continue
            selected.append(j)
        if not 2<=len(selected)<=36:continue
        # Sparse columns under merged headings often encode repeated
        # measurements across rows, not independent samples down them.
        if len(selected)*2<len(data):return []
        for j in selected:
            r=i
            while r<stop and j<len(rows[r]) and number(rows[r][j]):r+=1
            if r==stop and stop<len(rows) and j<len(rows[stop])and number(rows[stop][j]):return []
            if r==len(rows) and r==512:return []
            # A separated second data block makes single-panel mapping
            # ambiguous. Leave the entire case available for manual review.
            if any(j<len(row)and number(row[j])for row in rows[r+1:stop]):return []
            col=get_column_letter(j+1)
            spans.append((col+str(i+1)+':'+col+str(r),r-i))
        break
    return spans

def groups(rows,title,goals):
    tags=[]
    for i,row in enumerate(rows):
        names=[panel(z)for z in row if isinstance(z,str)and len(z)<150]
        simple=re.fullmatch(r'(?i)'+FIG,title.strip())
        if simple and row and isinstance(row[0],str)and re.fullmatch('[A-Za-z]',row[0].strip())and not any(v is not None for v in row[1:]):
            names.append(simple[1]+row[0].strip().upper())
        found=[x for x in names if x]
        if found:tags.append((i,found))
    name=panel(title)
    if not tags and name:tags.append((0,[name]))
    for j,(pos,labels)in enumerate(tags):
        if len(labels)!=1 or labels[0]not in goals:continue
        stop=tags[j+1][0] if j+1<len(tags) else len(rows)
        if stop-pos<4:continue
        cols=numeric_runs(rows,pos,stop)
        if len(cols)<2:continue
        sizes=Counter(n for _,n in cols)
        if len(sizes)!=1:continue
        observed=next(iter(sizes))
        if not 2<=observed<=180:continue
        yield labels[0],observed,[a for a,n in cols]
def compare(inputs):
    """One article only. Return unambiguous arithmetic checks and scope."""
    text=[];tables=[];scope=dict(articles=0,legends=0,explicit=0,worksheets=0,skipped=[],conflicts=[],withheld=[])
    for name,h in inputs.items():
        require_source(name);p=Path(name)
        if p.suffix.lower()in ('.nxml','.xml','.html','.htm'):text.append(p)
        elif p.suffix.lower()in ('.xlsx','.xlsm'):tables.append(p)
        else:continue
        if p.is_symlink()or not p.is_file()or sha(p)!=h:raise ValueError('Input changed')
    empty=dict(review=[],checks=[],coverage=scope)
    scope['articles']=len(text)
    if not tables or len(text)!=1:
        scope['skipped'].append('Needs one article and one or more workbooks')
        return empty
    claims=defaultdict(list)
    try:
        for raw in captions(text[0]):
            scope['legends']+=1
            for k,n in parse(raw):claims[k].append(n)
    except Exception as e:
        scope['skipped'].append(str(e)[:120]);return empty
    goals={k:ns[0] for k,ns in claims.items()if len(ns)==1}
    scope['conflicts']=[k for k in claims if k not in goals]
    scope['explicit']=len(goals)
    if not goals:return empty
    mapped=defaultdict(list)
    cells=0
    for p in tables:
        try:
            archive_ok(p)
            w=load_workbook(p,read_only=True,keep_links=False,data_only=True)
            try:
                with ZipFile(p)as z:
                    for s in w:
                        if s.sheet_state!='visible':continue
                        scope['worksheets']+=1
                        if cells>=1800000:
                            scope['skipped'].append([p.name,s.title,'Workbook preview budget reached']);continue
                        ri,ci=columns_and_rows(s,z)
                        if ri or ci:
                            scope['withheld'].append([p.name,s.title,'Hidden rows or columns']);continue
                        s.reset_dimensions();rows=[]
                        for i,row in enumerate(s.iter_rows(values_only=True,max_col=112,max_row=513)):
                            if i==512:
                                scope['withheld'].append([p.name,s.title,'First 512 rows only']);break
                            values=list(row)
                            while values and values[-1] is None:values.pop()
                            rows.append(values);cells+=len(values)
                        for key,size,ranges in groups(rows,s.title,goals):
                            mapped[key].append(dict(panel=key,article=text[0].name,workbook=p.name,sheet=s.title,
                                stated=goals[key],observed=size,ranges=ranges))
            finally:w.close()
        except Exception as exc:scope['skipped'].append([p.name,str(exc)[:120]])
    for p in tables+text:
        if sha(p)!=inputs[str(p)]:raise ValueError('Input changed during comparison')
    checks=[];review=[]
    for key,items in sorted(mapped.items()):
        if len(items)!=1:
            scope['conflicts'].append(key);continue
        rec=items[0]
        gap=rec['stated']-rec['observed']
        rec['direction']='across explicitly numbered columns'if any(re.findall('[A-Z]+',a)[0]!=re.findall('[A-Z]+',a)[1]for a in rec['ranges'])else 'down labelled columns'
        rec['state']='agrees' if gap==0 else 'check units'
        if gap and min(rec['stated'],rec['observed'])>=3 and abs(gap)<=max(2,.34*rec['stated']) and rec['stated']!=rec['observed']*len(rec['ranges']):
            rec['state']='verify n'
            review.append(rec)
        checks.append(rec)
    return dict(review=review,checks=checks,coverage=scope)

if __name__=='__main__':
    import argparse,json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('article',type=Path)
    parser.add_argument('tables',type=Path,nargs='+')
    parser.add_argument('--out',type=Path,required=True)
    opt=parser.parse_args()
    inputs={str(f):sha(f) for f in [opt.article,*opt.tables]}
    data=dict(inputs=inputs,**compare(inputs))
    with opt.out.open('x',encoding='utf-8') as f:json.dump(data,f,ensure_ascii=False,indent=1,allow_nan=False)
