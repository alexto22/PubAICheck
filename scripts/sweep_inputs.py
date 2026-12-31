"""Reader-visible runs and full rectangular blocks for the optional numerical second pass."""

import csv
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from defusedxml import ElementTree as ET
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter as col
from fingerprints import numeric
from linkage import spans, regular
from reader_access import require_reader, require_source
from raw import archive_ok
from read_series import require


@dataclass
class Block:
    source: str
    sheet: str
    bounds: tuple
    order: str
    values: np.ndarray
    heading: str
    gap: int | None = None

    @property
    def address(self):
        top, left, bottom, right = self.bounds
        return f"{col(left)}{top}:{col(right)}{bottom}"

    def reference(self):
        return dict(
            source=self.source,
            sheet=self.sheet,
            range=self.address,
            order=self.order,
            heading=self.heading,
        )

    def address_at(self, index):
        top, left, bottom, right = self.bounds
        if self.order == "row-major":
            i, j = divmod(index, right - left + 1)
        else:
            j, i = divmod(index, bottom - top + 1)
        return f"{col(left + j)}{top + i}"


def columns_and_rows(sh, z):
    rows = set()
    cols = set()
    # Retain visibility and reject entity declarations without allocating an
    # Element for every cell. Expat resolves namespace prefixes before callbacks.
    from xml.parsers import expat
    parser=expat.ParserCreate(namespace_separator="}")
    def reject(*args):
        raise ValueError("Unexpected worksheet DTD")
    parser.StartDoctypeDeclHandler=reject
    def visit(tag,attrs):
        key=tag.rsplit("}",1)[-1]
        if key=="sheetFormatPr" and attrs.get("zeroHeight","0").lower() in ("1","true"):
            raise ValueError("Default-hidden rows. Inspect visibility manually.")
        if key not in ("col","row") or attrs.get("hidden","0").lower() not in ("true","1"):return
        if key=="row":
            require("r" in attrs,"Unresolved hidden row")
            rows.add(int(attrs["r"]))
        else:
            a,b=int(attrs.get("min","1")),int(attrs.get("max","16384"))
            require(1<=a<=b<=16384,"Invalid column range")
            cols.update(range(a,b+1))
    parser.StartElementHandler=visit
    with z.open(sh._worksheet_path) as stream:
        parser.ParseFile(stream)
    return rows, cols


