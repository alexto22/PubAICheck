"""Recheck explicitly transcribed claims with documented assumptions and rounding."""

import csv
import math
from decimal import ROUND_CEILING, ROUND_FLOOR
from decimal import Decimal as D

from scipy import stats


def bounds(text):
    x = D(text)
    if not x.is_finite():
        raise ValueError("finite decimal required")
    h = D(5).scaleb(x.as_tuple().exponent - 1)
    return x - h, x + h


def check(r):
    k = r["test"].lower().strip()
    if not r["source"].strip():
        raise ValueError("source location required")
    if k == "stars":
        p = D(r["value"])
        thresholds = list(map(D, r["parameter"].split("|")))
        if (
            not 0 <= p <= 1
            or not all(0 < x < 1 for x in thresholds)
            or thresholds != sorted(set(thresholds), reverse=True)
        ):
            raise ValueError("exact P and descending unique thresholds required")
        predicted = "*" * sum(p < x for x in thresholds) or "ns"
        if r["expected"] != "ns" and not (
            r["expected"] and set(r["expected"]) == {"*"}
        ):
            raise ValueError("transcribe ns or asterisks")
        return predicted == r["expected"], dict(expected_symbol=predicted)
    if k in ("integer_mean", "percent"):
        n = int(r["parameter"])
        if n <= 0:
            raise ValueError("n must be positive")
        lo, hi = bounds(r["value"])
        scale = D(n) / (100 if k == "percent" else 1)
        low = int((lo * scale).to_integral_value(rounding=ROUND_CEILING))
        high = int((hi * scale).to_integral_value(rounding=ROUND_FLOOR))
        if k == "percent":
            low = max(low, 0)
            high = min(high, n)
        return low <= high, dict(min_total=low, max_total=high)
    if k == "sem":
        n = int(r["parameter"])
        if n < 2:
            raise ValueError("n must be >=2")
        lo, hi = bounds(r["value"])
        q, t = bounds(r["expected"])
        if hi < 0 or t < 0:
            raise ValueError("negative SD or SEM")
        l, h = max(D(0), lo) / D(n).sqrt(), hi / D(n).sqrt()
        return l <= t and h >= q, dict(compatible_sem=[str(l), str(h)])
    if k in ("t2", "f", "chi2", "r2s"):
        values = list(map(float, r["parameter"].split("|")))
        if len(values) != (2 if k == "f" else 1) or not all(
            math.isfinite(v) and v > 0 for v in values
        ):
            raise ValueError("invalid df or n")
        lo, hi = map(float, bounds(r["value"]))
        q, t = map(float, bounds(r["expected"]))
        if D(r["expected"]) < 0 or D(r["expected"]) > 1:
            raise ValueError("numeric P required")
        x = 0 if lo <= 0 <= hi else min(abs(lo), abs(hi))
        y = max(abs(lo), abs(hi))
        if k in ("chi2", "f") and float(r["value"]) < 0:
            raise ValueError("negative statistic")
        if k == "t2":
            sf = lambda v: 2 * stats.t.sf(v, *values)
        elif k == "f":
            sf = lambda v: stats.f.sf(v, *values)
        elif k == "chi2":
            sf = lambda v: stats.chi2.sf(v, *values)
        else:
            df = values[0] - 2
            if df <= 0 or not values[0].is_integer() or abs(float(r["value"])) > 1:
                raise ValueError("invalid Pearson n or r")
            sf = lambda v: (
                0.0 if v >= 1 else 2 * stats.t.sf(v * (df / (1 - v * v)) ** 0.5, df)
            )
        l, h = float(sf(y)), float(sf(x))
        if not math.isfinite(l + h):
            raise ValueError("undefined result")
        return l <= t and h >= q, dict(compatible_p=[l, h])
    raise ValueError("unknown test")


def run(a, p, name):
    results = a.cover.setdefault("transcribed claims", [])
    with p.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ["source", "test", "value", "parameter", "expected"]:
            raise ValueError("incorrect claim header, see assets/claims.example.csv")
        before = len(results)
        for i, row in enumerate(reader, 2):
            try:
                ok, result = check(row)
                entry = dict(
                    row=i, file=name, claim=row, compatible=ok, calculation=result
                )
                results.append(entry)
                if not ok:
                    a.hit(
                        "claim / " + row["test"],
                        [name + " line " + str(i), row["source"]],
                        entry,
                    )
            except Exception as e:
                a.skip("claim", name + " line " + str(i), str(e))

        if len(results) == before:
            a.skip("claim", name, "No valid transcribed rows")
