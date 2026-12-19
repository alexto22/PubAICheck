"""Independent synthetic guards for overlapping artwork and localized reuse."""
from pathlib import Path
import sys
import numpy as np
import cv2 as cv
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from patches import artwork_check

def panel(seed):
    rng=np.random.default_rng(seed)
    x=np.clip(rng.normal(24,4,(288,288)),0,255).astype('uint8')
    cv.line(x,(130,252),(263,252),245,4)
    cv.putText(x,'C-03',(22,48),cv.FONT_HERSHEY_SIMPLEX,1,230,2)
    return x

a,b=panel(10261),panel(12291)
mask=np.ones_like(a)
assert artwork_check(a,b,mask)['reject']
assert not artwork_check(a,a,mask)['reject']
b[110:178,110:178]=a[110:178,110:178]
assert not artwork_check(a,b,mask)['reject']
assert not artwork_check(a,b,np.zeros_like(a))['reject']
assert not artwork_check(a[:30,:30],b[:30,:30],mask[:30,:30])['reject']
print('PASS common ink, same plane, local texture, masked and small overlaps')
