"""Evaluate structured claims only. Keep IDs and categories out of measurements."""
import math, re, itertools
from collections import defaultdict


def unit(u):
    return (
        str(u)
        .replace("μ", "u")
        .replace("µ", "u")
        .replace("−", "-")
        .replace("⁻", "-")
        .replace("²", "2")
        .replace("¹", "1")
        .replace("^", "")
        .replace(" ", "")
        .replace("·", "")
    )


def check(rows, base):
    hits = []
    gaps = []
    groups = defaultdict(list)
    columns = []

    def hit(rule, indices, detail):
        hits.append(dict(rule=rule, rows=indices, evidence=detail))

    for i, (loc, k, g, v) in enumerate(rows):
        try:
            if k == "column":
                fn, sheet, col, kind, start, end = v
                if kind != "measurement":
                    continue
                from openpyxl import load_workbook
                from openpyxl.utils import column_index_from_string

                assert "/" not in fn and "\\" not in fn and fn.endswith(".xlsx")
                wb = load_workbook(base / fn, read_only=True, data_only=True)
                try:
                    j = column_index_from_string(col)
                    z = [
                        a[0]
                        for a in wb[sheet].iter_rows(
                            min_row=start,
                            max_row=end,
                            min_col=j,
                            max_col=j,
                            values_only=True,
                        )
                    ]
                    if (
                        len(z) >= 8
                        and all(type(a) in (int, float) for a in z)
                        and len(set(z)) >= 6
                    ):
                        columns.append((i, z))
                finally:
                    wb.close()
                continue
            if k == "dimension":
                name, u = v
                u = unit(u)
                if "mobility" in name.lower() and re.search(
                    r"(?<![a-z])(?:c|m|u)?m-2", u
                ):
                    hit("mobility requires area", [i], u)
                continue
            if k == "measure":
                x, u = v
                u = unit(u)
                if u and "mobility" in g.lower() and "m-2" in u:
                    hit("inverse area in mobility", [i], u)
                if (
                    u == "%"
                    and re.search("response rate|^orr$|proportion", g, re.I)
                    and not 0 <= float(x) <= 100
                ):
                    hit("percentage out of range", [i], x)
                groups[k, g].append((i, [float(x)], u))
                continue
            a = list(map(float, v))
            assert all(map(math.isfinite, a))
            if k == "range":
                assert len(a) == 2
                groups[k, g].append((i, a, ""))
                continue
            if k == "axis":
                if len(a) < 3:
                    raise ValueError("Need at least three ticks to check axis spacing")
                gaps0 = [round(y - x, 10) for x, y in zip(a, a[1:])]
                if max(gaps0) - min(gaps0) > max(1e-9, 0.035 * max(map(abs, gaps0))):
                    hit("unequal linear tick steps", [i], gaps0)
            elif k == "series":
                if len(set(a)) < len(a):
                    hit("repeated time in one sequence", [i], a)
            elif k == "percent":
                n, d, p = a
                if d <= 0:
                    raise ValueError("denominator")
                if abs(n / d * 100 - p) > 0.500001 or not 0 <= n <= d:
                    hit("percentage mismatch", [i], 100 * n / d)
            elif k == "parts":
                if len(a) > 2 and abs(a[0] - sum(a[1:])) > 1e-8:
                    hit("parts disagree with total", [i], sum(a[1:]))
            elif k == "table":
                from scipy.stats import chi2_contingency, fisher_exact

                assert len(a) == 5 and all(x >= 0 and x.is_integer() for x in a[:4])
                t = [a[:2], a[2:4]]
                ps = [chi2_contingency(t, correction=c)[1] for c in (True, False)] + [
                    fisher_exact(t)[1]
                ]
                if min(abs(x - a[-1]) for x in ps) > 0.005:
                    hit("P differs from three common tests", [i], list(map(float, ps)))
            else:
                raise ValueError("unknown type")
        except Exception as e:
            gaps.append([i, str(e)[:120]])
    for (k, g), items in groups.items():
        if not str(g).strip():
            continue
        for (i, x, u), (j, y, v) in itertools.combinations(items, 2):
            if u == v and any(
                not math.isclose(a, b, rel_tol=0.001, abs_tol=1e-10)
                for a, b in zip(x, y)
            ):
                hit("conflicting repeated quantity", [i, j], [x, y, u])
            elif u != v and x == y and u and v:
                hit("same number, different unit", [i, j], [u, v])
    for (i, x), (j, y) in itertools.combinations(columns, 2):
        if x == y:
            hit("identical measurement columns", [i, j], len(x))
    return hits, gaps
