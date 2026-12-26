"""Link a stack of exact row or column matches into a reviewable rectangle.

The original evidence IDs remain available. Never bridge a gap, substitute
rounded displays for source values or combine different sheet pairs.
"""
from collections import Counter, defaultdict
import math
import re
from hashlib import file_digest
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter, range_boundaries

ORDERED = {
    "ordered series repeated",
    "ordered block repeated",
    "repeated block in a series",
}


def _address(loc):
    path, item = loc.rsplit("::", 1)
    sheet, addr = item.rsplit("!", 1)
    if not re.fullmatch(r"[A-Z]{1,3}[1-9]\d{0,6}:[A-Z]{1,3}[1-9]\d{0,6}", addr):
        raise ValueError
    left, top, right, bot = range_boundaries(addr)
    if not (left <= right <= 16384 and top <= bot <= 100000):
        raise ValueError
    return path, sheet, left, top, right - left + 1, bot - top + 1


def _runs(hits, inputs, kinds=ORDERED):
    by = defaultdict(dict)
    for h in hits:
        if h.get("test") not in kinds or "context_unavailable" in h:
            continue
        d = h["details"]
        if (
            len(h["locations"]) != 2
            or d.get("occurrences", 2) != 2
            or d.get("replay_index") is not None
            or d.get("repeated_prefix")
        ):
            continue
        try:
            a, b = sorted(_address(p) for p in h["locations"])
        except (AttributeError, TypeError, ValueError):
            continue
        path, s, x, y, w, height = a
        if (
            path not in inputs
            or path != b[0]
            or a[4:] != b[4:]
            or min(w, height) != 1
            or max(w, height) != d.get("n")
            or d["n"] < 2
        ):
            continue
        _, t, u, v, _, _ = b
        if s == t and x == u and y == v:
            continue
        # Require one adjacency direction, the same detector and offset.
        if w == 1:
            start = y
            line = x
        else:
            start = x
            line = y
        by[path, s, t, u - x, v - y, w, height, start, h["test"]][line] = h["id"]
    out = defaultdict(list)
    for (path, s, t, dx, dy, w, height, start, test), series in by.items():
        ordered = sorted(series)
        i = 0
        while i < len(ordered):
            j = i + 1
            while j < len(ordered) and ordered[j] == ordered[j - 1] + 1:
                j += 1
            if j - i > 1:
                x, y, width, nrows = (
                    (ordered[i], start, j - i, height)
                    if w == 1
                    else (start, ordered[i], w, j - i)
                )
                if s != t or abs(dx) >= width or abs(dy) >= nrows:
                    out[path].append(
                        (
                            (s, x, y),
                            (t, x + dx, y + dy),
                            width,
                            nrows,
                            [series[k] for k in ordered[i:j]],
                        )
                    )
            i = j
    return out


def _load(path, meta, boxes, limit):
    """Stream only the relevant ranges. Exceeding bounds leaves all IDs live."""
    needed = defaultdict(lambda: defaultdict(set))
    cells = 0
    for a, b, width, height, _ in boxes:
        cells += 2 * width * height
        if cells > limit:
            raise ValueError("review limit")
        for sheet, x, y in (a, b):
            for row in range(y, y + height):
                needed[sheet][row].update(range(x, x + width))
    source = Path(path)
    if source.stat().st_size > 32 * 1024 ** 2:
        raise ValueError("review limit")
    with source.open("rb") as f:
        if file_digest(f, "sha256").hexdigest() != meta.get("sha256"):
            raise ValueError("changed source")
    wb = load_workbook(source, read_only=True, data_only=False, keep_links=False)
    try:
        values = {}
        for title, rows in needed.items():
            ws = wb[title]
            info = next(m for m in meta["sheets"] if m["sheet"] == title)
            counts = meta[info["member"]]["counts"]
            if (
                ws.sheet_state != "visible"
                or counts.get("hidden_row")
                or counts.get("hidden_col")
            ):
                continue
            right = max(max(cols) for cols in rows.values())
            if max(rows) * right > 2_000_000:
                continue
            for i, line in enumerate(
                ws.iter_rows(
                    min_row=min(rows),
                    max_row=max(rows),
                    max_col=right,
                    values_only=True,
                ),
                min(rows),
            ):
                for k in rows.get(i, ()):
                    val = line[k - 1]
                    if type(val) in (int, float) and math.isfinite(val):
                        values[title, k, i] = val
        return values
    finally:
        wb.close()


