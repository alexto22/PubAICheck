"""Standalone software checks. No paper files or benchmark labels."""
from pathlib import Path
import sys
import numpy as np
from scipy.signal import savgol_filter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from field_read import Range
from field_related import search,smooth,differences,mixture,local_numpy,response
import field_edges

g=np.random.default_rng(70)
def row(y,j=2):
    return Range('table','data','column',j,1,np.asarray(y,float))

# Narrow strip crossing diagonally opposed panels.
im=g.integers(35,221,(320,420,3),dtype=np.uint8)
boxes=[[0,0,196,140],[210,158,406,298]]
assert not field_edges.screen(im,'test',boxes,field_edges.empty())
im[282:296,212:404]=im[2:16,2:194]
assert field_edges.screen(im,'test',boxes,field_edges.empty())
im[:]=140
assert not field_edges.screen(im,'test',boxes,field_edges.empty())

n=900
z=g.normal(size=35000)
x=savgol_filter(z,31,2)[4311:4311+n]
assert smooth(row(x),4200,z)
u=z[1800:1800+n]
assert differences(row(u),900,z)
loc=[(0,1200),(2300,4500)]
m=np.exp(.09*sum(z[j:j+n]for t in loc for j in t))
assert mixture(row(m),loc,z)
p=row(g.normal(size=240),1)
v=g.normal(size=240)
from field_related import normal_reference
v=2*p.y+3*normal_reference(33)[240:480]
v[19]+=2
h=response(row(v),p,dict(seed=33,offset=0))
assert h and h['exceptions']==[20] and h['matched']==239
r=np.random.RandomState(44).normal(size=270)
a=row(r[:90],1)
anchor=dict(**a.ref(),model='numpy.RandomState.normal',grade='fluctuations',seed=44,offset=0)
hits,scope=search([a,row(r[90:180])],[anchor])
assert len(hits)==1 and hits[0]['offset']==90
for i in range(12):
    noise=g.normal(size=n)
    # A valid prefix must never rescue independent later values.
    assert not smooth(row(np.r_[x[:180],noise[180:]]),4200,z)
    assert not differences(row(np.r_[u[:120],noise[120:]]),900,z)
    assert not mixture(row(np.r_[m[:360],np.exp(noise[360:])]),loc,z)
    assert not response(row(np.r_[v[:120],noise[120:240]]),p,dict(seed=33,offset=0))
    assert not local_numpy(row(np.r_[r[90:120],noise[30:90]]),anchor)
print('6 positive, 60 mismatched continuation and 2 image control checks passed')
