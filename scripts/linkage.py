"""Find repeated short series and affine prefixes without declaring sample identity."""

from collections import defaultdict
from hashlib import blake2b
from itertools import groupby, zip_longest

import numpy as np
from openpyxl.utils import get_column_letter


def spans(clean):
    for axis, lines in (("column", zip_longest(*clean)), ("row", clean)):
        for idx, row in enumerate(lines, 1):
            for ok, group in groupby(enumerate(row, 1), lambda it: it[1] is not None):
                if not ok:
                    continue
                items = list(group)
                if len(items) >= 5:
                    yield (
                        axis,
                        idx,
                        items[0][0],
                        np.asarray([x for _, x in items], dtype=float),
                    )


def coord(axis, line, first, n):
    col = get_column_letter
    if axis == "row":
        return f"{col(first)}{line}:{col(first + n - 1)}{line}"
    return f"{col(line)}{first}:{col(line)}{first + n - 1}"


def location(d, n=None, offset=0):
    file, axis, idx, start, x = d
    return file + "!" + coord(axis, idx, start + offset, n or len(x))


def regular(x):
    # Avoid integer time, dilution and coordinate series in this supplemental pass.
    d = np.diff(x)
    return np.allclose(d, d[0], rtol=1e-10, atol=0) or (
        np.all(x != 0) and np.allclose(x[1:] / x[:-1], x[1] / x[0], rtol=1e-10, atol=0)
    )


def model(x, y):
    """Fit on the prefix only, then test without adjusting any coefficient."""
    n = min(len(x), len(y))
    if n < 8 or len(set(x[:5])) < 4:
        return
    scale = max(abs(y[:5]))
    if np.ptp(y[:5]) <= 1e-10 * scale:
        return
    pivot = np.argmax(abs(x[:5]))
    b = y[pivot] / x[pivot]
    a = 0.0
    tol = max(1e-11 * np.ptp(y[:5]), 16 * abs(np.spacing(scale)))
    if np.max(abs(x[:5] * b - y[:5])) > tol:
        i, j = np.argmin(x[:5]), np.argmax(x[:5])
        b = (y[j] - y[i]) / (x[j] - x[i])
        a = y[i] - x[i] * b
    if not np.isfinite(a + b) or not b:
        return
    err = abs(x[:n] * b + a - y[:n])
    match = (err <= tol) & np.isfinite(err)
    if not np.all(match[:5]) or sum(match) < max(8, np.ceil(0.9 * n)):
        return
    return dict(
        n=n,
        matched=int(match.sum()),
        fit_n=5,
        after_fit=int(match[5:].sum()),
        after_fit_n=n - 5,
        scale=float(b),
        intercept=float(a),
        max_abs_error=float(err.max()),
        tolerance=float(tol),
        mismatch_positions_1_based=(np.flatnonzero(~match) + 1).tolist(),
    )


