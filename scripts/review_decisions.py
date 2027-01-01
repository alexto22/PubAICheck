"""Validate the review trace. Does not judge whether a finding is true."""
import json,sys
from pathlib import Path
def check(rows,decisions,findings):
    ids=[r['id'] for r in rows]
    if len(set(ids))!=len(ids) or set(ids)!=set(decisions):raise ValueError('Missing or unknown focus ID')
    for i,d in decisions.items():
        if d.get('status') not in ('report','explained','unresolved','unavailable'):raise ValueError(i+' status')
        if not all(isinstance(d.get(k),str) and d[k].strip()for k in ('evidence','alternative')):raise ValueError(i+' reasoning')
        if d['status']=='report':
            n=d.get('index')
            if type(n)!=int or not 0<=n<len(findings):raise ValueError(i+' index')
            claim=d.get('claim')
            if not isinstance(claim,str) or not claim.strip() or claim!=findings[n].get('issue'):raise ValueError(i+' claim must match the final issue')
        elif d.get('index') is not None:raise ValueError(i+' unexpected index')

def first_pass(record):
    """Preserve independent concerns even when absent from detector priorities."""
    rows=[]
    for lane in ('images','numbers'):
        part=record[lane]
        if not isinstance(part.get('coverage'),str) or not part['coverage'].strip():
            raise ValueError(lane+' needs a coverage statement')
        if not isinstance(part.get('concerns'),list):raise ValueError(lane+' concerns')
        for index,text in enumerate(part['concerns'],1):
            if not isinstance(text,str) or not text.strip():raise ValueError(lane+' blank concern')
            rows.append(dict(id='first-'+lane+'-'+str(index),observation=text))
    return rows

if __name__=='__main__':
    args=[json.loads(Path(p).read_bytes())for p in sys.argv[1:]]
    if len(args) not in (3,4):raise ValueError('review.json decisions.json final.json [first.json]')
    rows,decisions,report=args[:3]
    if len(args)==4:
        preserved=first_pass(args[3])
        for row in preserved:
            if decisions.get(row['id'],{}).get('observation')!=row['observation']:
                raise ValueError(row['id']+' must retain original observation')
        rows=rows+preserved
    check(rows,decisions,report['findings'])
