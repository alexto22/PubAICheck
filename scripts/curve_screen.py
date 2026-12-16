"""Bounded curve discovery and workbook duplication context on declared numeric ranges."""

import hashlib
import math
import re
from collections import Counter, defaultdict
from itertools import combinations

import numpy as np
from linkage import coord, regular, spans

# A named axis may be irregular. Anonymous regularly stepped axes are
# compared only within their contiguous block, never across sheets.
AXIS = re.compile(
    r"^(?:x(?:[ _-]?\d+)?|time|day|hour|wavelength|wavenumber|frequency|energy|binding energy|position|distance|angle|voltage|potential|temperature|mass|m/z|raman shift|retention time|nm|seconds?|minutes?|cycles?|strain|displacement|2θ|ppm|dose|concentration)(?:$|[\s(/\[])",
    re.I,
)
IDENTIFIER = re.compile(
    r"(?:\b(?:id|row|index|subject|patient|replicate|sample|well|barcode|number|rank)\b|^#)",
    re.I,
)
GUIDE = "Confirm the physical axis, units, shared controls, peaks, smoothing, interpolation, calibration and background subtraction. Correlation cannot establish copying."


def uniform(x):
    steps = np.diff(x)
    return bool(steps[0] != 0 and np.allclose(steps, steps[0], atol=0, rtol=1e-7))


def unit(v, floor):
    centered = v - v.mean()
    scale = np.max(np.abs(centered))
    if scale <= floor:
        return None
    z = centered / scale
    return z / np.linalg.norm(z)


def correlation(u, v):
    return None if u is None or v is None else float(np.clip(u @ v, -1, 1))


def compare(a, b):
    """Same arithmetic for focused and automatic checks. Both arrays share a uniform grid."""
    limits = [64 * abs(np.spacing(np.max(np.abs(y)))) for y in (a, b)]
    result = {}
    for k, key in enumerate(("raw_r", "first_r", "second_r")):
        u, v = [
            unit(np.diff(y, n=k), limit)
            for y, limit in zip((a, b), limits, strict=True)
        ]
        result[key] = correlation(u, v)
    if result["raw_r"] is not None:
        x = a - a.mean()
        y = b - b.mean()
        # Fit in scaled coordinates to avoid underflow in the sum of squares.
        sx, sy = float(np.max(np.abs(x))), float(np.max(np.abs(y)))
        u, v = x / sx, y / sy
        coefficient = float((u @ v) / (u @ u))
        slope = coefficient * sy / sx
        intercept = float(b.mean()) - slope * float(a.mean())
        residual = v - coefficient * u
        result.update(
            level_model="B = slope × A + intercept. No axis term.",
            slope=slope if math.isfinite(slope) else None,
            intercept=intercept if math.isfinite(intercept) else None,
            max_error=float(np.abs(residual).max()) * sy,
            relative_rmse=float(np.sqrt(np.mean(residual**2)) / np.ptp(v)),
        )
    da, db = np.diff(a, n=2), np.diff(b, n=2)
    result["sign_changes"] = [
        int(np.count_nonzero((np.sign(z[:-1]) * np.sign(z[1:])) < 0)) for z in (da, db)
    ]
    result["shifted_second_r"] = [
        correlation(
            unit(da[i : len(da) - 1 + i], limits[0]),
            unit(db[1 - i : len(db) - i], limits[1]),
        )
        for i in (0, 1)
    ]
    return result


def trend_fit(x, a, b):
    """Fit changes and then reconstruct levels. Use the actual common axis."""
    da, db = np.diff(a), np.diff(b)
    u, v = da - da.mean(), db - db.mean()
    sx, sy = float(np.max(np.abs(u))), float(np.max(np.abs(v)))
    if min(sx, sy) <= 0:
        return None
    u, v = u / sx, v / sy
    with np.errstate(over="ignore", invalid="ignore", divide="ignore", under="ignore"):
        multiplier = float((u @ v) / (u @ u)) * (sy / sx)
        step = float(x[-1] - x[0]) / (len(x) - 1)
        if step <= 0 or not math.isfinite(multiplier):
            return None
        trend = float(np.mean(db - multiplier * da)) / step
        intercept = float(np.mean((b - multiplier * a) - trend * x))
        error = b - (multiplier * a + trend * x + intercept)
        worst = float(np.max(np.abs(error)))
    if not all(math.isfinite(v) for v in (trend, intercept, worst)):
        return None
    return dict(
        model="B = multiplier × A + trend × x + intercept",
        multiplier=multiplier,
        trend=trend,
        intercept=intercept,
        max_error=worst,
        worst_index=int(np.argmax(np.abs(error))) + 1,
        method="Fit on first differences with an intercept, then recover the mean level offset. Descriptive in-sample fit.",
    )


