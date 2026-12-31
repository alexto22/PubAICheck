"""Locate exact shared cells. A duplicated number need not mean a duplicated sample.

This supplements the long 1-D linkage scan with local 2-D neighborhoods and short
irregular runs. No rounding, estimates of chance, or claim about intent. Store all
paired addresses so a reviewer can check controls and derived quantities directly.
"""
import re
from collections import Counter
from openpyxl.utils import get_column_letter as letter

MAX_KEYS=85000
MAX_REPORTED=120


def address(row,col):
    return letter(col)+str(row)


def useful(seq):
    return len(set(seq))>=5 and sum(x!=int(x)for x in seq)>=4 and any(a<b for a,b in zip(seq,seq[1:])) and any(a>b for a,b in zip(seq,seq[1:]))


class Index:
    def __init__(self):
        from short_blocks import NeighborPairs
        self.neighbors=NeighborPairs()
        self.cache={}
        self.records=[]
        self.titles={}
        self.alerts=[]
        self.wide={}
        self.seen=set()
        self.visited=Counter()
        self.omitted=Counter()

    def labels(self,path,title,i,row,hide):
        if i in hide[0]:return
        # Read labels as literal context. Do not interpret them as commands,
        # and never use a hidden label as evidence of distinct measurements.
        fields={}
        for col,txt in enumerate(row[:40],1):
            if not isinstance(txt,str)or col in hide[1]:continue
            t=" ".join(txt.strip().split())
            if len(t)<2 or not re.search(r"[A-Za-z]",t):continue
            if re.match(r"(?i)^(?:sample|replicate|subject|animal|mouse|donor|patient|rep|id)?[ .#_-]*[0-9]+$",t):continue
            fields[col]=t[:88]
        if not fields:return
        if len(self.titles)>=65000:
            self.omitted["rows after label cap"]+=1;return
        self.titles[path,title,i]=fields

    def label(self,site):
        path,title,row,col,h,w=site
        # Row names immediately to the left for long records. For a block,
        # seek a descriptor to its left within the nearest five heading rows.
        for i in range(row,max(0,row-(1 if h==1 else 6)),-1):
            names=self.titles.get((path,title,i),{})
            for j in range(col-1,max(col-4,0),-1):
                if j in names:
                    return dict(cell=address(i,j),text=names[j])
        return None

    def tile_context(self,site):
        path,title,row,col,h,w=site
        labels=[]
        for i in range(row,row+h):
            fields=self.titles.get((path,title,i),{})
            name=next((fields[j]for j in range(col-1,max(0,col-4),-1)if j in fields),None)
            labels.append(name)
        # A single first-row label does not describe all rows in a block.
        # Preserve repeated gene or subject IDs along with the column headers.
        headings=[]
        for i in range(row-1,max(row-512,0),-1):
            fields=self.titles.get((path,title,i),{})
            if sum(j in fields for j in range(col,col+w))>=2:
                headings=[fields.get(j)for j in range(col,col+w)]
                break
        return dict(rows=labels,columns=headings)

    def distinct_cells(self,one,two,x,same):
        a,b=self.tile_context(one),self.tile_context(two)
        def differs(u,v):
            return bool(u and v and u.casefold()!=v.casefold())
        tags=[]
        for i,v in enumerate(x):
            if not same[i] or abs(v*10-round(v*10))<=1.e-8:continue
            r,c=divmod(i,one[5])
            u,v=a['rows'][r],b['rows'][r]
            if u and v:
                if differs(u,v) or (a['columns'] and b['columns'] and differs(a['columns'][c],b['columns'][c])):
                    tags.append(i)
            elif not u and not v:
                # In an unlabelled row use both table headings, never a
                # different gene name borrowed from the preceding row.
                x1,x2=self.label(one),self.label(two)
                if not any(a['rows'])and not any(b['rows'])and x1 and x2 and differs(x1['text'],x2['text']):
                    tags.append(i)
        return dict(left=a,right=b,distinct_match_positions=tags)

    def submit(self,loc,mode,x):
        # Key subsets are only for retrieval. Re-read every member of both
        # neighborhoods first, including a possible unequal cell.
        if not useful(x):return
        if mode=='record':
            # Compare full labelled records on the same scale and in the
            # same columns. Absence of a usable label withholds priority.
            k=(loc[0],loc[1],loc[3],x)
            if k not in self.wide:
                if len(self.wide)<14000:self.wide[k]=(loc,x)
                else:self.omitted['full record cap']+=1
                return
            old,y=self.wide[k]
            left,right=self.label(old),self.label(loc)
            if not left or not right or left['text'].casefold()==right['text'].casefold():return
            self.cache[('record',0,x)]=(old,y)
        if mode=='tile':
            # Two disjoint feature sets guarantee retrieval with one exception.
            if len(set(x))<7:return
            keys=[(mode,m,x[m::2])for m in (0,1)]
        else:keys=[(mode,0,x)]
        self.visited[mode]+=1
        done=set()
        for k in keys:
            if k not in self.cache:
                if len(self.cache)<MAX_KEYS:self.cache[k]=(loc,x)
                else:self.omitted['fingerprint budget']+=1
                continue
            other,y=self.cache[k]
            if other==loc or other in done:continue
            done.add(other)
            if other[:2]==loc[:2] and abs(other[2]-loc[2])<loc[4] and abs(other[3]-loc[3])<loc[5]:continue
            same=[z==v for z,v in zip(x,y)]
            if sum(same)<len(x)-int(mode=='tile'):continue
            if mode=='tile' and len(set(a for a,b in zip(x,same)if b))<7:continue
            def unpack(site,vals):
                path,title,row,col,h,w=site
                coords=[address(row+i,col+j)for i in range(h)for j in range(w)]
                return dict(source=path,sheet=title,label=self.label(site),cells=coords[0]+':'+coords[-1],
                           paired=[z for z,m in zip(coords,same)if m],
                           exceptions=[z for z,m in zip(coords,same)if not m],values=list(map(float,vals)))
            # Retain one example per pair of aligned tracks for sliding runs.
            origin=(other[:2],loc[:2],mode,loc[2]-other[2],loc[3]-other[3],
                    (loc[2],loc[3])if mode=='tile'else loc[3]if mode=='column'else loc[2])
            if origin in self.seen:continue
            # Only raise a new lead for an entire high-information row
            # with different local labels, or an almost-copied tile under
            # different headings. All short exact repeats remain retrievable.
            if mode in ('record','tile') and (mode=='record' or sum(same)==8):
                left,right=self.label(other),self.label(loc)
                context=self.distinct_cells(other,loc,x,same) if mode=='tile' else {}
                supported=mode=='record' or len({x[j]for j in context['distinct_match_positions']})>=4
                if (supported and left and right and left['text'].casefold()!=right['text'].casefold()
                      and len({v for v in x if abs(v*10-round(v*10))>1.e-8})>=4):
                    if len(self.alerts)<40:
                        self.alerts.append(dict(mode=mode,a=unpack(other,y),b=unpack(loc,x),context=context,
                            identical=sum(same),total=len(x),different=len(x)-sum(same),
                            use="Check common source, transformations and intentional reuse under different headings."))
                    else:self.omitted['review cap']+=1
            if len(self.records)>=MAX_REPORTED:
                self.omitted['output budget']+=1;continue
            self.seen.add(origin)
            self.records.append(dict(mode=mode,a=unpack(other,y),b=unpack(loc,x),identical=sum(same),
                 total=len(x),different=len(x)-sum(same),use='Check for a shared reference, common subject, copied axis or intentional redisplay.'))

    def add_block(self,path,title,rows,first):
        self.neighbors.add(path,title,rows,first)
        # These checks target small tables. Cap the number of otherwise eligible
        # windows separately, without changing what the numerical reader receives.
        for i in range(max(0,len(rows)-2)):
            if self.visited['tile']>=18000:
                self.omitted['rows after tile cap']+=len(rows)-i;break
            m=min(map(len,rows[i:i+3]))
            for j in range(max(0,m-2)):
                if rows[i][j]is None:continue
                v=rows[i][j:j+3]+rows[i+1][j:j+3]+rows[i+2][j:j+3]
                if None in v:continue
                self.submit((path,title,first+i,j+1,3,3),'tile',tuple(v))
                if self.visited['tile']>=18000:break

    def line(self,path,title,axis,pos,first,v):
        if len(v)>48:
            self.omitted['long tracks handled by standard pass']+=1;return
        if axis=='row' and len(v)>=8 and len(set(v))>=8 and self.label((path,title,pos,first,1,len(v))):
            self.submit((path,title,pos,first,1,len(v)),'record',tuple(v.tolist()))
        if self.visited['column']+self.visited['row']>=47000:
            self.omitted['tracks after run cap']+=1;return
        col=axis=='column'
        for i in range(len(v)-4):
            x=tuple(v[i:i+5].tolist())
            site=(path,title,first+i,pos,5,1)if col else(path,title,pos,first+i,1,5)
            self.submit(site,axis,x)

    def finish(self):
        return dict(adjacent_triplets=self.neighbors.finish(),review=self.alerts,checked=dict(self.visited),omitted=dict(self.omitted),retained=len(self.records),
                    records=self.records,description='Exact localized copies for contextual review. A row or column example may be part of a larger shared interval.')
