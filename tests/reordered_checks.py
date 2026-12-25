"""Software regression checks for reverse batch order, independent of paper labels."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from field_read import Range
from field_reordered import search

def scan(y):
    return search([Range('example.xlsx','Example','column',2,4,y)])[0]

if __name__ == '__main__':
    noise=np.random.default_rng(9499)
    for rng in (np.random.RandomState(231),np.random.default_rng(561)):
        x=np.rint(90+17*rng.normal(size=83))
        y=np.r_[x[41:],x[:41]]
        found=scan(np.r_[111.,110.,y,120.])
        assert [(r['cells'],r['offset']) for r in found]==[('B48:B88',0),('B6:B47',41)],found
        assert not scan(x)
        assert not scan(y[::-1])
        assert not scan(y[:42])
        bad=y.copy();bad[48]+=8
        assert not scan(bad)
        assert not scan(np.r_[y[:42]+12,y[42:]])
        assert not scan(np.r_[x[:41],x[:41]])
    for _ in range(100):
        assert not scan(np.rint(noise.normal(100,20,105)))
    assert not scan(np.ones(100))
    print('Passed 2 positive and 113 negative software checks')