def blocks(path, title, rows, hidden, cover, interruptions=False):
    hide_r, hide_c = hidden
    grid = []
    labels = {}
    blanks = set()
    size = 0
    for i, row in enumerate(rows, 1):
        width = max(len(row), 1)
        if (
            width > 16384
            or size + width > 500000
            or cover["cells"] + width > 3500000
            or i > 100000
        ):
            cover["gaps"].append(
                [
                    path,
                    title,
                    "Worksheet, row or total size limit. Kept only the visible prefix.",
                ]
            )
            break
        size += width
        cover["cells"] += width
        values = []
        for j, item in enumerate(row, 1):
            if i in hide_r or j in hide_c:
                values.append(None)
                if item is not None:
                    cover["masked"] += 1
                continue
            if interruptions and (item is None or (isinstance(item, str) and item == "")):
                blanks.add((i, j))
            x = numeric(item)
            if x is None or abs(x) > 1.0e60:
                values.append(None)
                if (
                    isinstance(item, str)
                    and item.strip()
                    and not item.startswith("=")
                    and len(labels) < 50000
                ):
                    labels[i, j] = item.strip()[:150]
            else:
                values.append(x)
        grid.append(values)
    previous = {}
    for axis, line, start, x in spans(grid):
        if interruptions:
            prior = previous.get((axis, line))
            previous[axis, line] = start, x
            vertical = axis == "column"
            gap = (start - 1, line) if vertical else (line, start - 1)
            if prior and gap in blanks:
                first, y = prior
                if (first + len(y) == start - 1 and min(len(y), len(x)) >= 5
                        and 12 <= len(y) + len(x) <= 64):
                    last = start + len(x) - 1
                    bounds = (first, line, last, line) if vertical else (line, first, line, last)
                    heading = labels.get((first-1, line) if vertical else (line, first-1), "")
                    yield Block(path, title, bounds, axis + "-major", np.r_[y, x], heading, len(y))

        if len(x) < 8 or len(x) > 10000:
            if len(x) > 10000:
                cover["omitted_long"] += 1
            continue
        # A large baseline makes ratios near one even for irregular data.
        if regular(x) and not (interruptions and np.ptp(x) > 0 and
                               np.any(np.diff(x) < 0) and np.any(np.diff(x) > 0)):
            continue
        if axis == "column":
            bounds = (start, line, start + len(x) - 1, line)
            name = labels.get((start - 1, line), "")
            # A completely labelled adjacent categorical grouping can contain short series.
            if line > 1 and len(x) >= 16:
                groups = [
                    labels.get((i, line - 1)) for i in range(start, start + len(x))
                ]
                if all(groups) and 2 <= len(set(groups)) <= min(32, len(x) // 4):
                    pos = 0
                    for desc, g in groupby(groups):
                        m = len(list(g))
                        if m >= 8 and not regular(x[pos : pos + m]):
                            yield Block(
                                path,
                                title,
                                (start + pos, line, start + pos + m - 1, line),
                                "column-major",
                                x[pos : pos + m],
                                (name + " · " + desc).strip(),
                            )
                        pos += m
        else:
            bounds = (line, start, line, start + len(x) - 1)
            name = labels.get((line, start - 1), "")
            if interruptions:
                name = " ".join(filter(None, [name, labels.get((line-1, start), "")]))
        yield Block(
            path,
            title,
            bounds,
            "column-major" if axis == "column" else "row-major",
            x,
            name,
        )
    # A rectangle ends at a blank cell, text, hidden observation or changed boundary.
    # Exclude column and row labels explicitly. No stitching by closeness of values.
    active = {}
    for i, row in enumerate(grid + [[]], 1):
        here = set()
        for ok, g in groupby(enumerate(row, 1), key=lambda v: v[1] is not None):
            if not ok:
                continue
            seq = list(g)
            if 2 <= len(seq) <= 64:
                here.add((seq[0][0], seq[-1][0]))
        for left, right in sorted(set(active) - here):
            top = active.pop((left, right))
            h = i - top
            w = right - left + 1
            if not (2 <= h and (interruptions or h <= 64) and 16 <= h * w <= 4096):
                continue
            array = np.array(
                [v[left - 1 : right] for v in grid[top - 1 : i - 1]], float
            )
            if not np.isfinite(array).all() or np.ptp(array) == 0:
                continue
            if interruptions and w > 2 and regular(array[:, 0]):
                # Explicit regular axis only, never choose columns by score.
                yield Block(path, title, (top, left+1, i-1, right), "row-major",
                            array[:, 1:].ravel(), labels.get((top-1, left), ""))
            for order, layout in [("row-major", "C"), ("column-major", "F")]:
                x = array.ravel(order=layout)
                if not regular(x):
                    yield Block(
                        path,
                        title,
                        (top, left, i - 1, right),
                        order,
                        x,
                        labels.get((top - 1, left - 1), ""),
                    )
        for edges in sorted(here):
            active.setdefault(edges, i)


def gather(audit, interruptions=False):
    require_reader(audit)
    accepted = []
    total = 0
    c = dict(
        sheets=0,
        masked=0,
        cells=0,
        blocks=0,
        omitted_long=0,
        omitted=0,
        rectangles=0,
        manual=[],
        gaps=[],
    )

    def collect(path, title, rows, hide):
        nonlocal total
        c["sheets"] += 1
        for b in blocks(path, title, rows, hide, c, interruptions):
            if total + len(b.values) > 2800000 or len(accepted) >= 30000:
                c["omitted"] += 1
                continue
            total += len(b.values)
            accepted.append(b)
            c["rectangles"] += int(
                b.bounds[0] != b.bounds[2] and b.bounds[1] != b.bounds[3]
            )

    for name, info in audit["inputs"].items():
        path = Path(name)
        require_source(path)
        if path.suffix.lower() not in (".csv", ".tsv", ".xlsx", ".xlsm"):
            c["manual"].append(name)
            continue
        require(
            path.is_file() and not path.is_symlink() and info.get("sha256"),
            "Expected a local pinned reader input",
        )
        try:
            require(path.stat().st_size <= 200000000, "File exceeds 200 MB")
            if path.suffix.lower() in (".csv", ".tsv"):
                with path.open(encoding="utf-8-sig", newline="") as f:
                    collect(
                        name,
                        "",
                        csv.reader(
                            f, delimiter="," if path.suffix.lower() == ".csv" else "\t"
                        ),
                        (set(), set()),
                    )
                continue
            archive_ok(path)
            book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
            try:
                with ZipFile(path) as z:
                    for sh in book:
                        if sh.sheet_state != "visible":
                            c["gaps"].append(
                                [name, sh.title, "Nonvisible worksheet. Excluded."]
                            )
                            continue
                        if c["cells"] >= 3500000:
                            c["gaps"].append(
                                [name, sh.title, "Reader budget reached. Split input."]
                            )
                            continue
                        try:
                            hide = columns_and_rows(sh, z)
                            collect(
                                name, sh.title, sh.iter_rows(values_only=True), hide
                            )
                        except Exception as e:
                            c["gaps"].append(
                                [name, sh.title, type(e).__name__ + " " + str(e)[:200]]
                            )
            finally:
                book.close()
        except Exception as e:
            c["gaps"].append([name, "", type(e).__name__ + " " + str(e)[:200]])
    c["blocks"] = len(accepted)
    return accepted, c
