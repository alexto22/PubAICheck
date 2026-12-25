"""Private software checks with no paper inputs."""
from pathlib import Path
import sys
import numpy as np
import cv2 as cv
from itertools import combinations
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ai_review,fragment_copy,well_detail
from field_fluorescence import small_repeat
cv.setNumThreads(1)
def copied(rows):
    return list(fragment_copy.search(rows,dict(tested=0,skipped=0,limited=False,emitted=0)))
a=[[.23,.75,.99],[.91,.38,.82],[.64,.12,.72]]
b=[row[:] for row in a]
b[1][1]=.14
rows=a+[[None]*3]+b
assert len(copied(rows))==len(copied(list(zip(*rows))))==2
assert not copied(a+a)
b[0][0]=.49
assert not copied(rows)
assert not copied([[.12,.12,.12]]*9)
assert not copied([[.25*i+j for j in range(3)] for i in range(7)]*2)
rng=np.random.default_rng(34)
def tile(i):
    im=rng.integers(95,211,(40,40),dtype=np.uint8)
    cv.circle(im,(20,20),18,0,3)
    assert well_detail.dark_rim(im)
    def sample(k,p):
        z=cv.GaussianBlur(p.astype(np.float32),(3,3),.55)
        return 'img',[k,0,k+40,40],20,p,z-cv.GaussianBlur(z,(0,0),1.8)
    return sample(i,im),sample(i+50,im[:,::-1])
def scan(items):
    hits=[]
    well_detail.screen(items,hits,dict(well_detail=dict(added=0,tested=0),triage=dict(field_pairs=0)))
    return hits
assert scan(tile(0))[0]['mirror']
assert not scan([tile(i*50)[0] for i in range(24)])
assert not well_detail.dark_rim(np.full((40,40),145,np.uint8))
members=[dict(id=i,location='panel '+i,condition='control',time=str(t),readout='area',unit='px',n='3',source='figure') for t,i in enumerate('abcd')]
pairs=[dict(ids=list(p),state='reviewed',evidence='Distinct features') for p in combinations('abcd',2)]
def accepted(rows):
    doc=dict(mode='blind',exposure='None',inventory_checked=True,gaps='None',items=[],
             comparisons=[dict(purpose='Compare time points',members=members,pairs=rows)])
    try:ai_review.validate(doc,[],True)
    except ValueError:return False
    return True
cases=[pairs,pairs[:-1],pairs+[pairs[0]],pairs[:-1]+[dict(pairs[-1],evidence='')],
       pairs[:-1]+[dict(pairs[-1],state='unresolved',limits='Missing source')]]
results=list(map(accepted,cases))
print('Comparison plans accepted',results)
assert results==[True,False,False,False,True]
print('Reconstruction checks passed')
h=dict(method='distributed texture',reason='No two distinct bounded fields identified',
       anchors=16,detail=.97,signal=.99,labels=['f','f'],regions=[[0,0,36,36],[44,0,80,36]],
       preview_scales=[1,1],source_to_target=[[1,0,44],[0,1,0]])
im=np.zeros((36,80,3),dtype=np.uint8)
im[:,:36,1]=rng.integers(22,145,(36,36))
im[:,44:]=im[:,:36]
assert small_repeat(h,lambda _:im)
im[:,44:,1]=rng.integers(22,145,(36,36))
assert not small_repeat(h,lambda _:im)
im[:]=0
assert not small_repeat(h,lambda _:im)
im[:,:,:]=rng.integers(30,120,(36,80,1))
im[:,44:]=im[:,:36]
assert not small_repeat(h,lambda _:im)
print('Single-channel checks passed')
