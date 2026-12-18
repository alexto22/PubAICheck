"""Check reported quantities against source values and retain competing interpretations."""

import math
from collections import defaultdict
from decimal import Decimal
import numpy as np
from openpyxl.utils import get_column_letter as col
from scipy.optimize import linear_sum_assignment


def clean(s):
    return " ".join(str(s).casefold().split())


def statistic(y):
    n = len(y)
    mu = float(np.mean(y))
    sd = float(np.std(y, ddof=1)) if n > 1 else None
    return dict(
        n=n,
        mean=mu,
        sd=sd,
        sem=sd / math.sqrt(n) if n > 1 else None,
        total=math.fsum(y),
    )


def consistent(value, quant):
    if value is None:
        return False
    if isinstance(quant, dict):
        if set(quant) != {"low", "high"}:
            raise ValueError("specify low and high for an interval")
        lo, hi = float(quant["low"]), float(quant["high"])
    else:
        if not isinstance(quant, str) or len(quant) > 64:
            raise ValueError("use printed decimal strings or explicit intervals")
        centre = Decimal(quant)
        if not centre.is_finite() or abs(centre.as_tuple().exponent) > 100:
            raise ValueError("invalid printed decimal")
        pad = Decimal(".5").scaleb(centre.as_tuple().exponent)
        lo, hi = map(float, (centre - pad, centre + pad))
    if not math.isfinite(lo) or not math.isfinite(hi) or hi < lo:
        raise ValueError("invalid interval")
    return (
        lo <= value <= hi
        or math.isclose(value, lo, abs_tol=1.0e-13, rel_tol=1.0e-13)
        or math.isclose(value, hi, abs_tol=1.0e-13, rel_tol=1.0e-13)
    )


def relation(reported, observed):
    if not 1 <= len(reported) == len(observed) <= 48 or set(reported) != set(observed):
        raise ValueError(
            "Use 1–48 uniquely named groups in the same units on both sides."
        )
    keys = list(reported)

    def compare(x, y):
        if not x or set(x) - {"n", "mean", "sd", "sem", "total"}:
            raise ValueError("use n, mean, sd, sem or total")
        if "n" in x and (type(x["n"]) is not int or x["n"] < 1):
            raise ValueError("n must be a positive integer")
        return {
            k: (v == y[k] if k == "n" else consistent(y[k], v)) for k, v in x.items()
        }

    checks = {k: compare(reported[k], observed[k]) for k in keys}
    possible = np.array(
        [[all(compare(reported[k], observed[j]).values()) for j in keys] for k in keys]
    )

    def match(m):
        ii, jj = linear_sum_assignment(~m)
        if m[ii, jj].all():
            return jj

    first = match(possible)
    unique = first is not None
    if unique:
        for i, j in enumerate(first):
            tmp = possible.copy()
            tmp[i, j] = False
            if match(tmp) is not None:
                unique = False
                break
    return dict(
        checks=checks,
        consistent=bool(np.diag(possible).all()),
        feasible={
            k: [j for l, j in enumerate(keys) if possible[i, l]]
            for i, k in enumerate(keys)
        },
        unique=unique,
        compatible_order=[keys[l] for l in first] if unique else None,
        alternate_order_only=bool(unique and not np.diag(possible).all()),
    )


def loc(name, c, rows):
    return name + "!" + col(c) + str(rows[0]) + ":" + col(c) + str(rows[-1])


def contiguous(rows):
    return len(rows) > 0 and rows[-1] - rows[0] + 1 == len(rows)


def run_labels(name, c, rows):
    if not rows:
        return []
    cuts = (
        [0]
        + [i for i in range(1, len(rows)) if rows[i] != rows[i - 1] + 1]
        + [len(rows)]
    )
    return [loc(name, c, rows[i:j]) for i, j in zip(cuts, cuts[1:])]


