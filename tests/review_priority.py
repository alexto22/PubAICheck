"""Synthetic checks for reviewer navigation. No paper inputs or benchmark scores."""
import copy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from field_context import surrounding_paper
from field_triage import graphic_only, panel_worklist, rank
from linkage import Linkage
from priorities import make_queue, review_priority
from workbench import worklist


class Scan:
    def __init__(self):
        self.cover = {}
        self.hits = []

    def hit(self, test, locations, details):
        self.hits.append(dict(id=f"E{len(self.hits)+1:05}", test=test,
                              locations=locations, details=details))


def series(header, values, second=None):
    audit = Scan()
    link = Linkage(audit)
    link.text["sheet"] = {(1, 1): header, (1, 2): "Measurement"}
    rows = [[None, None]] + [[x, second[i] if second else None]
                            for i, x in enumerate(values)]
    link.table("sheet", rows)
    link.finish()
    link.annotate()
    return audit.hits


class Review(unittest.TestCase):
    def test_numbering_requires_both_header_and_pattern(self):
        block = [1, 2, 3, 4, 5, 1]
        for header, values, expected in [
            ("Sub-rank", block, 2), ("Index", block, 2),
            ("Rank score", block, 1), ("Measurement", block, 1),
            ("Index", [1, 2, 3, 4, 5, 1.2], 1),
            ("Rank", [1, 4, 2, 3, 5, 1], 1),
        ]:
            with self.subTest(header=header, values=values):
                hit = series(header, values * 2)[0]
                self.assertEqual(review_priority(hit)[0], expected)

    def test_rank_and_measurement_in_same_queue(self):
        hits = series("Sub-rank", [1, 2, 3, 4, 5, 1] * 2,
                      [1.5, 3.1, 9.2, 6.2, 8.3, 4.2] * 2)
        group = make_queue({"signals": hits})
        original = copy.deepcopy(group)
        self.assertEqual(group[0]["ids"], ["E00001", "E00002"])
        with TemporaryDirectory() as tmp:
            worklist(Path(tmp), group, {h["id"]: h for h in hits},
                     dict(inputs={}, gaps=[], coverage={}), {}, lambda _: "")
            html = (Path(tmp) / "worklist.html").read_text(encoding="utf8")
        self.assertEqual(group, original)
        self.assertIn('data-level="1"', html)
        self.assertIn('id="E00002"><summary>', html)
        for h in hits:
            self.assertEqual(html.count('id="' + h["id"] + '"'), 1)
        self.assertIn("Sub-rank (A1)", html)

    def test_specific_signal_types(self):
        for name, evidence, level in [
            ("table / identical_after_rounding", {}, 2),
            ("table / identical_column", {}, 1),
            ("image registration", {"shared_layout_risk": True}, 2),
            ("image registration", {}, 1),
            ("RNG replay candidate", {"replay_index": 0, "grade": "replay"}, 0),
            ("RNG replay candidate", {"replay_index": 0, "grade": "context"}, 1),
        ]:
            self.assertEqual(review_priority(dict(test=name, details=evidence, locations=[]))[0], level)

    def test_panel_context_and_groups(self):
        box = [100, 200, 200, 300]
        region = [140, 240, 160, 260]
        pic = np.full((100, 100, 3), 255, np.uint8)
        pic[40:60, 40:60] = 0
        white = surrounding_paper(pic, box, region)
        self.assertEqual(white, 1)
        self.assertIsNone(surrounding_paper(pic, box, box))
        pic[::2] = 90
        texture = surrounding_paper(pic, box, region)
        hit = dict(method="corresponding field detail", review_group=1,
                   labels=["<unsafe>", "b"], regions=[region, region],
                   context_profiles=[dict(paper=.4, entropy=4)] * 2,
                   surrounding_paper=[white, white])
        hit.update(rank(hit))
        self.assertTrue(graphic_only(hit))
        for pair in ([], [None, white], [texture, white]):
            self.assertFalse(graphic_only(dict(hit, surrounding_paper=pair)))
        self.assertFalse(graphic_only(dict(hit, method="band texture")))
        self.assertIn("Informational · 1", panel_worklist([hit]))
        html = panel_worklist([hit, dict(hit, surrounding_paper=[texture, white])])
        self.assertIn("Informational · 0", html)
        self.assertLess(html.index('id="P1"'), html.index('id="P0"'))
        self.assertNotIn("<unsafe>", html)


if __name__ == "__main__":
    unittest.main()
