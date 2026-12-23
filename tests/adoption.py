"""Isolated development checks using invented arrays only."""
from pathlib import Path
import json
import random
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import field_groups as groups
import field_routes as routes
import field_detail
import embedded_streams
import priorities
from field_read import Range


def spans(*values):
    return [Range("test.xlsx", "<sheet>", "column", i, 1, np.asarray(y, float))
            for i,y in enumerate(values, 1)]


def draws(seed=42):
    rng = random.Random(seed)
    return np.array([rng.random() for _ in range(64)])


class Linked(unittest.TestCase):
    def check_pair(self, x, y, kind):
        rows, scope = groups.search(spans(x,y))
        json.dumps([rows,scope], allow_nan=False)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["linked_groups"][0]["layout"],kind)
        return rows

    def test_interleaved(self):
        z = draws()
        rows = self.check_pair(z[:16:2], 8+3*z[1:16:2], "interleaved")
        self.assertEqual(rows[1]["stride"],2)

    def test_incremented(self):
        self.check_pair(draws(10)[:8],draws(11)[:8],"incremented seed")

    def test_short_neighbor(self):
        z = draws()
        x,y = spans(z[:5],z[9:19])
        rows,_ = groups.search([y],[x])
        self.assertEqual(sorted(r["withheld_matched"] for r in rows), [1,6])

    def test_reuse_and_insufficient_support(self):
        z = draws()
        for x,y in [(z[:9],z[:9]),(z[:8],z[2:10]),(z[:6],z[6:12]),(z[:8],draws(12)[:8])]:
            self.assertFalse(groups.search(spans(x,y))[0])

    def test_short_chain_needs_all_six_checks(self):
        for n,count in ((5,6),(6,3)):
            z = draws()[:n*count].reshape(count,n)
            rows,_ = groups.search(spans(*z))
            self.assertEqual(len(rows),count)
            self.assertFalse(groups.search(spans(*z[:-1]))[0])
            z[1,-1] += .02
            self.assertFalse(groups.search(spans(*z))[0])

    def test_exceptions(self):
        z = draws()
        z[9] += .2
        rows = self.check_pair(z[:12],z[12:24],"sequential")
        self.assertEqual(rows[0]["exceptions"],[9])
        z[20] += .2
        self.assertFalse(groups.search(spans(z[:12],z[12:24]))[0])

    def test_header_and_report(self):
        z = draws()
        complete, meta = groups.search(spans(z[:8],z[8:16],z[16:24]))
        self.assertEqual(len(complete),3)
        self.assertEqual(meta["alternative_boundaries"],3)
        self.assertTrue(all(r["alternative_boundaries"][0]["n"]==7 for r in complete))
        data = spans(np.r_[10,z[:8]],np.r_[20,z[8:16]],np.r_[30,z[16:24]])
        rows, scope = groups.search(data)
        self.assertEqual(len(rows),3)
        self.assertTrue(all(r["possible_header"] for r in rows))
        self.assertEqual(data[0].y[0],10)
        html = groups.worklist(dict(records=[dict(group_checks=rows)],series_checks=dict(review=[]),
                                    scope=dict(linked_groups=scope,shared_tails={})))
        self.assertIn("&lt;sheet&gt;",html)
        self.assertNotIn("<sheet>",html)
        self.assertIn("sequential",html)

    def test_shared_tail(self):
        z = draws()[:10]
        a,b = z*2+1,z*3-2
        self.assertFalse(groups.shared_tails(spans(z,a,b))[0])
        a[0] += 3
        b[1] -= 1
        self.assertFalse(groups.shared_tails(spans(z,a,a))[0])
        rows,_ = groups.shared_tails(spans(z,a,b))
        self.assertEqual(len(rows),1)
        self.assertNotIn("seed",rows[0])
        self.assertEqual(len(rows[0]["related"]),2)
        b[-1] += .02
        self.assertFalse(groups.shared_tails(spans(z,a,b))[0])

    def test_uniform_window(self):
        rows,_ = embedded_streams.search(spans(np.r_[-3,draws()[7:29],8]))
        self.assertTrue(any(r["model"]=="python.Random.random" and r["offset"]==7 for r in rows))

    def test_review_context(self):
        labels = [dict(range=f"{c}2:{c}12", nearby={c+"1":"Time (s)"}) for c in "AB"]
        h = dict(test="ordered series repeated", details=dict(nearby_text_unverified=labels),
                 locations=["data!"+r["range"] for r in labels])
        self.assertEqual(priorities.review_priority(h)[0],2)
        labels[1]["nearby"]["B1"]="Signal"
        self.assertIsNone(priorities.shared_axis(h))
        self.assertEqual(priorities.review_priority(dict(test="table / missing_last_digits",details={}))[0],2)


class Panels(unittest.TestCase):
    def compare(self,a,b):
        scope = routes.empty()
        pages = [routes.extract(np.repeat(x[:,:,None],3,axis=2),str(i),[],scope)
                 for i,x in enumerate([a,b])]
        hits = routes.search(pages,scope)
        json.dumps([hits,scope], allow_nan=False)
        return hits

    def test_displaced_texture(self):
        x = np.random.default_rng(367).integers(20,215,(64,64),dtype=np.uint8)
        y = x.copy()
        y[:,1:] = x[:,:-1]
        hits = self.compare(x,y)
        self.assertTrue(any(r["displacement_64px"]==(1,0) for r in hits))

    def test_strip_and_unrelated_grain(self):
        def strip(seed):
            x = np.random.default_rng(seed).integers(140,210,(24,110),dtype=np.uint8)
            x[5:19,26:84] -= 95
            return x
        x = strip(8685)
        self.assertTrue(any(r["second_flip_horizontal"] for r in self.compare(x,np.fliplr(x))))
        self.assertFalse(self.compare(x,strip(8686)))

    def test_grid(self):
        x = np.full((96,96),240,np.uint8)
        x[::8,:] = x[:,::8] = 20
        self.assertFalse(self.compare(x,x))

    def test_band_context_requires_same_mapping(self):
        outer = dict(method="registered band interior",labels=["a","b"],
                     displacement_64px=(0,0),second_flip_horizontal=True,second_ccw_degrees=0,
                     regions=[(0,0,100,30),(200,0,300,30)])
        inner = dict(outer,regions=[(0,0,20,30),(280,0,300,30)])
        self.assertTrue(field_detail.nested_band(inner,outer))
        inner["regions"][1] = (200,0,220,30)
        self.assertFalse(field_detail.nested_band(inner,outer))

    def test_composite(self):
        plane = np.random.default_rng(963).integers(0,122,(64,64),dtype=np.uint8)
        x = np.zeros((64,64,3),np.uint8)
        x[:,:,0] = plane
        y = x.copy()
        y[:,:,2] = plane.T
        scope = routes.empty()
        pages = [routes.extract(z,str(i),[],scope) for i,z in enumerate([x,y])]
        hits = routes.search(pages,scope)
        self.assertTrue(hits)
        self.assertTrue(all(r.get("context_reason") for r in hits))


if __name__ == "__main__":
    unittest.main()