class Agreement:
    """Only explicit group links and independently supported arithmetic are promoted."""

    def __init__(self, a):
        self.a = a
        self.summary = a.cover["group and count checks"] = dict(
            named_tables=0,
            comparisons=0,
            exact_counts=0,
            count_columns=0,
            shared_ends=0,
            record_order=0,
            unmapped=0,
            policy="No inference about independence from row counts.",
        )
        self.counts = []
        self.suffixes = defaultdict(list)
        self.points = 0
        self.clipped = False
        self.records = []
        self.context = []
        self.i = 0
        self.int_groups = defaultdict(list)
        self.last = None

    def save(self, t, locations, rec, caption=None):
        if len(self.records) >= 600:
            if not self.clipped:
                self.a.skip(
                    "agreement", "tables", "600 linked records retained. Split sources."
                )
            self.clipped = True
            return
        rec["locations"] = locations
        rec["method"] = t
        if caption:
            self.a.hit(
                "agreement / " + t,
                locations,
                dict(
                    label=caption, agreement_index=len(self.records), review_only=True
                ),
            )
            rec["signal"] = self.a.hits[-1]["id"]
        self.records.append(rec)

    def table(self, name, grid, words):
        book = name.split("::", 1)[0]
        if book != self.last:
            self.last = book
            self.int_groups.clear()
            self.suffixes.clear()
            self.points = 0
        self.i += 1
        if not grid or not words:
            return
        self.explicit(name, grid, words)
        if len(grid) < 20:
            return
        self.order(name, grid, words)
        cols = defaultdict(list)
        for r, row in enumerate(grid, 1):
            for c, v in enumerate(row[:384], 1):
                if v is not None:
                    cols[c].append((r, v))
        if max(map(len, grid)) > 384:
            self.a.skip(
                "count comparisons",
                name,
                "First 384 columns only for count-to-measurement checks.",
            )
        for c, pairs in cols.items():
            if len(pairs) < 4:
                continue
            rows, y = zip(*pairs)
            heading = next(
                (
                    words[(r, c)]
                    for r in range(rows[0] - 1, max(0, rows[0] - 5), -1)
                    if (r, c) in words
                ),
                "",
            )
            if not heading:
                continue
            key = clean(heading)
            if (
                min(y) >= 0
                and max(y) < 1.0e7
                and all(v == int(v) for v in y)
                and len(set(y)) > 1
                and contiguous(rows)
            ):
                self.summary["count_columns"] += 1
                self.int_groups[key].append(
                    dict(
                        sheet=self.i,
                        source=name,
                        column=c,
                        heading=heading,
                        total=int(sum(y)),
                        cells=loc(name, c, rows),
                        n=len(rows),
                    )
                )
                continue
            if len(y) < 20 or len(set(y)) < 8 or all(v == int(v) for v in y):
                continue
            potential = [
                v
                for v in self.int_groups[key]
                if 0 < self.i - v["sheet"] <= 3 and 0 < v["total"] <= len(y)
            ]
            exact = [v for v in potential if v["total"] == len(y)]
            if len(exact) == 1 and contiguous(rows):
                self.summary["exact_counts"] += 1
                self.save(
                    "compatible count",
                    [exact[0]["cells"], loc(name, c, rows)],
                    dict(
                        count=exact[0],
                        entries=len(y),
                        interpretation="Arithmetic agreement only. Confirm the group mapping and one output per counted object.",
                    ),
                )
            suffix = y[-12:]
            for earlier in self.suffixes.get(suffix, [])[:6]:
                if earlier["source"] == name:
                    continue
                old = earlier["y"]
                orr = earlier["rows"]
                k = 0
                for j in range(1, min(len(y), len(old)) + 1):
                    if old[-j] != y[-j] or (
                        j > 1
                        and (rows[-j] + 1 != rows[1 - j] or orr[-j] + 1 != orr[1 - j])
                    ):
                        break
                    k = j
                if k < 12 or len(set(y[-k:])) < 6:
                    continue
                self.summary["shared_ends"] += 1
                prefix = len(y) - k
                if prefix < 1:
                    continue
                selected = [v for v in potential if v["total"] == prefix]
                if len(selected) != 1 or not contiguous(rows[:prefix]):
                    continue
                count = selected[0]
                source = loc(earlier["source"], earlier["column"], orr[-k:])
                tail = loc(name, c, rows[-k:])
                rec = dict(
                    heading=heading,
                    count=count,
                    entries=len(y),
                    expected_if_linked=prefix,
                    shared_tail=k,
                    prefix_range=loc(name, c, rows[:prefix]),
                    tail_range=tail,
                    reference_range=source,
                    intervening_blank_or_nonnumeric_rows=rows[prefix]
                    - rows[prefix - 1]
                    - 1,
                    prior_compatible_counts=earlier["exact"],
                    other_count_candidates=potential[:8],
                    interpretation="Confirm that the count sheet maps to these measurements. Check residual spreadsheet values, common controls, exclusions and plotted ranges.",
                )
                self.save(
                    "count and repeated tail",
                    [count["cells"], rec["prefix_range"], tail, source],
                    rec,
                    f"{prefix} counts fit the prefix. The final {k} of {len(y)} values repeat another column.",
                )
            if self.points + len(y) <= 550000 and len(self.suffixes[suffix]) < 6:
                self.suffixes[suffix].append(
                    dict(y=y, rows=rows, column=c, source=name, exact=exact[:5])
                )
                self.points += len(y)
            elif not self.clipped:
                self.a.skip(
                    "agreement", name, "Tail comparison storage limit. Split sources."
                )
                self.clipped = True

    def order(self, name, grid, words):
        # A near-sort is a locator for a reviewer, never an independent signal.
        for (r, c), heading in words.items():
            if r > 10 or clean(heading) not in {
                "sample id",
                "record id",
                "patient id",
                "subject id",
                "case id",
                "row id",
                "sequence",
                "index",
            }:
                continue
            v = [row[c - 1] if c <= len(row) else None for row in grid[r:]]
            while v and v[-1] is None:
                v.pop()
            if (
                len(v) < 24
                or any(x is None or x != int(x) for x in v)
                or len(set(v)) != len(v)
            ):
                continue
            d = np.diff(v)
            sgn = 1 if (d > 0).sum() > (d < 0).sum() else -1
            breaks = np.flatnonzero(d * sgn < 0)
            if not 1 <= len(breaks) <= min(4, len(d) // 20):
                continue
            self.summary["record_order"] += 1
            if len(self.context) < 150:
                self.context.append(
                    dict(
                        source=name,
                        column=col(c),
                        header=heading,
                        rows=len(v),
                        transitions=[
                            dict(cells=loc(name, c, [r + 1 + int(j), r + 2 + int(j)]))
                            for j in breaks
                        ],
                        meaning="Check sorting, late records and batch boundaries. Do not infer an edit from ordering alone.",
                    )
                )

    def explicit(self, name, grid, words):
        headers = defaultdict(dict)
        for (r, c), word in words.items():
            if r <= 50 and c <= 256:
                headers[r][c] = clean(word)
        for r, items in headers.items():
            if not {"group", "value", "reported group"} <= set(items.values()):
                continue
            rev = {v: k for k, v in items.items()}
            fields = {
                k: rev[k] for k in ("mean", "sd", "sem", "n", "total") if k in rev
            }
            if not fields or len(items) != len(rev):
                continue
            self.summary["named_tables"] += 1
            observed = defaultdict(list)
            addresses = defaultdict(list)
            given = {}
            refs = {}

            def cell(i, j):
                row = grid[i - 1]
                return row[j - 1] if j <= len(row) else None

            bad = False
            for i in range(r + 1, len(grid) + 1):
                h = clean(words.get((i, rev["group"]), ""))
                rr = clean(words.get((i, rev["reported group"]), ""))
                v = cell(i, rev["value"])
                vv = {k: cell(i, c) for k, c in fields.items()}
                if h or v is not None:
                    if not h or v is None or abs(v) > 1.0e100:
                        bad = True
                        break
                    observed[h].append(v)
                    addresses[h].append(i)
                if rr or any(vv[k] is not None for k in vv):
                    if not rr or rr in given or None in vv.values():
                        bad = True
                        break
                    if "n" in vv and (vv["n"] != int(vv["n"]) or vv["n"] < 1):
                        bad = True
                        break
                    given[rr] = {
                        k: int(v) if k == "n" else str(v).removesuffix(".0")
                        for k, v in vv.items()
                    }
                    refs[rr] = {
                        k: name + "!" + col(c) + str(i) for k, c in fields.items()
                    }
            if (
                bad
                or not given
                or len(given) > 48
                or set(given) != set(observed)
                or any(len(y) < 2 for y in observed.values())
            ):
                self.summary["unmapped"] += 1
                self.a.skip(
                    "group reconciliation",
                    name,
                    "Incomplete or ambiguous named groups. Check manually.",
                )
                continue
            obs = {k: statistic(v) for k, v in observed.items()}
            rec = relation(given, obs)
            rec.update(
                observed=obs,
                reported=given,
                measurement_ranges={
                    k: run_labels(name, rev["value"], q) for k, q in addresses.items()
                },
                reported_cells=refs,
                interpretation="Computed over visible numeric rows using sample SD. Verify rounding, experimental units, exclusions and nesting.",
            )
            self.summary["comparisons"] += 1
            label = None
            if not rec["consistent"]:
                label = (
                    "Only a different group order fits all summaries"
                    if rec["alternate_order_only"]
                    else "Named group summaries differ from their visible rows"
                )
            self.save(
                "named group summaries",
                [
                    name + "!" + col(rev["group"]) + str(r),
                    name + "!" + col(rev["reported group"]) + str(r),
                ],
                rec,
                label,
            )

    def finish(self):
        return dict(checks=self.records, order_context=self.context)
