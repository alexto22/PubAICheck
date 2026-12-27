"""Independent synthetic examples. No paper inputs or benchmark coordinates."""
import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import blot_rows as br
import cv2 as cv
import numpy as np


def strip(seed):
    rng = np.random.default_rng(seed)
    z = np.full((27, 106), 196, np.float32)
    z += rng.normal(0, 7, z.shape)
    for x in (14, 40, 66, 92):
        cv.ellipse(z,(x,int(rng.integers(9,19))),(int(rng.integers(7,12)),3),
                   int(rng.integers(-15,16)),0,360,int(rng.integers(10,105)),-1)
    return cv.GaussianBlur(z,(5,5),.9).astype(np.uint8)


def scan(a,b):
    im = np.full((112,154),255,np.uint8)
    im[10:10+a.shape[0],16:16+a.shape[1]] = a
    im[66:66+b.shape[0],16:16+b.shape[1]] = b
    s = br.empty()
    rows = br.collect(cv.cvtColor(im,cv.COLOR_GRAY2RGB),'test',s,br.MAX_ROWS)
    return br.search(rows,s,[]),rows,s


class BlotRows(unittest.TestCase):
    def test_true_match(self):
        a=strip(31)
        for b in (a, a[:,::-1], cv.resize(a,(120,30)), cv.convertScaleAbs(a,alpha=.88,beta=13)):
            h,rows,s=scan(a,b)
            self.assertTrue(h)
            self.assertTrue(any(abs(x['regions'][0][1]-x['regions'][1][1])>40 for x in h))
            self.assertFalse(br.search(rows,br.empty(),h))
    def test_partial_prior(self):
        a=strip(31)
        hits,rows,_=scan(a,a)
        small=dict(hits[0],regions=[[x,y,x+(r-x)//2,t] for x,y,r,t in hits[0]['regions']])
        self.assertTrue(br.search(rows,br.empty(),[small]))
        self.assertFalse(br.search(rows,br.empty(),hits))

    def test_controls(self):
        for j in range(16):
            self.assertFalse(scan(strip(j),strip(j+72))[0])
        for v in (0, 156, 255):
            a=np.full((28,98),v,np.uint8)
            self.assertFalse(scan(a,a)[0])
    def test_budget(self):
        a=strip(4)
        s=br.empty()
        self.assertFalse(br.collect(cv.cvtColor(a,cv.COLOR_GRAY2RGB),'a',s,0))
        self.assertEqual(s['omitted'],1)
        self.assertFalse(br.search([],s,[]))


if __name__=='__main__':
    unittest.main()
