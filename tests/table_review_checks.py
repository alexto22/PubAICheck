"""Context routing controls. All evidence is synthetic and generated in temporary files."""

from copy import deepcopy
import csv
import itertools
import json
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from openpyxl import Workbook, load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import table_review as routing
from table_review import route, validate
from reports import table_context, publish


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder / "source.xlsx"
        self.sheet = "Test"
        self.seq = 0
        self.inputs = {}

    def write(self, rows, *, hidden=False, ext=".xlsx"):
        self.path = self.path.with_suffix(ext)
        if ext in (".csv", ".tsv"):
            self.sheet = self.path.stem
            with self.path.open("w", newline="", encoding="utf-8-sig") as f:
                csv.writer(f, delimiter="\t" if ext == ".tsv" else ",").writerows(rows)
        else:
            w = Workbook()
            s = w.active
            s.title = self.sheet
            for row in rows:
                s.append(row)
            s.row_dimensions[4].hidden = hidden
            w.save(self.path)
        self.inputs[str(self.path)] = {
            "sha256": sha256(self.path.read_bytes()).hexdigest(),
            "sheets": [{"sheet": self.sheet, "member": "sheet1"}],
            "sheet1": {"counts": {"hidden_row": int(hidden)}},
        }

    def hit(self, kind, idx=(0,), rows=(2, 13), **kw):
        self.seq += 1
        d = dict(
            kind=kind,
            rule="same",
            n=rows[1] - rows[0] + 1,
            block={"rows": "%d-%d" % rows, "cols": "1-4"},
        )
        if len(idx) == 1:
            d.update(col_idx=idx[0], step=1, dup_value=0)
        else:
            d.update(col_a_idx=idx[0], col_b_idx=idx[1])
        d.update(kw)
        return dict(
            id=f"E{self.seq:05d}",
            test="table / " + kind,
            details=d,
            locations=[str(self.path), self.sheet],
        )

    def check(self, hits):
        before = deepcopy(hits)
        keep, out, counts = route(hits, self.inputs)
        self.assertEqual(hits, before)
        self.assertCountEqual((x["id"] for x in keep + out), (x["id"] for x in hits))
        doc = dict(
            signals=keep,
            observations=out,
            inputs=self.inputs,
            coverage={"table_review": counts},
        )
        validate(doc, out)
        return keep, out, counts

    def test_label_and_values_required(self):
        for heading, values, expect in [
            ("Row ID", range(1, 13), True),
            ("Subject_ID", range(120, 132), True),
            ("No. Sample", range(1, 13), True),
            ("Index", range(12, 0, -1), True),
            ("Measurement", range(1, 13), False),
            ("Time (s)", range(1, 13), False),
            ("No. of cells", range(1, 13), False),
            ("No. cells", range(1, 13), False),
            ("No.cells", range(1, 13), False),
            ("Grade", range(1, 13), False),
            ("ID", [1, 2, 3, 4, 5, 6] * 2, False),
            ("ID", range(0, 24, 2), False),
            ("ID", [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 10], False),
            ("ID", [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, "=6+6"], False),
            ("Sample ID", [0.1 + i for i in range(12)], False),
        ]:
            with self.subTest(heading=heading, values=values):
                self.write([[heading]] + [[v] for v in values])
                h = self.hit("arithmetic_progression", step=values[1] - values[0])
                self.assertEqual(bool(self.check([h])[1]), expect)

    def test_nonblank_span_and_gaps(self):
        self.write(
            [["Title"], ["ID"]] + [[v] for v in [1, 2, None, 3, 4, 5, 7, 8, 9, 10, 11]]
        )
        ok = self.hit("arithmetic_progression", rows=(3, 8), n=5)
        bad = self.hit("arithmetic_progression", rows=(3, 13), n=10)
        self.assertEqual(self.check([ok, bad])[0], [bad])

    def test_categories_do_not_hide_sequence_or_exact_matches(self):
        for ext in (".xlsx", ".csv", ".tsv"):
            self.write(
                [["Class", "Arm (0=placebo, 1=drug)", "Measurement", "Reader 2 grade"]]
                + [[i % 3, i % 2, i % 2, i % 4] for i in range(12)],
                ext=ext,
            )
            lower = [
                self.hit("small_diff_set", (0, 1)),
                self.hit("within_col_value_duplication", (1,)),
            ]
            high = [
                self.hit("small_diff_set", (1, 2)),
                self.hit("identical_column", (1, 2)),
                self.hit("within_col_value_duplication", (2,)),
                self.hit("within_col_value_duplication", (3,)),
                self.hit("rounded_to_half_or_int", (3,)),
                self.hit("many_equal_pairs", (0, 1)),
                self.hit("exact_linear", (0, 1), slope=-1, intercept=1),
            ]
            for name in (
                "ordered block repeated",
                "RNG replay candidate",
                "formula / literal among formulas",
                "within-image registration",
                "short ordered column match",
            ):
                h = self.hit("small_diff_set", (0, 1))
                h["test"] = name
                high.append(h)
            keep, out, counts = self.check(lower + high)
            self.assertEqual(keep, high)
            self.assertEqual(counts["category"], len(lower))

    def test_grade_and_digit_concentration_stay_visible(self):
        self.write(
            [["Grade", "Response grade", "Sex", "Group (0=A, 1=B, 2=C)"]]
            + [[min(i + 1, 5), min(i + 1, 5), i % 2, i % 2] for i in range(20)]
        )
        strong = [
            self.hit("within_col_value_duplication", rows=(2, 21), dup_value=5),
            self.hit("rounded_to_half_or_int", rows=(2, 21)),
            self.hit("within_col_value_duplication", (3,), rows=(2, 21)),
        ]
        weak = self.hit("within_col_value_duplication", (2,), rows=(2, 21))
        self.assertEqual(self.check(strong + [weak])[0], strong)

    def test_only_explain_differences_forced_by_the_code_sets(self):
        self.write(
            [["Grade", "Class", "Status", "Event"]]
            + [[i % 5 + 1, (i + 1) % 5 + 1, i % 2, (i // 2) % 2] for i in range(24)]
        )
        strong = [
            self.hit("small_diff_set", (0, 1), (2, 25)),
            self.hit("small_diff_set", (0, 2), (2, 13)),
            self.hit("small_diff_set", (2, 3), (2, 9)),
        ]
        weak = [
            self.hit("small_diff_set", (0, 2), (2, 25)),
            self.hit("small_diff_set", (2, 3), (2, 25)),
        ]
        self.assertEqual(self.check(strong + weak)[0], strong)

    def test_incomplete_records_remain_visible(self):
        self.write([["Subject ID", "Event"]] + [[i, i % 2] for i in range(12)])
        hits = []
        for key, value in [
            ("step", None),
            ("step", float("inf")),
            ("step", True),
            ("col_idx", "0"),
            ("block", None),
            ("col", []),
            ("rule", None),
        ]:
            h = self.hit("arithmetic_progression")
            h["details"][key] = value
            hits.append(h)
        bad = self.hit("arithmetic_progression")
        bad["locations"][1] = None
        hits.extend(
            [
                bad,
                self.hit("exact_linear", (0, 1)),
                self.hit("sum_constant", (0, 1)),
                self.hit("small_diff_set", (1, 1)),
            ]
        )
        del hits[0]["details"]["step"]
        self.assertEqual(self.check(hits)[0], hits)

    def test_disjoint_nonblank_rows_do_not_explain_a_pair(self):
        self.write(
            [["Arm", "Event"]]
            + [
                [i % 3 if i < 12 else None, i % 2 if i >= 12 else None]
                for i in range(24)
            ]
        )
        h = self.hit("small_diff_set", (0, 1), (2, 25), n=12)
        self.assertEqual(self.check([h])[0], [h])

    def test_ambiguous_types(self):
        for col, values in [
            ("Dose", [1, 0] * 6),
            ("0.0=no and 1.0=yes", [0, 1] * 6),
            ("Grade", [1, 2, 3] * 3 + [4, 5, 0.5]),
            ("Group", [0, 1, 2] * 3 + [0, 1, 200]),
            ("Concentration (mg)", [1] * 9 + [0] * 3),
            ("Group", [0, 1] * 5 + ["New assay", 3]),
        ]:
            self.write([[col]] + [[x] for x in values])
            self.assertFalse(self.check([self.hit("within_col_value_duplication")])[1])

    def test_no_inference_without_verified_source(self):
        rows = [["Record ID"]] + [[i] for i in range(12)]
        for mode in ("hidden", "missing", "hash", "budget", "unknown"):
            with self.subTest(mode=mode):
                self.write(rows, hidden=mode == "hidden")
                if mode == "missing":
                    self.path.unlink()
                if mode == "hash":
                    self.path.write_bytes(b"changed")
                if mode == "unknown":
                    self.inputs = {}
                with patch("table_review.MAX_CELLS", 1 if mode == "budget" else 100):
                    keep, out, summary = self.check(
                        [self.hit("arithmetic_progression")]
                    )
                    self.assertFalse(out)
                    self.assertTrue(summary["skipped"])

    def test_duplicate_ignores_block_padding_but_not_distinct_evidence(self):
        h = self.hit("small_diff_set", (1, 2))
        nested = self.hit("small_diff_set", (1, 2), (3, 13))
        nested["details"]["block"]["cols"] = "2-3"
        separate = [
            self.hit("small_diff_set", (1, 2), (4, 13)),
            self.hit("small_diff_set", (0, 2)),
            self.hit("small_diff_set", (1, 2), (3, 14)),
            self.hit("small_diff_set", (1, 2), rule="different"),
        ]
        for pos in [0, 1]:
            x = self.hit("small_diff_set", (1, 2))
            x["locations"][pos] += "-different"
            separate.append(x)
        keep, out, counts = self.check([nested, h] + separate)
        self.assertEqual(keep, [h] + separate)
        self.assertEqual(out[0]["duplicate_of"], h["id"])
        self.assertEqual(counts["duplicate"], 1)

    def test_sum_link_requires_same_constants_and_rows(self):
        linear = self.hit("exact_linear", (0, 1), slope=-1, intercept=2)
        dup = self.hit("sum_constant", (0, 1), sum=2)
        distinct = [
            self.hit("sum_constant", (0, 1), sum=3),
            self.hit("sum_constant", (1, 2), sum=2),
            self.hit("sum_constant", (0, 1), (3, 14), sum=2),
        ]
        keep, out, _ = self.check([dup, linear] + distinct)
        self.assertEqual(keep, [linear] + distinct)
        self.assertEqual(out[0]["duplicate_of"], linear["id"])

    def test_archive_verification_and_links(self):
        self.write([["Sex", "Grade"]] + [[i % 2, i % 3] for i in range(12)])
        h = self.hit("small_diff_set", (0, 1))
        dup = self.hit("small_diff_set", (0, 1), (3, 13))
        keep, out, counts = self.check([h, dup])
        self.assertFalse(keep)
        doc = dict(
            signals=keep,
            observations=out,
            inputs=self.inputs,
            coverage={"table_review": counts},
        )
        table_context(self.folder, doc)
        html = (self.folder / "table-context.html").read_text(encoding="utf-8")
        self.assertIn('href="#E00001"', html)
        self.assertIn('id="E00002"', html)
        out[1]["duplicate_of"] = "E77777"
        with self.assertRaises(ValueError):
            validate(doc, out)

    def test_merged_headers_require_real_combinatorial_bound(self):
        rows = [["Repeated observations", None, None, None]] + [
            [i % 2, int(i % 5 == 0), i % 4, i % 5] for i in range(18)
        ]
        self.write(rows)
        h = self.hit("small_diff_set", (0, 1), (2, 19))
        keep = [
            self.hit("small_diff_set", (2, 3), (2, 19)),
            self.hit("identical_column", (0, 1), (2, 19)),
            self.hit("within_col_value_duplication", (0,), (2, 19)),
        ]
        self.assertEqual(self.check([h] + keep)[0], [h] + keep)
        wb = load_workbook(self.path)
        wb.active.merge_cells("A1:D1")
        wb.save(self.path)
        wb.close()

        self.inputs[str(self.path)] = {
            "sha256": sha256(self.path.read_bytes()).hexdigest(),
            "sheets": [{"sheet": self.sheet, "member": "xl/worksheets/sheet1.xml"}],
            "xl/worksheets/sheet1.xml": {"counts": {}},
        }
        live, out, _ = self.check([h] + keep)
        self.assertEqual(live, keep)
        self.assertIn("A1:D1", out[0]["context_reason"])

    def test_permutations_and_rounding_cannot_create_evidence(self):
        self.assertFalse(routing._forced_difference([0, 1] * 4, [1, 0] * 4, 3))
        self.assertFalse(routing._forced_difference([0, 1] * 4, [0, 1.0000001] * 4, 4))
        self.assertTrue(routing._forced_difference([0, 1] * 4, [0] * 7 + [1], 3))
        self.assertFalse(routing._forced_difference([0, 1] * 4, [0] * 7 + [1], 2))
        for x, y in [
            ([1] * 4 + [2, 2], [0, 1] * 3),
            ([1] * 6, [1, 2, 3] * 2),
            ([1, 2] * 3, [0] * 5 + [1]),
        ]:
            self.assertTrue(routing._forced_difference(x, y, 4))
            for order in set(itertools.permutations(y)):
                self.assertIn(len({a - b for a, b in zip(x, order)}), range(2, 5))

    def paired(self, values, special=None):
        self.write([["A", "B", "C", "D", "E", "F"]] + values)
        hits = []
        for n, row in enumerate(values, 2):
            if n == special:
                continue
            h = self.hit("small_diff_set", (0, 1))
            h.update(
                test="ordered series repeated",
                locations=[
                    str(self.path) + f"::Test!{a}{n}:{b}{n}"
                    for a, b in [("A", "C"), ("D", "F")]
                ],
                details={"n": 3, "occurrences": 2},
            )
            hits.append(h)
        return hits

    def test_coherent_block_has_one_review_and_all_original_ids(self):
        values = [[i, i + 1, i + 2] * 2 for i in range(10)]
        hits = self.paired(values)
        keep, out, counts = self.check(hits)
        self.assertEqual(keep, [hits[0]])
        self.assertEqual(len(out), 9)
        self.assertEqual(
            counts["blocks"][hits[0]["id"]]["ranges"], ["Test!A2:C11", "Test!D2:F11"]
        )
        self.assertEqual(
            counts["blocks"][hits[0]["id"]]["members"], [h["id"] for h in hits]
        )
        gap = self.paired(values, 5)
        self.assertEqual(len(self.check(gap)[0]), 2)

    def test_rounded_blanks_formulas_and_changed_sources_fail_open(self):
        for val in (1.000000001, None, "=A3", True):
            vals = [[i, i + 1, i + 2] * 2 for i in range(10)]
            vals[1][3] = val
            hits = self.paired(vals)
            self.assertEqual(self.check(hits)[0], hits)
        hits = self.paired([[i, i + 1, i + 2] * 2 for i in range(5)])
        self.path.write_bytes(b"changed")
        self.assertEqual(self.check(hits)[0], hits)

    def test_sample_sizes_not_measurement_columns(self):
        rows = [["Mean", "SD", "N", "Mean", "SEM", "N"]] + [
            [2 * i, 0.4, 3, 3 * i, 0.23, 3] for i in range(12)
        ]
        for kind in [
            "parallel",
            "ambiguous",
            "gap",
            "varying",
            "formula",
            "sd",
            "missing",
        ]:
            data = [x.copy() for x in rows]
            if kind == "ambiguous":
                data[0][0] = "Outcome"
            if kind == "gap":
                data[4][1] = None
            if kind == "varying":
                data[5][2] = data[5][5] = 2
            if kind == "formula":
                data[4][2] = "=2+1"
            if kind == "sd":
                data[2][4] = -1.2
            if kind == "missing":
                data[1][5] = None
            self.write(data)
            h = self.hit("identical_column", (2, 5), col_a="N", col_b="N")
            h["details"]["block"]["cols"] = "1-6"
            measure = self.hit("identical_column", (0, 3), col_a="Mean", col_b="Mean")
            keep, out, counts = self.check([h, measure])
            self.assertIn(measure, keep)
            self.assertEqual(len(out), int(kind == "parallel"))

    def test_missing_dimensions_and_misleading_short_dimension(self):
        import re, zipfile, io

        for tail, replace, count in [
            (0, b"", 1),
            (0, b'<dimension ref="A1:B6"/>', 1),
            (2.1, b'<dimension ref="A1:B13"/>', 0),
        ]:
            self.write(
                [["magnification_level", "true_grade"]]
                + [[i % 2, i % 3] for i in range(12)]
                + [[tail, 1]]
            )
            buf = io.BytesIO()
            with zipfile.ZipFile(self.path) as src, zipfile.ZipFile(buf, "w") as dst:
                for q in src.namelist():
                    data = src.read(q)
                    if q == "xl/worksheets/sheet1.xml":
                        data = re.sub(rb"<dimension[^>]*/>", replace, data)
                    dst.writestr(q, data)
            self.path.write_bytes(buf.getvalue())
            self.inputs[str(self.path)]["sha256"] = sha256(buf.getvalue()).hexdigest()
            h = self.hit("small_diff_set", (0, 1))
            self.assertEqual(len(self.check([h])[1]), count)

    def test_common_permutation_across_complete_rows_only(self):
        for mode in ("together", "separate", "same", "rounded", "formula"):
            rows = []
            for i in range(12):
                j = i if mode == "same" else 11 - i
                rows.append(
                    [i, i * 2, i * 3, j, j * 2 if mode != "separate" else i * 2, j * 3]
                )
            if mode == "rounded":
                rows[3][3] += 1e-8
            if mode == "formula":
                rows[3][3] = "=8"
            self.write([["a", "b", "c", "d", "e", "f"]] + rows)
            hits = []
            for a, b in zip("ABC", "DEF"):
                h = self.hit("small_diff_set", (0, 1))
                h.update(
                    test="permuted measurements",
                    details=dict(n=12),
                    locations=[str(self.path) + f"::Test!{c}2:{c}13" for c in (a, b)],
                )
                hits.append(h)
            _, out, c = self.check(hits)
            self.assertEqual(len(out), 2 if mode == "together" else 0)
            if out:
                self.assertTrue(c["blocks"][hits[0]["id"]]["permuted"])

    def test_require_explicit_grid_and_non_linear_neighbour(self):
        for label, outcome, step, expected in [
            ("2θ degree", "Intensity", 0.02, 1),
            ("Time (min)", "Absorbance", 0.5, 1),
            ("Wavelength (nm)", "Signal", -2, 1),
            ("Duration (s)", "Speed", 0.5, 0),
            ("Measurement", "Signal", 1, 0),
            ("Frequency", "Number", 1, 0),
            ("X", "Y", 2, 0),
            ("Time (s)", "Time (s)", 1, 0),
            ("Time (s)", "", 1, 0),
        ]:
            rows = [[label, outcome]] + [
                [50 + i * step, (i % 3) ** 2] for i in range(12)
            ]
            self.write(rows)
            h = self.hit("arithmetic_progression", col=label, step=step)
            self.assertEqual(len(self.check([h])[1]), expected)
            for col, x in [(0, 30.125), (0, None), (1, "=1+1")]:
                data = [r.copy() for r in rows]
                data[5][col] = x
                self.write(data)
                self.assertEqual(self.check([h])[0], [h])

    def test_exact_column_groups_keep_all_members_and_exclude_near_matches(self):
        for kind in ("literal", "almost", "formula", "missing"):
            rows = [["Group A", "Group B", "Group C", "Group D"]] + [
                [i, i, i, i] for i in range(12)
            ]
            if kind == "almost":
                rows[1][2] += 1e-12
            if kind == "formula":
                rows[2][2] = "=1"
            if kind == "missing":
                rows[3][2] = None
            self.write(rows)
            hits = [
                self.hit("identical_column", ij)
                for ij in itertools.combinations(range(4), 2)
            ]
            keep, out, summary = self.check(hits)
            grp = summary["blocks"][keep[0]["id"]]
            self.assertEqual(len(out), 5 if kind == "literal" else 2)
            self.assertEqual(grp["columns"], 4 if kind == "literal" else 3)
            if kind != "literal":
                self.assertNotIn("Test!C2:C13", grp["ranges"])
                self.assertIn(hits[1], keep)

    def test_atomic_codes_require_complete_coordinate_schema(self):
        for variation in (
            "source",
            "wrong labels",
            "fraction",
            "blank",
            "formula",
            "broken index",
            "out of range",
            "nonzero type",
        ):
            rows = [
                [
                    "Center Number",
                    "Atomic Number",
                    "Atomic Type",
                    "Coordinates (Angstroms)",
                ],
                [None, None, None, "X", "Y", "Z"],
            ] + [[i + 1, [1, 6, 8][i % 3], 0, i, 2 * i, 5 - i] for i in range(12)]
            if variation == "wrong labels":
                rows[0][1] = "Mass"
            if variation == "fraction":
                rows[3][1] = 3.2
            if variation == "blank":
                rows[3][5] = None
            if variation == "formula":
                rows[3][3] = "=A3"
            if variation == "broken index":
                rows[5][0] = 66
            if variation == "out of range":
                rows[5][1] = 200
            if variation == "nonzero type":
                rows[6][2] = 1
            self.write(rows)
            hits = [
                self.hit(k, idx, (3, 14), dup_value=6)
                for k, idx in [
                    ("arithmetic_progression", (0,)),
                    ("within_col_value_duplication", (1,)),
                    ("small_diff_set", (1, 2)),
                    ("arithmetic_progression", (3,)),
                    ("small_diff_set", (3, 4)),
                ]
            ]
            for h in hits:
                h["details"]["block"]["cols"] = "1-6"
            live, out, _ = self.check(hits)
            self.assertEqual(live, hits[3:] if variation == "source" else hits)

    def test_forced_differences_with_headings_do_not_hide_restricted_pairs(self):
        d = self.hit(
            "small_diff_set",
            (0, 1),
            rule="col[1] - col[0] only takes 3 discrete values",
        )
        x = [0] * 4 + [1] * 8
        for y, n in [
            ([0, 1] * 6, 1),
            ([0, 1, 1] * 4, 0),
            ([0] * 6 + [1] * 6, 0),
            ([0] * 5 + [None] + [1] * 6, 0),
            ([0, 1.000001] * 6, 0),
        ]:
            self.write([["Total sample count", "Status"]] + list(zip(x, y)))
            self.assertEqual(self.check([d])[2]["constraint"], n)

    def test_minimum_forced_equal_pairs_only(self):
        for shift in (0, 1, 3):
            xs = [int(i < 3) for i in range(12)]
            ys = [int(shift <= i < shift + 3) for i in range(12)]
            eq = sum(a == b for a, b in zip(xs, ys))
            hit = self.hit(
                "many_equal_pairs", (0, 1), rule=f"col[0] == col[1] in {eq}/12 rows"
            )
            self.write([["Total sample count", "Event"]] + list(zip(xs, ys)))
            self.assertEqual(self.check([hit])[2]["constraint"], int(shift == 3))
            hit["details"]["rule"] = "missing count"
            self.assertEqual(self.check([hit])[0], [hit])

    def test_zero_tenths_explain_only_the_coarse_digits(self):
        h = self.hit(
            "row_pair_digit_coupling",
            rows=(2, 3),
            row_a_idx=1,
            row_b_idx=2,
            n=12,
            rule="rows 2 and 3: first decimal digit matches 12/12; ones+decimal matches 12/12; coarse 10-step differences 0/12",
        )
        h["details"]["block"]["cols"] = "1-12"
        h["details"].pop("col_idx")
        for value, expect in [
            (0.05, 1),
            (-0.09, 1),
            (0.1, 0),
            (0.09999999999, 0),
            (None, 0),
            (True, 0),
            ("=1/20", 0),
            (-0.12, 0),
        ]:
            self.write(
                [
                    ["sample"] * 12,
                    [i / 2000 for i in range(12)],
                    [value] + [i / 3000 for i in range(11)],
                ]
            )
            self.assertEqual(self.check([h])[2]["constraint"], expect)
        h["details"]["row_a_idx"] = 2
        self.assertEqual(self.check([h])[0], [h])

    def test_flat_lines_appear_together_but_measurements_keep_their_own_alerts(self):
        rows = [[1, 2, 3, 4, 5, 6, 7, 8] for i in range(12)]
        for i, row in enumerate(rows):
            row[6] += i * 1e-10
            row[7] += i * 1e-10
        self.write([list("ABCDEFGH")] + rows)
        pairs = [(0, 1), (1, 2), (3, 4), (3, 5), (6, 7), (2, 6)]
        hits = [
            self.hit("constant_offset", (a, b), rule=f"col[{b}] = col[{a}] + {b-a}")
            for a, b in pairs
        ]
        for h in hits:
            h["details"]["block"]["cols"] = "1-8"
        keep, out, c = self.check(hits)
        self.assertEqual(keep, [hits[i] for i in (0, 2, 4, 5)])
        self.assertEqual(
            [x["values"] for x in c["blocks"].values()], [[1, 2, 3], [4, 5, 6]]
        )
        rows[0][1] = "=2"
        self.write([list("ABCDEFGH")] + rows)
        self.assertEqual(len(self.check(hits)[1]), 1)

    def test_compare_equal_counts_and_differences_once_with_both_visible(self):
        for change in (
            "none",
            "near",
            "missing",
            "offset",
            "different rows",
            "different columns",
        ):
            data = [["Response", "Expected", "Other"]] + [
                [i, i + int(i % 5 == 0), i] for i in range(12)
            ]
            if change == "near":
                data[2][1] += 1e-8
            if change == "missing":
                data[2][0] = None
            if change == "offset":
                data[2][1] += 5
            self.write(data)
            a = self.hit(
                "many_equal_pairs", (0, 1), rule="col[0] == col[1] in 9/12 rows"
            )
            b = self.hit(
                "small_diff_set",
                (0, 2 if change == "different columns" else 1),
                (3 if change == "different rows" else 2, 13),
                rule="col[1] - col[0] only takes 2 discrete values",
            )
            live, out, c = self.check([a, b])
            if change == "none":
                self.assertEqual(c["blocks"][a["id"]]["frequencies"], [[0, 9], [1, 3]])
                self.assertEqual(live, [a])
            else:
                self.assertEqual(live, [a, b])

    def test_ambiguous_headers_and_identifier_next_to_time(self):
        d = self.hit(
            "small_diff_set",
            (0, 1),
            rule="col[1] - col[0] only takes 3 discrete values",
        )
        for a, b in [
            ("B", "C"),
            ("Dose", "Status"),
            ("Class", "Signal"),
            ("Grade", "=1"),
        ]:
            self.write([[a, b]] + list(zip([0] * 4 + [1] * 8, [0, 1] * 6)))
            self.assertEqual(self.check([d])[0], [d])
        self.write(
            [["Time (h)", "Sample ID"]] + [[i * 2, 1 + i % 5] for i in range(12)]
        )
        h = self.hit("arithmetic_progression", col="Time (h)", step=2)
        self.assertEqual(self.check([h])[0], [h])

    def test_distinct_roles_and_ambiguous_names_remain_separate(self):
        for a, b in [
            ("B", "C"),
            ("Measure", "Patient ID"),
            ("Index", "Intensity"),
            ("Dose", "=C1"),
        ]:
            self.write([[a, b]] + [[i, i + int(i % 5 == 0)] for i in range(12)])
            hits = [
                self.hit(
                    "many_equal_pairs", (0, 1), rule="col[0] == col[1] in 9/12 rows"
                ),
                self.hit(
                    "small_diff_set",
                    (0, 1),
                    rule="col[1] - col[0] only takes 2 discrete values",
                ),
            ]
            self.assertEqual(self.check(hits)[0], hits)
        for label in [
            "No. cancer cells",
            "No. of lesions",
            "No. of sample",
            "No. cells per patient",
        ]:
            self.write([[label]] + [[i + 1] for i in range(12)])
            h = self.hit("arithmetic_progression", col=label)
            self.assertEqual(self.check([h])[0], [h])

    def test_separate_intervals_on_same_grid_retain_breaks(self):
        for case in (
            "aligned",
            "misaligned",
            "same values",
            "gap",
            "hidden",
            "altered",
            "wrong shift",
            "overlap",
            "unsorted",
        ):
            rows = [[i, i * 2, i, i * 2 + int(i == 6)] for i in range(12)]
            if case == "misaligned":
                rows[6][2] += 1e-9
            if case == "same values":
                rows[6][3] = rows[6][1]
            if case == "gap":
                rows[5][1] = None
            if case == "altered":
                rows[2][3] += 1e-10
            if case == "unsorted":
                rows[4][2] = rows[4][0] = 0
            self.write([["t", "a", "t", "b"]] + rows, hidden=case == "hidden")
            hits = []
            for i, j in [(2, 6), (9, 13)]:
                if case == "overlap" and i == 9:
                    i, j = 5, 7
                k = int(case == "wrong shift" and i == 9)
                h = self.hit("small_diff_set", (0, 1))
                h.update(
                    test="ordered block repeated",
                    locations=[
                        str(self.path) + f"::Test!B{i}:B{j}",
                        str(self.path) + f"::Test!D{i+k}:D{j+k}",
                    ],
                    details=dict(occurrences=2, n=j - i + 1),
                )
                hits.append(h)
            active, out, c = self.check(hits)
            if case in ("aligned", "same values"):
                q = c["blocks"][hits[0]["id"]]
                self.assertEqual(
                    [q["marked"], q["exact"], q["rows"]],
                    [10, 11 + int(case == "same values"), 12],
                )
                self.assertEqual(len(out), 1)
            else:
                self.assertEqual(active, hits)

    def test_sparse_pairs_match_the_detector_count_without_using_a_formula(self):
        for kind in ("valid", "wrong n", "formula", "disjoint", "text"):
            values = [[int(i >= 4), i % 2] for i in range(12)] + [[0, None], [None, 1]]
            if kind == "wrong n":
                values[-1][0] = 0
            if kind == "disjoint":
                values[0][1] = None
            if kind == "formula":
                values[-2][1] = "=1"
            if kind == "text":
                values[-1][0] = "N/A"
            self.write([["Total sample count", "Event"]] + values)
            h = self.hit(
                "small_diff_set",
                (0, 1),
                (2, 15),
                n=12,
                rule="col[1] - col[0] only takes 3 discrete values",
            )
            live, out, c = self.check([h])
            if kind == "valid":
                self.assertIn("12 of 14", out[0]["context_reason"])
            else:
                self.assertEqual(live, [h])

    def test_records_linked_from_other_detectors_keep_an_independent_decision(self):
        hits = self.paired([[i, i + 1, i + 2] * 2 for i in range(3)])
        for key in (
            "curve_pair_indices",
            "replay_index",
            "agreement_index",
            "repeated_prefix",
        ):
            hits[1]["details"][key] = [0]
            self.assertEqual(self.check(hits)[0], hits)
            del hits[1]["details"][key]
        hits[1]["locations"] = None
        self.assertEqual(self.check(hits)[0], hits)

    def test_rectangles_keep_both_directions_and_reject_hidden_sources(self):
        values = [[i, i + 1, i + 2] * 2 for i in range(10)]
        hits = self.paired(values)
        for a, b in zip("ABC", "DEF"):
            h = self.hit("small_diff_set", (0, 1))
            h.update(
                test="ordered series repeated",
                locations=[str(self.path) + f"::Test!{col}2:{col}11" for col in (a, b)],
                details={"n": 10, "occurrences": 2},
            )
            hits.append(h)
        live, moved, s = self.check(hits)
        self.assertEqual(len(live), 1)
        self.assertCountEqual(
            s["blocks"][live[0]["id"]]["members"], [h["id"] for h in hits]
        )
        self.assertTrue(all(h["duplicate_of"] == live[0]["id"] for h in moved))
        self.inputs[str(self.path)]["sheet1"]["counts"]["hidden_col"] = 1
        self.assertEqual(self.check(hits)[0], hits)
        self.inputs[str(self.path)]["sheet1"]["counts"]["hidden_col"] = 0
        with patch("table_blocks._load", side_effect=ValueError("budget")):
            self.assertEqual(self.check(hits)[0], hits)

    def test_full_block_worklist_and_linked_records(self):
        values = [[i, i + 1, i + 2] * 2 for i in range(10)]
        hits = self.paired(values)
        for h in hits:
            h["image"] = None
        live, moved, s = self.check(hits)
        data = dict(
            signals=live,
            observations=moved,
            coverage={"table_review": s},
            inputs=self.inputs,
            staged_aliases={},
            gaps=[],
            args={},
        )
        before = deepcopy(data)
        publish(self.folder, data)
        self.assertEqual(data, before)
        a = (self.folder / "worklist.html").read_text(encoding="utf-8")
        b = (self.folder / "table-context.html").read_text(encoding="utf-8")
        for page in (a, b, (self.folder / "index.html").read_text(encoding="utf-8")):
            self.assertIn("Test!A2:C11", page)
            self.assertIn("Test!D2:F11", page)
            self.assertIn("30 values", page)
        self.assertIn('href="worklist.html#E00001"', b)
        for h in moved:
            self.assertIn('id="' + h["id"] + '"', b)
            self.assertIn('href="table-context.html#' + h["id"] + '"', a)
        self.assertIn("Test!A3:C3", b)
        self.assertEqual(
            [x["id"] for x in json.loads((self.folder / "review.json").read_bytes())],
            ["E00001"],
        )
        self.assertNotIn("review_block", a)
        s["blocks"][live[0]["id"]]["members"].pop()
        with self.assertRaises(ValueError):
            validate(data, moved)

    def test_block_view_escapes_locations_and_includes_differences(self):
        from priorities import for_review, label, review_priority
        from workbench import lead

        block = dict(
            kind="differences",
            rows=12,
            columns=2,
            frequencies=[[-1, 3], [0, 9]],
            equal=9,
            members=["E00001", "E00002"],
            ranges=["<a>!A2:A13", "<a>!B2:B13"],
        )
        h = self.hit("many_equal_pairs", (0, 1))
        v = for_review({"coverage": {"table_review": {"blocks": {h["id"]: block}}}}, h)
        html = lead(v, {})
        self.assertLessEqual(review_priority(v)[0], 1)
        self.assertIn("9 of 12", label(v))
        self.assertIn("-1 in 3 rows", html)
        self.assertNotIn("<a>!", html)
        self.assertIn("&lt;a&gt;!A2:A13", html)

    def test_sheet_and_source_boundaries_are_not_joined(self):
        hits = self.paired([[i, i + 1, i + 2] * 2 for i in range(3)])
        h = hits[1]
        raw = deepcopy(h)
        for value in (
            "other.xlsx::Test!D3:F3",
            str(self.path) + "::Other!D3:F3",
            str(self.path) + "::Test!D4:F4",
        ):
            h["locations"][1] = value
            self.assertEqual(self.check(hits)[0], hits)
        hits[1] = raw
        hits[1]["details"]["occurrences"] = 3
        self.assertEqual(self.check(hits)[0], hits)

    def test_broken_group_does_not_mask_an_independent_review(self):
        hits = self.paired([[i, i + 1, i + 2] * 2 for i in range(6)])
        hits[1]["details"]["replay_index"] = 0
        hits[3]["details"]["repeated_prefix"] = [{"first": "foo", "again": "bar"}]
        self.assertEqual(self.check(hits)[0], hits[:5])


if __name__ == "__main__":
    unittest.main()
