"""Recheck explicitly transcribed claims with documented assumptions and rounding."""

import csv
from decimal import ROUND_CEILING, ROUND_FLOOR
from decimal import Decimal as D

EXCLUDED = {"stars", "sem", "t2", "f", "chi2", "r2s"}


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
    raise ValueError("unknown test")


def run(a, p, name):
    results = a.cover.setdefault("transcribed claims", [])
    with p.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ["source", "test", "value", "parameter", "expected"]:
            raise ValueError("incorrect claim header, see assets/claims.example.csv")
        before = len(results)
        excluded = 0
        for i, row in enumerate(reader, 2):
            try:
                if (row.get("test") or "").strip().lower() in EXCLUDED:
                    excluded += 1
                    continue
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

        a.meta[name]["excluded_method_rows"] = excluded
        if len(results) == before and not excluded:
            a.skip("claim", name, "No valid transcribed rows")
