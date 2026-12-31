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
if __name__=='__main__':
    rows,decisions,report=[json.loads(Path(p).read_bytes())for p in sys.argv[1:]]
    check(rows,decisions,report['findings'])