def _range(box, w, n):
    s, x, y = box
    return f"{s}!{get_column_letter(x)}{y}:{get_column_letter(x+w-1)}{y+n-1}"


def blocks(hits, inputs, decisions, skipped):
    result = {}
    budget = 100000
    for path, boxes in _runs(hits, inputs).items():
        if Path(path).suffix.lower() not in {".xlsx", ".xlsm"}:
            continue
        try:
            vals = _load(path, inputs[path], boxes, budget)
            budget -= sum(2 * w * h for _, _, w, h, _ in boxes)
        except Exception as exc:
            skipped["block verification " + type(exc).__name__] += 1
            continue
        seen = {}
        for a, b, w, n, ids in boxes:

            def matches(i, j):
                left = vals.get((a[0], a[1] + i, a[2] + j))
                return left is not None and left == vals.get((b[0], b[1] + i, b[2] + j))

            if any(k in decisions for k in ids) or not all(
                matches(i, j) for j in range(n) for i in range(w)
            ):
                continue
            ranges = [_range(x, w, n) for x in (a, b)]
            address = (tuple(ranges), w, n)
            if address in seen:
                leader = seen[address]
                result[leader]["members"].extend(ids)
                joined = ids
            else:
                leader = ids[0]
                seen[address] = leader
                result[leader] = dict(members=ids, ranges=ranges, rows=n, columns=w)
                joined = ids[1:]
            for k in joined:
                decisions[k] = (
                    "block",
                    f"Included in the comparison of {ranges[0]} and {ranges[1]}.",
                    leader,
                )
    _permutations(hits, inputs, decisions, result, skipped)
    _segments(hits, inputs, decisions, result, skipped)
    return result


def _permutations(hits, inputs, decisions, result, skipped):
    """Only collapse when a single permutation explains every column together."""
    budget = 2_000_000
    for path, boxes in _runs(hits, inputs, {"permuted measurements"}).items():
        source = Path(path)
        if source.suffix.lower() not in {".xlsx", ".xlsm"}:
            continue
        try:
            if source.stat().st_size > 32 * 1024 ** 2:
                raise ValueError
            meta = inputs[path]
            with source.open("rb") as stream:
                if file_digest(stream, "sha256").hexdigest() != meta["sha256"]:
                    raise ValueError
            wb = load_workbook(
                source, read_only=True, data_only=False, keep_links=False
            )
            try:
                for a, b, w, n, ids in boxes:
                    if (
                        len(ids) != w
                        or w * n > 100000
                        or any(k in decisions for k in ids)
                    ):
                        continue
                    # Cost includes the prefix rows streamed by the worksheet reader.
                    cost = sum((y + n - 1) * (x + w - 1) for _, x, y in (a, b))
                    if cost > budget:
                        skipped["permutation limit"] += 1
                        continue
                    budget -= cost
                    arrays = []
                    for title, x, y in (a, b):
                        ws = wb[title]
                        info = next(m for m in meta["sheets"] if m["sheet"] == title)
                        counts = meta[info["member"]]["counts"]
                        if (
                            ws.sheet_state != "visible"
                            or counts.get("hidden_row")
                            or counts.get("hidden_col")
                        ):
                            break
                        arrays.append(
                            list(
                                ws.iter_rows(
                                    min_row=y,
                                    max_row=y + n - 1,
                                    min_col=x,
                                    max_col=x + w - 1,
                                    values_only=True,
                                )
                            )
                        )
                    if len(arrays) != 2 or any(len(rows) != n for rows in arrays):
                        continue
                    left, right = arrays
                    # Exclude a shared formula-based axis on the very first row.
                    # Never interpret or evaluate the expressions as data.
                    if (
                        a[2] == b[2] == 1
                        and left[0] == right[0]
                        and any(
                            isinstance(v, str) and v.startswith("=") for v in left[0]
                        )
                    ):
                        left, right = left[1:], right[1:]
                        a, b = (a[0], a[1], 2), (b[0], b[1], 2)
                        n -= 1
                    if n < 2 or any(
                        type(v) not in (int, float) or not math.isfinite(v)
                        for rows in (left, right)
                        for row in rows
                        for v in row
                    ):
                        continue
                    if left == right or Counter(left) != Counter(right):
                        continue
                    ranges = [_range(x, w, n) for x in (a, b)]
                    result[ids[0]] = dict(
                        members=ids, rows=n, columns=w, ranges=ranges, permuted=True
                    )
                    for k in ids[1:]:
                        decisions[k] = (
                            "block",
                            f"Same set of full rows in a different order in {ranges[0]} and {ranges[1]}.",
                            ids[0],
                        )
            finally:
                wb.close()
        except Exception as exc:
            skipped["permutation verification " + type(exc).__name__] += 1


