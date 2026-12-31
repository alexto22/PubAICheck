"""Add a separate numeric queue to an existing review. Never changes detector output."""
from pathlib import Path
import json,sys,re,math

def name(x):
    path,sep,cell=x.partition('::')
    return path.replace(chr(92),'/').split('/')[-1]+sep+cell

def repeats(signals,limit=6):
    ranked=[]
    for h in signals:
        if h.get('test') not in {'ordered series repeated','ordered block repeated','short ordered column match','repeated block in a series'}:continue
        loc=list(dict.fromkeys(h.get('locations',[])))
        if len(loc)<2 or any('!' not in x for x in loc):continue
        d=h.get('details',{})
        values=[float(x) for x in (d.get('first_values') or []) if isinstance(x,(int,float)) and math.isfinite(x)]
        distinct=d.get('distinct') or len(set(values))
        if distinct and distinct<=2:continue
        varying=len(values)>=3 and len({round(b-a,7) for a,b in zip(values,values[1:])})>1
        fractional=len({x for x in values if not x.is_integer()})
        same=len({x.rsplit('!',1)[0] for x in loc})==1
        score=(varying and fractional>=3, same, len(loc)==2, varying, min(distinct,12))
        row=dict(id=h['id'],locations=list(map(name,loc)),check=h['test'],evidence=dict(first_values=values[:10],distinct=distinct,occurrences=d.get('occurrences',len(loc))))
        ranked.append((score,loc[0].rsplit('!',1)[0],tuple(sorted(loc)),row))
    ranked.sort(key=lambda x:x[0],reverse=True)
    used=set();sheets=set();out=[];extra=[]
    for score,sheet,key,row in ranked:
        if key in used:continue
        used.add(key)
        (out if sheet not in sheets and score[0] else extra).append(row)
        sheets.add(sheet)
    return (out+extra)[:limit]

def augment(rows,signals):
    seen={x['id'] for x in rows}
    return rows+[x for x in repeats(signals) if x['id'] not in seen]

if __name__=='__main__':
    audit,old,new=map(Path,sys.argv[1:])
    rows=augment(json.loads(old.read_bytes()),json.loads(audit.read_bytes())['signals'])
    with new.open('x',encoding='utf8')as fp:json.dump(rows,fp,ensure_ascii=False,indent=1)