class Linkage:
    def __init__(self, a):
        from order_check import OrderCheck
        self.order_check = OrderCheck(a)
        self.a = a
        self.short = {}
        self.affine = defaultdict(list)
        self.buckets = {}
        self.windows = {}
        self.text = {}
        self.numbering = defaultdict(list)
        self.text_count = 0
        self.work = 0
        self.counts = a.cover["series comparison"] = dict(
            eligible=0,
            short_keys=0,
            affine_candidates=0,
            evaluated_pairs=0,
            emitted=0,
            skipped_regular=0,
            omitted=0,
            numeric_values_indexed=0,
            internal_windows=0,
            block_windows=0,
            extensions=0,
            design="Complete contiguous vectors, internal blocks and aligned prefixes, both axes. Screen only.",
        )

    def table(self, name, rows):
        c = self.counts
        columns = []
        for axis, idx, start, x in spans(rows):
            if axis == "column":
                columns.append((idx, start, x))
            if c["numeric_values_indexed"] + len(x) > 1600000 or c["eligible"] >= 42000:
                c["omitted"] += 1
                continue
            if len(set(x[: min(60, len(x))])) < 4 or regular(x[: min(60, len(x))]):
                c["skipped_regular"] += 1
                continue
            c["eligible"] += 1
            c["numeric_values_indexed"] += len(x)
            d = (name, axis, idx, start, x)
            # Use the cell immediately above the entire numeric run. A nearby
            # word beside one match could belong to another measurement.
            if axis == "column":
                header = self.text.get(name, {}).get((start - 1, idx), "")
                if header.casefold() in {
                    "rank", "sub-rank", "subrank", "sub rank", "index",
                    "row number", "serial number", "row id", "no.", "s/n",
                } and x[0] in (0, 1) and np.all(
                    (x[1:] == x[0]) | (x[1:] == x[:-1] + 1) | (x[1:] == x[:-1])
                ):
                    self.numbering[name, idx].append((start, start + len(x), header))
            self.internal(d)
            normalized = x + 0.0
            key = blake2b(normalized.astype("<f8").tobytes(), digest_size=16).digest()
            reverse = blake2b(
                normalized[::-1].astype("<f8").tobytes(), digest_size=16
            ).digest()
            first = self.short.get(key)
            if first is not None and np.array_equal(first[-1], x):
                self.collect("ordered series repeated", key, first, d)
                continue
            if reverse in self.short and np.array_equal(
                self.short[reverse][-1], x[::-1]
            ):
                self.collect("series in reverse order", reverse, self.short[reverse], d)
            self.partial(d)
            self.short[key] = d
            c["short_keys"] += 1
            if len(x) < 8 or len(set(x[:5])) < 4 or regular(x[:5]):
                continue
            v = x[:5] - x[0]
            sig = tuple(np.rint(v / v[np.argmax(abs(v))] * 1e7))
            prev = self.affine[sig]
            c["affine_candidates"] += len(prev)
            for old in prev[:12]:
                n = min(len(x), len(old[-1]))
                if self.work + n > 2500000 or c["emitted"] >= 500:
                    c["omitted"] += 1
                    continue
                self.work += n
                c["evaluated_pairs"] += 1
                info = model(old[-1], x)
                if not info:
                    continue
                info.update(
                    full_lengths=[len(old[-1]), len(x)],
                    alignment="prefix only",
                    first_a=old[-1][:5].tolist(),
                    first_b=x[:5].tolist(),
                )
                self.a.hit(
                    "paired series rule", [location(old, n), location(d, n)], info
                )
                c["emitted"] += 1
            c["omitted"] += max(0, len(prev) - 12)
            prev.append(d)
        self.order_check.table(name, columns)
        from compact_reuse import search
        scope=self.a.cover.setdefault('compact patches',dict(tested=0,large_sheets=0,truncated=False))
        for ranges,values,shape in search(rows,scope):
            self.a.hit("ordered block repeated",[name+"!"+r for r in ranges],
                dict(n=len(values),occurrences=2,distinct=len(set(values)),shape=shape,
                     first_values=values[:8],axes=['rectangle']*2,
                     check="Exact compact match. Check shared controls and source formulas."))

        import fragment_copy
        partial_scope=self.a.cover.setdefault('near copies',dict(tested=0,emitted=0,skipped=0,limited=False))
        for ranges,info in fragment_copy.search(rows,partial_scope):
            self.a.hit("ordered block repeated",[name+"!"+r for r in ranges],info)

    def collect(self, test, key, orig, d):
        c = self.counts
        if (test, key) not in self.buckets:
            if c["emitted"] >= 500:
                c["omitted"] += 1
                return
            self.buckets[test, key] = [orig]
            c["emitted"] += 1
        self.buckets[test, key].append(d)

    def finish(self):
        for (test, _), group in self.buckets.items():
            x = group[0][-1]
            self.a.hit(
                test,
                [location(d) for d in group],
                dict(
                    n=len(x),
                    distinct=len(set(x)),
                    occurrences=len(group),
                    first_values=x[:8].tolist(),
                    axes=[g[1] for g in group],
                    check="Confirm headers, denominators, shared controls and formula provenance.",
                ),
            )
        if self.counts["omitted"]:
            self.a.skip(
                "series comparison",
                "all",
                "Bounded prefix or group budget reached. Split by study or target named ranges.",
            )

    def internal(self, d):
        """Separated matching spans in one run, including adjacent group blocks."""
        x = d[-1]
        c = self.counts
        if len(x) < 10:
            return
        # Keep one earliest independent anchor per five-cell word. A seed is
        # extended only once for a given target position and lag.
        at = {}
        reached = {}
        y = x.tolist()
        for j in range(len(y) - 4):
            key = tuple(y[j : j + 5])
            c["internal_windows"] += 1
            if len(set(key)) < 4:
                continue
            i = at.setdefault(key, j)
            lag = j - i
            if lag < 5 or j + 5 <= reached.get(lag, 0):
                continue
            if c["emitted"] >= 500 or c["extensions"] >= 2000000:
                c["omitted"] += 1
                return
            if regular(np.asarray(key)):
                continue
            # Extend without reusing the same cell in a comparison.
            start = i
            end = j + 5
            while (
                start > 0
                and end - (start + lag) < lag
                and y[start - 1] == y[start + lag - 1]
            ):
                start -= 1
                c["extensions"] += 1
            while end < len(y) and end - (start + lag) < lag and y[end] == y[end - lag]:
                end += 1
                c["extensions"] += 1
            reached[lag] = end
            n = end - start - lag
            if j < reached.get("target", 0):
                continue
            reached["target"] = end
            self.a.hit(
                "repeated block in a series",
                [location(d, n, start), location(d, n, start + lag)],
                dict(
                    n=n,
                    axis=d[1],
                    lag=lag,
                    distinct=len(set(y[start:start+n])),
                    first_values=y[start : start + min(8, n)],
                    context=location(d),
                    check="Check group headers and whether these are distinct measurements.",
                ),
            )
            c["emitted"] += 1

    def partial(self, d):
        """Find exact short subseries in distinct vectors, including multigroup tables."""
        x = d[-1]
        c = self.counts
        # Store the first eligible five-number anchor only. Extend matches in
        # both directions. Skip redundant internal anchors in a matched span.
        values = x.tolist()
        upto = -1
        n = len(x)
        if n < 5:
            return
        for j in range(n - 4):
            if (
                c["block_windows"] >= 400000
                or c["extensions"] >= 2000000
                or c["emitted"] >= 500
            ):
                c["omitted"] += 1
                return
            c["block_windows"] += 1
            k = tuple(values[j : j + 5])
            if len(set(k)) < 4:
                continue
            if k not in self.windows:
                self.windows[k] = (d, j)
                continue
            prev, i = self.windows[k]
            if prev is d or j + 5 <= upto or regular(np.asarray(k)):
                continue
            old = prev[-1]
            left = 0
            while left < min(i, j) and x[j - left - 1] == old[i - left - 1]:
                left += 1
                c["extensions"] += 1
            right = 5
            while right < min(len(old) - i, n - j) and x[j + right] == old[i + right]:
                right += 1
                c["extensions"] += 1
            upto = j + right
            m = left + right
            if m == n == len(old):
                continue
            a = (*prev[:3], prev[3] + i - left, old[i - left : i + right])
            b = (*d[:3], d[3] + j - left, x[j - left : j + right])
            key = (location(a), m)
            self.collect("ordered block repeated", key, a, b)

    def annotate(self):
        # Preserve nearby literal cells. Their role needs human verification.
        from openpyxl.utils import coordinate_to_tuple

        for h in self.a.hits:
            if h["test"] not in (
                "ordered series repeated",
                "short ordered column match",
                "series in reverse order",
                "ordered block repeated",
                "repeated block in a series",
                "paired series rule",
                "permuted measurements",
                "ordered RNG match",
                "RNG sequence candidate",
                "rounded stream lead",
                "RNG replay candidate",
            ):
                continue
            hints = []
            numbering = []
            for loc in h["locations"][:16]:
                if not isinstance(loc, str) or "!" not in loc:
                    continue
                name, span = loc.rsplit("!", 1)
                if name not in self.text:
                    continue
                try:
                    r, c = coordinate_to_tuple(span.split(":", 1)[0])
                except (KeyError, ValueError, TypeError, IndexError):
                    continue
                cells = self.text[name]
                if self.numbering.get((name, c)) and ":" in span:
                    end, last_col = coordinate_to_tuple(span.split(":")[-1])
                    for first, stop, header in self.numbering[name, c]:
                        if c == last_col and first <= r <= end < stop:
                            numbering.append(dict(
                                header=header, cell=get_column_letter(c) + str(first - 1),
                                location=loc,
                            ))
                            break
                near = {}
                for dr, dc in [(0, -k) for k in range(1, 21)] + [
                    (-k, 0) for k in range(1, 11)
                ]:
                    rr, cc = r + dr, c + dc
                    if (rr, cc) in cells:
                        near[get_column_letter(cc) + str(rr)] = cells[rr, cc]
                if near:
                    hints.append(dict(range=span, nearby=near))
            if hints:
                h["details"]["nearby_text_unverified"] = hints
            if numbering and len(numbering) == len(h["locations"]) and h["test"] in (
                "ordered series repeated", "ordered block repeated", "repeated block in a series",
                "short ordered column match",
            ):
                h["details"]["numbering_context"] = numbering