def align(ax, ay, bx, by, *, preview=False):
    """Use observations directly whenever possible. No extrapolation or repeated x."""
    descending = [bool(x[0] > x[-1]) if len(x) else False for x in (ax, bx)]
    values = []
    for x, y in ((ax, ay), (bx, by)):
        if (
            len(x) != len(y)
            or len(x) < 12
            or not all(np.isfinite(z).all() and np.abs(z).max() < 2**53 for z in (x, y))
        ):
            raise ValueError(
                "Need at least 12 finite, paired points per curve within numeric limits"
            )
        if np.all(np.diff(x) < 0):
            x, y = x[::-1], y[::-1]
        if not np.all(np.diff(x) > 0):
            raise ValueError("Axis must be strictly monotonic")
        values.append((x, y))
    (ax, ay), (bx, by) = values
    start, end = max(ax[0], bx[0]), min(ax[-1], bx[-1])
    xx = [x[(x >= start) & (x <= end)] for x in (ax, bx)]
    n = min(map(len, xx))
    if n < 12:
        raise ValueError("Fewer than 12 original points per curve in common support")
    out = dict(
        n=n,
        overlap=[float(start), float(end)],
        original_points=list(map(len, xx)),
        reversed_axes=descending,
    )
    if np.array_equal(xx[0], xx[1]) and uniform(xx[0]):
        a = ay[(ax >= start) & (ax <= end)]
        b = by[(bx >= start) & (bx <= end)]
        grid = xx[0]
        out["grid"] = "observed"
    else:
        dx = (end - start) / (n - 1)
        for x in (ax, bx):
            neighbours = x[
                max(np.searchsorted(x, start) - 1, 0) : np.searchsorted(x, end, "right")
                + 1
            ]
            gaps = np.diff(neighbours)
            if gaps.max() > 4 * np.median(gaps):
                raise ValueError(
                    "Axis gap over four median steps. Inspect the raw traces."
                )
        grid = np.linspace(start, end, n)
        if dx <= 0 or not np.all(np.diff(grid) > 0):
            raise ValueError("Insufficient axis precision")
        a, b = np.interp(grid, ax, ay), np.interp(grid, bx, by)
        out.update(grid="linear interpolation", step=float(dx))
    out.update(compare(a, b))
    if out["first_r"] is not None:
        out["with_axis"] = trend_fit(grid, a, b)
    if preview and n <= 500:
        out["aligned_levels"] = [a.tolist(), b.tolist()]
        out["second_differences"] = [np.diff(v, 2).tolist() for v in (a, b)]
    return out


