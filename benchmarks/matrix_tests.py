"""Check that the release guard rejects dropped rows and changed comparison rules."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from release_matrix import BASE, HERE, PREVIOUS, load, read_scores, render


class FixedMatrixTests(unittest.TestCase):
    def setUp(self):
        self.current = next(reversed(PREVIOUS))
        self.previous = PREVIOUS[self.current]
        self.directory = HERE / self.current / "fixed"
        with (self.directory / "scores.csv").open(encoding="utf-8", newline="") as f:
            self.table = list(csv.reader(f))

    def rejects(self, entries):
        with TemporaryDirectory() as d:
            path = Path(d) / "test.csv"
            with path.open("w", encoding="utf-8", newline="") as f:
                csv.writer(f).writerows(entries)
            with self.assertRaises(ValueError):
                read_scores(path, BASE["baseline"]()[0], self.current, self.previous)

    def test_four_panels_and_no_older_model(self):
        html = render(self.current)
        self.assertEqual(html.count('<th scope="row">'), 30)
        self.assertEqual(html.count("<section "), 4)
        self.assertNotIn("v0.5", html)
        self.assertNotIn("v0.4", html)
        self.assertIn("PubBug", html)
        self.assertIn("Metascience", html)
        self.assertEqual(len(load(self.current)[0]), 30)

    def test_no_row_is_optional(self):
        for i in range(1, len(self.table)):
            with self.subTest(row=i):
                self.rejects(self.table[:i] + self.table[i+1:])

    def test_original_control_denominators(self):
        for key, n in [("sequences.controls", 81), ("transformations.controls", 72),
                       ("transforms.transformed", 200), ("fresh.artwork", 160)]:
            t = [row[:] for row in self.table]
            next(r for r in t if r[0] == key)[1] = str(n)
            self.rejects(t)

    def test_order_and_duplicates(self):
        for i, j in [(1, 2), (13, 14), (21, 24)]:
            t = [row[:] for row in self.table]
            t[i], t[j] = t[j], t[i]
            self.rejects(t)
            t[j] = t[i]
            self.rejects(t)

    def test_no_silent_change_to_version_or_value(self):
        for value in ("", "-1", "11", "0.5", "NA"):
            t = [row[:] for row in self.table]
            t[1][2] = value
            self.rejects(t)
        self.rejects([row + ["v0.4" if i == 0 else "0"] for i, row in enumerate(self.table)])
        t = [row[:] for row in self.table]
        t[0][3] = "v0.5"
        self.rejects(t)

    def test_external_reuse_and_partition(self):
        for row in (25, 26, 27, 28):
            for col in (2, 3):
                t = [r[:] for r in self.table]
                t[row][col] = "0" if int(t[row][col]) else "1"
                self.rejects(t)


if __name__ == "__main__":
    unittest.main()
