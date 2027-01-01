"""Arithmetic and dimensional checks for independently transcribed quantities.
One group means one population, assay, dose or calibration context.
"""
from collections import defaultdict
from itertools import combinations
from math import isfinite, isclose


def evaluate(rows):
    results = []
    gaps = []
    same = defaultdict(list)
    seen = set()

    def emit(rule, idx, evidence):
        key = rule, tuple(idx)
        if key not in seen:
            results.append(dict(rule=rule, rows=list(idx), evidence=evidence))
            seen.add(key)

    def num(a):
        if type(a) not in (int, float) or not isfinite(a):
            raise ValueError("non-numeric")
        return a

    for i, row in enumerate(rows):
        try:
            loc, kind, group, data = row
            if not loc or not group or not isinstance(data, list):
                raise ValueError("source or values missing")
            if kind == "count":
                (x,) = data
                same[group, "count"].append((i, num(x)))
            elif kind == "items":
                if not data or not all(isinstance(x, str) and x.strip() for x in data):
                    raise ValueError("incomplete labels")
                same[group, "count"].append((i, len(data)))
            elif kind == "parts":
                if len(data) < 2:
                    raise ValueError("incomplete subtotal")
                same[group, "count"].append((i, sum(map(num, data))))
            elif kind == "axis":
                if len(data) < 3:
                    raise ValueError("short axis")
                a = list(map(num, data))
                steps = [round(y - x, 10) for x, y in zip(a, a[1:])]
                if max(steps) - min(steps) > max(1e-10, 0.035 * max(map(abs, steps))):
                    emit("unequal linear tick steps", [i], steps)
            elif kind == "repeat":
                rate, unit = data
                if num(rate) <= 0:
                    raise ValueError("frequency")
                same[group, "period"].append(
                    (
                        i,
                        1e9
                        / (rate * {"Hz": 1, "kHz": 1e3, "MHz": 1e6, "GHz": 1e9}[unit]),
                    )
                )
            elif kind == "span":
                a, b, n, unit = data
                if num(n) < 1 or int(n) != n:
                    raise ValueError("intervals")
                same[group, "period"].append(
                    (
                        i,
                        abs(num(b) - num(a))
                        * {"ns": 1, "us": 1e3, "ps": 0.001}[unit]
                        / n,
                    )
                )
            elif kind == "unit":
                (u,) = data
                u = (
                    u.replace("μ", "u")
                    .replace("µ", "u")
                    .replace("−", "-")
                    .replace("⁻", "-")
                    .replace("²", "2")
                    .replace(" ", "")
                    .replace("^", "")
                )
                if "mobility" in group.lower() and "m-2" in u:
                    emit("mobility inverse area", [i], u)
                if u in ("V", "mV", "uV", "A", "mA", "uA", "nA", "pA"):
                    same[group, "scale"].append((i, u))
            elif kind == "massdose":
                x, u, y, v = data
                gram = {"kg": 1000, "g": 1, "mg": 0.001, "ug": 1e-6, "ng": 1e-9}
                same[group, "dose"].append((i, num(x) * gram[u] / (num(y) * gram[v])))
            elif kind == "lanes":
                labels, n = data
                if len(labels) != num(n):
                    emit("labels versus lanes", [i], [len(labels), n, labels])
            else:
                raise ValueError("unknown quantity type")
        except (
            ValueError,
            KeyError,
            TypeError,
            ZeroDivisionError,
            AttributeError,
        ) as e:
            gaps.append([i, str(e)])
    for (g, k), members in same.items():
        for (i, x), (j, y) in combinations(members, 2):
            if k == "scale":
                if x[-1] != y[-1] or x == y:
                    continue
            elif isclose(x, y, rel_tol={"period": 0.04, "dose": 0.02}.get(k, 0)):
                continue
            emit(k + " disagreement", [i, j], [x, y])
    return results, gaps
