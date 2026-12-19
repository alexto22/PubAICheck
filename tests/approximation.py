"""Positive, negative, altered, hidden and localized approximate controls."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from approximate import search,reference
from sweep_inputs import blocks


def scan(x,hidden=None,heading="Values"):
    cover=dict(cells=0,gaps=[],masked=0,omitted_long=0)
    bs=list(blocks("data.csv","",[[heading]]+[[v] for v in x],(hidden or set(),set()),cover,True))
    return search(bs)


noise=np.random.default_rng(283711)
z=reference("normal",123,120)[83:103]
y=15+2*z+noise.normal(0,.003,len(z))
r,scope=scan(np.r_[noise.normal(size=6),y,noise.normal(size=6)])
a,=r
assert a["cells"]==["A"+str(i) for i in range(8,28)] and a["draw_offset"]==83
assert a["nonfit_n"]==12 and a["matched"]==20 and not a["control_warning"]
assert a["grade"]=="approximate only" and a["seed"]==123
assert scope["windows"]==25 and scope["comparisons"]==25*scope["reference_windows"]
edit=y.copy()
edit[10]+=1
a,=scan(edit)[0]
assert a["exceptions"]==["A12"] and a["n"]==20 and a["matched"]==19
assert scan(y,heading="Disclosed simulation")[0][0]["context"]
gap=list(y)
gap.insert(10,None)
assert scan(gap)[0][0]["blank"]=="A12"
assert not scan(gap,hidden={12})[0]
assert not scan(np.r_[y[:8],noise.normal(size=20)])[0]
assert not scan(noise.normal(size=500))[0]
print("PASS localized interval, seed, offset, nonfit positions, interruptions, context, negatives")
