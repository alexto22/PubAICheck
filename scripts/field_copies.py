"""Context-dependent copying checks on visible numbers. Never infer intent from repeats."""
from collections import defaultdict
from openpyxl.utils import get_column_letter as col
from math import isfinite
from itertools import groupby

def rich(a,n):
    return len(a)>=n and len(set(a))>=max(8,len(a)*.75) and sum(abs(x-round(x,3))>1.e-9 for x in a)>=n*.65 and any(x<y for x,y in zip(a,a[1:])) and any(x>y for x,y in zip(a,a[1:]))
def suffix(x,y):
    for dp in range(7):
        if x==round(x,dp) and y==round(y,dp):return round(abs(x)*10**dp)%100
    return None
def digits(x,y):
    if x==y or x*y<=0:return False
    for dp in (0,1,2,3,4,5,6):
        if x!=round(x,dp)or y!=round(y,dp):continue
        # Test two low-order digits, including e.g. .342 vs .242.
        unit=10**dp
        a,b=round(abs(x)*unit),round(abs(y)*unit)
        return max(a,b,unit)>=1000 and a%100==b%100
    return False

class Review:
    def __init__(self):
        self.alerts=[];self.limits=defaultdict(int);self.books=0
    def add_block(self,path,title,rows,first):
        if not rows:return
        self.books+=1
        seen=set()
        def emit(method,a,b,count,total):
            if (method,a,b) in seen:return
            seen.add((method,a,b))
            if len(self.alerts)>=96:self.limits['reports']+=1;return
            self.alerts.append(dict(source=path,sheet=title,mode=method,first=a,second=b,support=count,compared=total))
        def rect(i,j,h,w):
            return f'{col(j+1)}{first+i}:{col(j+w)}{first+i+h-1}'
        columns=defaultdict(list);records={};tiles=defaultdict(list);edits=defaultdict(list)
        for i,row in enumerate(rows):
            nums=[(j,x)for j,x in enumerate(row)if x is not None and isfinite(x)]
            for j,x in nums:columns[j].append((i,x))
            if len(nums)>=12:
                start=nums[0][0];v=[a[1]for a in nums]
                if nums[-1][0]-start==len(nums)-1:
                    if len(v)>24 and rich(v[1:],24):
                        key=('long',start,tuple(v[1:]))
                        if key in records:
                            k,x=records[key]
                            if x!=v[0]:emit('same long series after different first values',rect(k,start+1,1,len(v)-1),rect(i,start+1,1,len(v)-1),len(v)-1,len(v)-1)
                        else:records[key]=(i,v[0])
                    if len(v)<=160 and len(set(v))>=4:
                        key=(start,tuple(v));prev=records.get(key)
                        if prev is not None and isinstance(prev,int) and i>prev+3:
                            tiles[start,i-prev,len(v)].append(i)
                        records[key]=i
            if 4<=len(nums)<=28 and len(row)<=64 and len(rows)<=800:
                for a,(j,x) in enumerate(nums):
                    for k,y in nums[a+1:]:
                        if k-j>=2:edits[k-j].append((i,j,x,y))
        for (start,delta,width),ii in tiles.items():
            for _,g in groupby(enumerate(ii),lambda v:v[0]-v[1]):
                indices=[b for a,b in g];i=indices[0];h=len(indices)
                if h<8 or h>delta or h*width<140:continue
                vals=[x for j in indices for x in rows[j][start:start+width]]
                if len(set(vals))>=60 and sum(abs(x-round(x,3))>1e-9 for x in vals)>=40:
                    emit('repeated rectangular table',rect(i-delta,start,h,width),rect(i,start,h,width),h*width,h*width)
        for j,q in columns.items():
            if len(q)<24:continue
            history={};stop=-1
            for a,(i,x) in enumerate(q):
                b=history.get(x)
                history[x]=a
                if b is None or i<stop or not 12<=a-b<=512 or a+(a-b)>len(q):continue
                n=a-b
                if q[a+n-1][0]-q[b][0]!=2*n-1:continue
                if q[b+1][1]!=q[a+1][1] or any(q[b+m][1]!=q[a+m][1]for m in range(2,n)):continue
                if not rich([v for u,v in q[b:a]],12):continue
                # Ignore a repeated sampling grid with a wraparound.
                rises=sum(q[z][1]<q[z+1][1] for z in range(b,a-1))
                if min(rises,n-1-rises)<2:continue
                emit('consecutive identical blocks',rect(i-n,j,n,1),rect(i,j,n,1),n,n)
                stop=i+n
        # Compare aligned numerical columns with gap-tolerant rows, requiring diverse values.
        for delta,q in edits.items():
            if len(q)<12:continue
            per=defaultdict(list)
            for i,j,x,y in q:per[j].append((i,x,y,digits(x,y)))
            for j,v in per.items():
                b=per.get(j+1,[])
                if sum(t[3]for t in v)<3 or sum(t[3]for t in b)<3:continue
                for width in range(2,min(5,delta)+1):
                    pool=sorted(a for k in range(j,j+width) for a in per.get(k,[]))
                    if len(pool)<11:continue
                    for ii in sorted({a[0]for a in v if a[3]})[:80]:
                        if ii+3>=len(rows):continue
                        z=[a for a in pool if ii<=a[0]<ii+16][:width*8]
                        while z and not z[-1][3]:z.pop()
                        yes=[a for a in z if a[3]]
                        if any(sum(a[3] for a in per.get(k,[]) if ii<=a[0]<ii+16)<3 for k in range(j,j+width)):continue
                        if len({a[0] for a in yes})<4:continue
                        suffixes=[suffix(a[1],a[2]) for a in yes]
                        if len(set(suffixes))<7 or suffixes.count(0)>len(suffixes)//4:continue
                        if not z or any(z[i][0]-z[i-1][0]>5 for i in range(1,len(z))):continue
                        if len(yes)<11 or len(yes)<.85*len(z) or len({a[1]for a in yes})<10 or len({round(a[2]-a[1],6)for a in yes})<5 or len({round(a[1]*1e6)for a in yes})<10:continue
                        h=z[-1][0]-ii+1
                        emit('low-order digits repeated in aligned fields',rect(ii,j,h,width),rect(ii,j+delta,h,width),len(yes),len(z))
                        break
    def finish(self):
        return dict(review=self.alerts,blocks=self.books,limits=dict(self.limits),caution='Confirm experimental units, shared inputs, legitimate common series, and rounding in source files.')
