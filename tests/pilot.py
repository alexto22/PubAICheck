"""Synthetic boundary tests for the opt-in reader pass."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from extensions import search, reference
from sweep_inputs import blocks


def check(rows, hidden=(set(),set())):
    cover = dict(cells=0, gaps=[], masked=0, omitted_long=0)
    return search(list(blocks("fixture.csv","",rows,hidden,cover,True)))[0]


x = reference("normal",42,17)
a = [*x[:7],None,*x[7:]]
r = check([a])
assert len(r)==1 and r[0]["skipped"]=="H1" and "H1" not in r[0]["cells"]
assert not check([a],(set(),{8}))
assert not check([[*x[:7],"excluded",*x[7:]]])
assert not check([[*x[:7],None,None,*x[7:]]])
assert not check([[*x[:7],None,*x[7:]+np.linspace(0,.01,10)]])
assert check([["display only", *x]])[0]["context"]
assert check([list(np.round(1e12+x*.001,4))])[0]["seed"]==42
z = reference("uniform",123,96).reshape(32,3)
for order in ("C","F"):
    m = z.ravel().reshape(32,3,order=order)*[1,100,.001]+[0,2,10]
    hits = check(np.column_stack((np.arange(32),m)).tolist())
    assert any(h["traversal"]==order and h["range"]=="B1:D32" for h in hits)
    m[:,2]=np.random.default_rng(12).normal(size=32)
    assert not any(h["traversal"]==order for h in check(m.tolist()))
p=np.random.default_rng(13).permutation(reference("normal",21,24))
assert any(h["first"]=="C1" and h["last"]=="Z1" and h["seed"]==21
           for h in check([[.1,.2,*p,0.3]]))
print("Passed gap, hidden-cell, text, edit, context, scale, order and matrix controls")
