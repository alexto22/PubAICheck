"""Corroborate a three-cell run by its adjacent column, never by rank alone."""
from openpyxl.utils import get_column_letter

LIMIT=20000

def span(site,column):
    path,title,i,j=site
    c=get_column_letter(j+column)
    return dict(source=path,sheet=title,cells=f'{c}{i}:{c}{i+2}')


class NeighborPairs:
    def __init__(self):
        self.memo={}
        self.kept=[]
        self.checked=0
        self.capped=False
        self.seen=set()

    def add(self,path,title,rows,first):
        for i in range(min(1200,len(rows)-2)):
            group=rows[i:i+3]
            for j in range(min(80,min(map(len,group))-1)):
                if self.checked>=LIMIT:
                    self.capped=True
                    return
                vals=tuple(a for row in group for a in row[j:j+2])
                if None in vals:continue
                self.checked+=1
                if len(set(vals))!=6 or sum(abs(v*10-round(v*10))>1e-8 for v in vals)<4:continue
                # An axis, fixed increment, or repeated binary/control column
                # cannot corroborate a measurement.
                if any(abs((x-z)-2*(x-y))<1e-8 for x,y,z in (vals[::2],vals[1::2])):continue
                site=(path,title,first+i,j+1)
                old=self.memo.setdefault(vals,site)
                if old==site or (old[:2]==site[:2] and abs(old[2]-site[2])<3 and abs(old[3]-site[3])<2):continue
                origin=old[:2]+site[:2]+(site[2]-old[2],old[3],site[3])
                if origin in self.seen:continue
                if len(self.kept)>=20:
                    self.capped=True
                    return
                self.seen.add(origin)
                runs=[dict(a=span(old,c),b=span(site,c),values=list(map(float,vals[c::2])))for c in (0,1)]
                self.kept.append(dict(columns=runs,identical=6,
                    use='Two adjacent columns repeat in the same order. Check whether they refer to the same samples.'))
        if len(rows)>1202 or any(len(row)>81 for row in rows[:1202]):self.capped=True

    def finish(self):
        return dict(checked=self.checked,limited=self.capped,blocks=self.kept,
                    scope='Exact three-row by two-column measurement blocks. One example per aligned column pair. Related ranges are grouped as one review item.')
