"""Small development fixtures only. No paper inputs or benchmark score changes."""
from collections import Counter
from itertools import permutations
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
import json
from tempfile import TemporaryDirectory
from unittest.mock import patch

import cv2 as cv
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import embedded_streams as streams
import field_detail as detail
from field_read import Range
from order_check import OrderCheck, chance, comparisons


def columns(*arrays):
    rows = []
    gaps = []
    audit = SimpleNamespace(cover={}, hit=lambda *x:rows.append(x), skip=lambda *x:gaps.append(x))
    screen = OrderCheck(audit)
    screen.table("Sheet", [(i, 1, v) for i,v in enumerate(arrays, 1)])
    screen.finish()
    return rows, gaps, screen.scope


class OrderTests(unittest.TestCase):
    def test_exact_permutations_with_ties(self):
        values = (2,1,2,4,4,4)
        for word in [(2,4,4), (1,2,4), (1,1,4), (4,4,4)]:
            outcomes = [p[:3]==word for p in permutations(values)]
            self.assertAlmostEqual(chance(word, Counter(values), len(values)),
                                   sum(outcomes)/len(outcomes))

    def test_windows_include_unmatched_and_exclude_same_column(self):
        self.assertEqual(comparisons([(1,1,range(6)),(1,10,range(9)),(2,1,range(8))], 4),45)
        self.assertEqual(comparisons([(1,1,range(6)),(1,10,range(9))], 4),0)

    def test_single_common_value_and_constant_columns(self):
        x,y = np.random.default_rng(86435).uniform(0,1000,(2,100))
        x[4] = y[4] = 12.3
        self.assertFalse(columns(x,y)[0])
        self.assertFalse(columns(np.ones(100),np.ones(100))[0])

    def test_small_permutation_space_cannot_support_review(self):
        small = np.array([1.,4.,2.,3.,5.])
        rows, _, scope = columns(small,small.copy())
        self.assertFalse(rows)
        self.assertGreater(scope["comparisons"], 0)

    def test_exact_shifted_and_rounded(self):
        x,y = np.random.default_rng(88892).uniform(0,100,(2,100))
        y[50:54] = x[6:10] = [12.35, 11.57, 99.63, 18.92]
        rows, gaps, scope = columns(x,y)
        self.assertFalse(gaps)
        self.assertEqual(len(rows),1)
        _, loc, d = rows[0]
        self.assertEqual(loc,["Sheet!A7:A10","Sheet!B51:B54"])
        self.assertLessEqual(d["adjusted_p"],.05)
        self.assertEqual(d["comparisons"],2*scope["comparisons"])
        self.assertGreater(scope["combined_windows"],0)
        y[50:54] += .002
        self.assertEqual(columns(x,y)[0][0][2]["decimal_places"],2)

    def test_edited_and_monotone(self):
        x,y = np.random.default_rng(154387).uniform(0,100,(2,100))
        y[10:18] = x[20:28]
        y[13] += 1
        d = columns(x,y)[0][0][2]
        self.assertEqual(d["skipped_position_1_based"],4)
        self.assertEqual(d["matched"],7)
        self.assertFalse(columns(np.arange(100),np.arange(100))[0])


class DummyBank:
    sig = "synthetic"
    def matches(self, q, width, cutoff):
        # Exercise the supplementary reference index without a disk cache.
        return iter(())


class StreamTests(unittest.TestCase):
    def setUp(self):
        self.x = np.random.Generator(np.random.PCG64DXSM(42)).normal(size=36)[16:]
        self.inputs = lambda *ys:[Range("sample","S","column",i,1,y) for i,y in enumerate(ys,1)]

    def test_rounding_negative_scale_sparse_and_reuse(self):
        y = np.random.default_rng(8165491).normal(size=63)
        y[2:62:3] = np.round(1.2 + .43*self.x,4)
        rows,scope = streams.search(self.inputs(y, 2-self.x),DummyBank())
        self.assertEqual(len(rows),2)
        self.assertEqual({r["stride"] for r in rows},{1,3})
        self.assertEqual({r["offset"] for r in rows},{16})
        self.assertEqual({r["seed"] for r in rows},{42})
        self.assertFalse(rows[1]["shared_draws"]["independent"])
        self.assertEqual(rows[1]["shared_draws"]["count"],20)
        for r in rows:
            self.assertLessEqual(r["adjusted_p"],.05)
            self.assertEqual(len(r["withheld_cells"]),12)
            self.assertFalse(set(r["training_cells"]) & set(r["withheld_cells"]))

    def test_transforms(self):
        ys = self.inputs(np.exp(.25*self.x), np.cumsum(np.r_[17.,self.x]))
        rows,_ = streams.search(ys,DummyBank())
        self.assertEqual({r["transform"] for r in rows},{"log","increments"})

    def test_restart(self):
        y = np.r_[self.x,self.x]
        rows,_ = streams.search(self.inputs(y),DummyBank())
        self.assertEqual(len(rows),2)
        self.assertTrue(rows[1]["shared_draws"]["same_start"])

    def test_edited_check_cell_rejected(self):
        y = self.x.copy()
        y[-1] += .01
        self.assertFalse(streams.search(self.inputs(y),DummyBank())[0])

    def test_unrelated(self):
        y = np.random.default_rng(8165491).normal(size=160)
        self.assertFalse(streams.search(self.inputs(y),DummyBank())[0])


    def test_report_links_shared_draws_and_escapes_filenames(self):
        spans = self.inputs(self.x,1+self.x)
        spans[0].path = "<injected>"
        rows,scope = streams.search(spans,DummyBank())
        report = streams.worklist(rows,scope)
        self.assertIn("20 reference draws",report)
        self.assertIn("&lt;injected&gt;",report)
        self.assertNotIn("<injected>",report)
        self.assertIn("B20",report)

    def test_interruption_preserves_unverified_checkpoint_only(self):
        import fields
        def interrupted(audit, save):
            save("stream screening", [])
            save("numerical screening", [{"matched":20}])
            raise TimeoutError
        with TemporaryDirectory() as tmp, patch.object(fields,"pinned",return_value=({},{})), \
                patch.object(fields,"screen",interrupted):
            folder = Path(tmp)
            partial = folder/"unverified-partial.json"
            with self.assertRaises(TimeoutError):
                fields.compute(folder,partial)
            state = json.loads(partial.read_bytes())
            self.assertEqual(state["state"],"unverified partial")
            self.assertEqual(state["candidates"],[{"matched":20}])
            self.assertEqual(list(folder.iterdir()),[partial])