def _segments(hits, inputs, decisions, result, skipped):
    """Multiple exact intervals on two aligned traces. Gaps are *not* matches."""
    runs = defaultdict(list)
    for h in hits:
        d = h["details"]
        if (
            h["test"] != "ordered block repeated"
            or "context_unavailable" in h
            or h["id"] in decisions
            or h["id"] in result
            or len(h["locations"]) != 2
            or d.get("occurrences") != 2
            or d.get("repeated_prefix")
            or d.get("replay_index") is not None
        ):
            continue
        try:
            a, b = sorted(_address(loc) for loc in h["locations"])
        except (AttributeError, ValueError, TypeError):
            continue
        path, title, x, y, w, n = a
        if (
            path not in inputs
            or a[:2] != b[:2]
            or x < 2
            or b[2] - x < 2
            or w != 1
            or b[4:] != (1, n)
            or n != d.get("n")
            or n < 2
        ):
            continue
        runs[path, title, x, b[2], b[3] - y].append((y, y + n - 1, h["id"]))
    by_file = defaultdict(list)
    for (path, title, x, z, delta), intervals in runs.items():
        if len(intervals) < 2 or Path(path).suffix.lower() not in (".xlsx", ".xlsm"):
            continue
        intervals.sort()
        if any(j >= k for (_, j, _), (k, _, _) in zip(intervals, intervals[1:])):
            continue
        start = intervals[0][0]
        end = intervals[-1][1]
        by_file[path].append(
            (
                (title, x - 1, start),
                (title, z - 1, start + delta),
                2,
                end - start + 1,
                intervals,
            )
        )
    budget = 100000
    for path, boxes in by_file.items():
        try:
            cells = _load(path, inputs[path], boxes, budget)
            budget -= sum(4 * n for _, _, _, n, _ in boxes)
        except Exception as exc:
            skipped["trace verification " + type(exc).__name__] += 1
            continue
        for a, b, _, n, intervals in boxes:

            def series(loc, offset):
                sheet, c, r = loc
                return [cells.get((sheet, c + offset, i)) for i in range(r, r + n)]

            axis = series(a, 0)
            if (
                None in axis
                or axis != series(b, 0)
                or not (
                    all(u < v for u, v in zip(axis, axis[1:]))
                    or all(u > v for u, v in zip(axis, axis[1:]))
                )
            ):
                continue
            u, v = series(a, 1), series(b, 1)
            if None in u or None in v or min(len(set(u)), len(set(v))) < 2:
                continue
            match = [x == y for x, y in zip(u, v)]
            if not all(all(match[i - a[2] : j - a[2] + 1]) for i, j, _ in intervals):
                continue
            ids = [key for _, _, key in intervals]
            spans = [_range((s, x + 1, y), 1, n) for s, x, y in (a, b)]
            result[ids[0]] = dict(
                kind="segments",
                members=ids,
                ranges=spans,
                coordinates=[_range(loc, 1, n) for loc in (a, b)],
                rows=n,
                columns=2,
                exact=sum(match),
                marked=sum(j - i + 1 for i, j, _ in intervals),
            )
            for key in ids[1:]:
                decisions[key] = (
                    "block",
                    "This interval is one of several matches between the same two series. Check the individual ranges and the positions that differ.",
                    ids[0],
                )