def sibling_summary(pairs):
    """Leave the candidate out. All siblings share the same axis family."""
    r = sorted(abs(p["second_r"]) for p in pairs if p.get("second_r") is not None)
    if not r:
        return
    from bisect import bisect_left

    for pair in pairs:
        if pair.get("second_r") is None:
            continue
        n = len(r) - 1
        value = abs(pair["second_r"])
        j = bisect_left(r, value)

        def mid(k, removed=j):
            return r[k + (k >= removed)]

        pair.update(
            other_pairs=n,
            sibling_median_abs_second_r=(mid((n - 1) // 2) + mid(n // 2)) / 2
            if n
            else None,
            siblings_at_least_as_high=n - j,
        )


def distinct_summary(pairs, series, base):
    """Give each distinct x,y profile one vote in a secondary descriptive comparison."""
    representative = {}
    mapping = {}
    for i, curve in enumerate(series, base):
        x, y = curve["x"], curve["y"]
        if x[0] > x[-1]:
            x, y = x[::-1], y[::-1]
        digest = hashlib.sha256()
        for vector in (x, y):
            digest.update((vector + 0.0).astype("<f8").tobytes())
        mapping[i] = representative.setdefault((len(x), digest.digest()), i)
    if len(representative) == len(series):
        return

    def key(p):
        return tuple(sorted((mapping[p["a"]], mapping[p["b"]])))

    unique = {}
    for pair in pairs:
        k = key(pair)
        if k[0] != k[1] and pair.get("second_r") is not None:
            unique.setdefault(k, dict(second_r=pair["second_r"]))
    sibling_summary(list(unique.values()))
    for pair in pairs:
        k = key(pair)
        if k in unique and pair.get("second_r") is not None:
            item = unique[k]
            pair["distinct_profiles"] = dict(
                profile_count=len(representative),
                other_pairs=item["other_pairs"],
                sibling_median_abs_second_r=item["sibling_median_abs_second_r"],
            )


def candidate(p):
    """Triage settings, not significance cutoffs. Keep every pair for manual review."""
    if p.get("second_r") is None or p["n"] < 20:
        return False
    r = abs(p["second_r"])
    shifted = max(abs(v or 0.0) for v in p["shifted_second_r"])
    moves = min(p["sign_changes"]) >= max(4, math.ceil((p["n"] - 2) * 0.15))
    return bool(
        moves
        and r >= 0.90
        and r >= shifted + 0.08
        and (p["other_pairs"] < 2 or r >= p["sibling_median_abs_second_r"] + 0.08)
    )


def rate(index):
    lengths = Counter()
    matches = []
    for (n, _key), items in index.items():
        lengths[n] += len(items)
        if len(items) > 1:
            matches.append(items)
    pairs = sum(math.comb(k, 2) for k in lengths.values())
    equal = sum(math.comb(len(items), 2) for items in matches)
    return dict(
        eligible_runs=sum(lengths.values()),
        same_length_pairs=pairs,
        equal_pairs=equal,
        fraction=equal / pairs if pairs else None,
        duplicate_clusters=len(matches),
        clusters=matches,
    )


class CurveScreen:
    def __init__(self, a):
        self.a = a
        self.buckets = defaultdict(list)
        self.fragments = defaultdict(list)
        self.inventory = defaultdict(lambda: defaultdict(list))
        self.counts = Counter()
        self.limits = set()

    def table(self, source, rows, words):
        visible, hidden_r, hidden_c = self.a.formulas.visibility.get(
            source, (True, set(), set())
        )
        if not visible:
            self.counts["hidden_sheets"] += 1
            return
        if hidden_r or hidden_c:
            # Discard the whole affected run below rather than bridge any gap.
            self.counts["sheets_with_hidden_cells"] += 1
        file = source.rsplit("::", 1)[0]
        if not rows:
            return
        if max(map(len, rows)) * len(rows) > 2500000:
            self.limits.add("Ragged table exceeds 2.5 million rectangular cells")
            return
        groups = defaultdict(list)
        from bisect import bisect_left

        sorted_r, sorted_c = sorted(hidden_r), sorted(hidden_c)
        for axis, idx, start, x in spans(rows):
            if self.counts["runs"] >= 42000 or self.counts["values"] + len(x) > 1600000:
                self.limits.add("42,000 numeric runs or 1.6 million values")
                break
            self.counts.update(runs=1, values=len(x))
            row = axis == "row"
            end = start + len(x)
            mask = sorted_c if row else sorted_r
            if idx in (hidden_r if row else hidden_c) or bisect_left(
                mask, start
            ) < bisect_left(mask, end):
                self.counts["runs_intersecting_hidden_cells"] += 1
                continue
            if np.abs(x).max() >= 2**53:
                self.counts["numeric_range_exclusions"] += 1
                continue
            self.fragments[source, axis].append((idx, start, x))
            if len(x) < 6:
                continue
            where = source + "!" + coord(axis, idx, start, len(x))
            header = (idx, start - 1) if row else (start - 1, idx)
            title = (
                words.get(header, "")
                if header[0] not in hidden_r and header[1] not in hidden_c
                else ""
            )
            sample = x[:60]
            if len(set(sample)) >= 4 and not regular(sample):
                key = hashlib.sha256((x + 0.0).astype("<f8").tobytes()).hexdigest()
                self.inventory[file, axis][len(x), key].append(where)
            if len(x) >= 12:
                groups[axis, start, len(x)].append((idx, x, where, title))
        for (axis, _start, n), lines in groups.items():
            previous = -1
            grid = None
            for idx, x, loc, title in lines:
                if idx != previous + 1:
                    grid = None
                previous = idx
                step = np.diff(x)
                monotone = bool(np.all(step > 0) or np.all(step < 0))
                explicit = AXIS.match(title)
                if IDENTIFIER.search(title) and (
                    grid is None
                    or monotone
                    or re.search(r"\b(?:id|index|barcode)\b", title, re.I)
                ):
                    self.counts["identifier_columns_or_rows"] += 1
                    continue
                if explicit or (grid is None and not title and monotone and uniform(x)):
                    grid = None
                    if not monotone:
                        self.counts["nonmonotone_axes"] += 1
                        continue
                    family = (
                        (file, axis, re.sub(r"^x[ _-]?\d+$", "x", title.lower()))
                        if explicit
                        else (file, axis, loc)
                    )
                    grid = (x, loc, title, family)
                    continue
                if grid is None or len(np.unique(x)) < 6:
                    continue
                if self.counts["curves"] >= 1200 or self.counts["points"] + n > 600000:
                    self.limits.add("1,200 curves or 600,000 points")
                    continue
                self.buckets[grid[3]].append(
                    dict(
                        x=grid[0],
                        axis=grid[1],
                        axis_title=grid[2],
                        y=x,
                        range=loc,
                        title=title,
                    )
                )
                self.counts.update(curves=1, points=n)

    def block_context(self):
        """Describe same-start windows without claiming a probability after searching."""
        from openpyxl.utils import range_boundaries

        data = []
        cache = {}
        work = 0
        for h in self.a.hits:
            if h["test"] != "ordered block repeated":
                continue
            details = h["details"]
            width = details["n"]
            ids = []
            for location in h["locations"]:
                root, label = location.rsplit("!", 1)
                x1, y1, x2, y2 = range_boundaries(label)
                axis = "column" if x1 == x2 else "row"
                start = y1 if axis == "column" else x1
                key = (root, axis, start, width)
                if key not in cache:
                    index = defaultdict(list)
                    runs = self.fragments[root, axis]
                    work += len(runs)
                    if work > 2500000:
                        self.limits.add("2.5 million aligned-window checks")
                        return data
                    for line, origin, values in runs:
                        if not origin <= start or start + width > origin + len(values):
                            continue
                        work += width
                        if work > 2500000:
                            self.limits.add("2.5 million aligned-window checks")
                            return data
                        v = values[start - origin : start - origin + width]
                        if len(set(v[:60])) < 4 or regular(v[:60]):
                            continue
                        digest = hashlib.sha256(
                            (v + 0.0).astype("<f8").tobytes()
                        ).hexdigest()
                        index[width, digest].append(coord(axis, line, start, width))
                    cache[key] = len(data)
                    data.append(
                        dict(
                            source=root,
                            orientation=axis,
                            first=start,
                            length=width,
                            eligible=[loc for locs in index.values() for loc in locs],
                            **rate(index),
                        )
                    )
                ids.append(cache[key])
            details["aligned_windows"] = [
                dict(
                    index=i,
                    **{
                        k: v
                        for k, v in data[i].items()
                        if k not in ("eligible", "clusters")
                    },
                )
                for i in sorted(set(ids))[:8]
            ]
        return data

    def finish(self):
        windows = self.block_context()
        inventories = []
        from priorities import range_pair

        existing = defaultdict(set)
        table_links = defaultdict(list)
        for i, h in enumerate(self.a.hits):
            if h["test"] in {
                "table / identical_column",
                "table / identical_row",
                "table / constant_offset",
                "table / exact_linear",
                "table / constant_ratio",
                "table / constant_ratio_row",
                "table / sum_constant",
            }:
                key = range_pair(h)
                if key:
                    table_links[key].append(i)
            if h["test"] in (
                "ordered series repeated",
                "paired series rule",
                "ordered block repeated",
            ):
                for loc in h["locations"]:
                    existing[loc].add(i)
        for (file, axis), index in self.inventory.items():
            rates = rate(index)
            inventories.append(
                dict(
                    source=file,
                    orientation=axis,
                    **rates,
                    runs=[
                        dict(length=n, cells=items) for (n, _), items in index.items()
                    ],
                )
            )
            compact = {k: v for k, v in rates.items() if k != "clusters"}
            for group in rates["clusters"]:
                for loc in group:
                    for i in existing[loc]:
                        h = self.a.hits[i]
                        h["details"].setdefault("duplication_context", {}).setdefault(
                            file, {}
                        )[axis] = compact
        curves = []
        pairs = []
        compared = 0
        work = 0
        stopped = False
        for series in self.buckets.values():
            first = len(curves)
            for item in series:
                curves.append({k: v for k, v in item.items() if k not in ("x", "y")})
            local = []
            self.counts["possible_pairs"] += math.comb(len(series), 2)
            if stopped:
                continue
            for (i, a), (j, b) in combinations(enumerate(series, first), 2):
                if (
                    len(pairs) + len(local) >= 5000
                    or work + max(len(a["x"]), len(b["x"])) > 2500000
                ):
                    self.limits.add("5,000 pairs or 2.5 million curve points")
                    stopped = True
                    break
                work += max(len(a["x"]), len(b["x"]))
                p = dict(a=i, b=j)
                try:
                    p.update(align(a["x"], a["y"], b["x"], b["y"]))
                    compared += 1
                except ValueError as exc:
                    p["skipped"] = str(exc)
                local.append(p)
            sibling_summary(local)
            distinct_summary(local, series, first)
            for pair_index, p in enumerate(local, len(pairs)):
                if "skipped" in p:
                    continue
                a, b = curves[p["a"]], curves[p["b"]]
                loc = [a["range"], b["range"]]
                ids = sorted(existing[loc[0]] & existing[loc[1]])
                # A table comparison may be the sole exact match after the
                # ordered-series engine consolidates duplicate columns.
                if not ids:
                    ids = table_links.get(tuple(sorted(loc)), [])
                p["candidate"] = candidate(p)
                if ids:
                    p["linked_to"] = [self.a.hits[i]["id"] for i in ids]
                    for i in ids:
                        self.a.hits[i]["details"].setdefault(
                            "curve_pair_indices", []
                        ).append(pair_index)
                    self.counts["linked_pairs"] += 1
                elif p["candidate"]:
                    self.counts["candidates"] += 1
                    if self.counts["candidates"] > 100:
                        self.limits.add(
                            "100 curve leads. Remaining pairs are in screening.json"
                        )
                        continue
                    self.a.hit(
                        "curve / shared fluctuations",
                        loc,
                        dict(
                            p,
                            pair_index=pair_index,
                            label=f"{p['n'] - 2} second differences correlate at {p['second_r']:.3f}",
                            axes=[a["axis"], b["axis"]],
                            headers=[a["title"], b["title"]],
                            condition=GUIDE,
                        ),
                    )
                    p["signal"] = self.a.hits[-1]["id"]
                    if p["n"] <= 500:
                        left, right = (series[p[k] - first] for k in ("a", "b"))
                        preview = align(
                            left["x"], left["y"], right["x"], right["y"], preview=True
                        )
                        for field in ("aligned_levels", "second_differences"):
                            p[field] = preview[field]
            pairs.extend(local)
        for note in sorted(self.limits):
            self.a.skip("curves and background rates", "scan", note)
        self.a.cover["curves"] = dict(
            self.counts,
            compared=compared,
            not_aligned=len(pairs) - compared,
            interpolated=sum(p.get("grid") == "linear interpolation" for p in pairs),
            scope=GUIDE,
        )
        self.a.cover["duplication context"] = [
            {k: v for k, v in x.items() if k not in ("runs", "clusters")}
            for x in inventories
        ]
        return dict(
            curves=curves, pairs=pairs, duplication=inventories, aligned_windows=windows
        )