def mono(a):
    return np.repeat(np.uint8(a)[:,:,None],3,2)


def compare(a,b):
    scope = detail.empty()
    views = detail.extract(a,"left",[],scope)+detail.extract(b,"right",[],scope)
    return detail.search(views,scope)


class ImageTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(841712)
        cv.setNumThreads(1)

    def test_band_rotation_and_independent_silhouette(self):
        a = self.rng.normal(193,7,(160,200))
        a[67:84,67:117] -= self.rng.normal(120,8,(17,50))
        blot = mono(a)
        b = mono(self.rng.normal(195,6,(200,160)))
        b[67:117,67:84] = np.rot90(blot[67:84,67:117])
        hits = compare(blot,b)
        self.assertTrue(any(h["method"]=="local band detail" and
                            h["second_ccw_degrees"]==270 for h in hits))
        b[67:117,67:84] = mono(self.rng.normal(74,9,(50,17)))
        self.assertFalse(compare(blot,b))

    def test_flip_and_partial_overlap_grouped(self):
        x = mono(self.rng.uniform(25,170,(200,270)))
        hits = compare(x[:,:190],x[:,65:])
        self.assertGreater(len(hits),1)
        for h in hits:
            a,b = h["regions"]
            self.assertEqual(a[0]-b[0],65)
        parent = dict(labels=["left","right"], regions=[[0,0,190,200],[0,0,205,200]],
                      preview_scales=[1.,1.], source_to_target=[[1,0,-65],[0,1,0]])
        self.assertTrue(detail.same_alignment(hits[0],parent))
        self.assertFalse(detail.same_alignment(dict(hits[0],second_flip_horizontal=True),parent))
        self.assertFalse(detail.same_alignment(hits[0],dict(parent,source_to_target=[[1,0,-48],[0,1,0]])))
        kept = []
        scope = dict(triage={},context=[],local_detail=detail.empty(),gaps=[])
        detail.merge(kept,hits,scope)
        self.assertEqual(scope["triage"]["field_pairs"],1)
        self.assertEqual(len(kept),len(hits))
        self.assertTrue(any(h["second_flip_horizontal"] for h in compare(x,np.fliplr(x).copy())))

    def test_dimmer_different_channel(self):
        x = np.zeros((128,128,3),np.uint8)
        for _ in range(62):
            cv.circle(x,tuple(map(int,self.rng.integers(5,123,size=2))),
                      int(self.rng.integers(2,7)),(0,int(self.rng.integers(60,200)),0),-1)
        x = cv.GaussianBlur(x,(5,5),.85)
        b = np.uint8(np.fliplr(x[:,:,[1,0,2]])*.77)
        self.assertTrue(any(h["channels"]==["G","R"] for h in compare(x,b)))

    def test_grid_markers_and_independent_texture(self):
        z = np.full((192,192,3),255,np.uint8)
        z[::16] = z[:,::16] = 150
        self.assertFalse(compare(z,z.copy()))
        for i in range(15):
            cv.circle(z,tuple(map(int,self.rng.integers(20,160,size=2))),8,(0,80,150),-1,cv.LINE_AA)
        self.assertFalse(compare(z,z.copy()))
        a,b = self.rng.uniform(25,170,(2,150,150))
        self.assertFalse(compare(mono(a),mono(b)))


if __name__=="__main__":
    unittest.main()
