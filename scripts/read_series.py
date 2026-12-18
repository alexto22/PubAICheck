"""Read explicit original cells only. No flattening, imputation or formula execution."""

import csv
import hashlib
import re
from contextlib import ExitStack

from fingerprints import numeric
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter as col
from openpyxl.utils import range_boundaries
from raw import archive_ok


def require(test, message):
    if not test:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def address(spec):
    ref = spec["cells"].upper()
    require(
        re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]{0,6}:[A-Z]{1,3}[1-9][0-9]{0,6}", ref),
        "Use a contiguous row or column in A1:B1 notation",
    )
    a, b, c, d = range_boundaries(ref)
    require(
        1 <= a <= c <= 16384 and 1 <= b <= d <= 1048576 and (a == c or b == d),
        "One increasing row or column per series",
    )
    require(2 <= (c - a + 1) * (d - b + 1) <= 100000, "Select 2 to 100000 cells")
    return [(r, j) for r in range(b, d + 1) for j in range(a, c + 1)]


def visible(path,sh,coords):
    """Verify worksheet and row or column visibility before using focused evidence."""
    from zipfile import ZipFile
    from defusedxml import ElementTree as ET
    require(sh.sheet_state=="visible","Use a reader-visible worksheet")
    rows={r for r,c in coords}
    cols={c for r,c in coords}
    with ZipFile(path) as z,z.open(sh._worksheet_path) as fp:
        for event,e in ET.iterparse(fp,events=('end',)):
            kind=e.tag.rsplit("}",1)[-1]
            if e.get("hidden","").lower() in ("true","1"):
                if kind=="row":require("r" in e.attrib and int(e.attrib["r"]) not in rows,"Selected row hidden or unresolved")
                elif kind=="col":
                    start,end=int(e.get("min","1")),int(e.get("max","16384"))
                    require(not any(start<=c<=end for c in cols),"Selected column hidden")
            e.clear()


def read(files, specs):
    wanted = {}
    seen = set()
    rows = {}
    require(1 <= len(specs) <= 500, "Supply 1 to 500 vectors")
    size = 0
    for v in specs:
        require(
            set(v) <= {"id", "file", "sheet", "cells", "label"},
            "Unexpected series keys",
        )
        key = v["id"]
        require(
            isinstance(key, str) and key.strip() and key not in seen,
            "Duplicate or blank series ID",
        )
        seen.add(key)
        file = v["file"]
        require(file in files, "Explicit --file alias needed for " + file)
        coords = address(v)
        size += len(coords)
        require(size <= 500000, "Over 500000 requested values")
        wanted.setdefault(file, {}).setdefault(v.get("sheet", ""), set()).update(coords)
        rows[key] = dict(spec=v, coords=coords)
    require(set(files) == set(wanted), "Pass only the sources used in the plan")
    values = {}
    for alias, sheets in wanted.items():
        path = files[alias]
        require(path.stat().st_size <= 200000000, "File over 200 MB")
        suffix = path.suffix.lower()
        if suffix in (".csv", ".tsv"):
            require(set(sheets) == {""}, "CSV or TSV has no sheet name")
            coords = sheets[""]
            byrow = {}
            for r, j in coords:
                byrow.setdefault(r, []).append(j)
            last = max(byrow)
            with path.open(encoding="utf-8-sig", newline="") as f:
                rr = csv.reader(f, delimiter="\t" if suffix == ".tsv" else ",")
                for r, line in enumerate(rr, 1):
                    for j in byrow.get(r, []):
                        if j <= len(line):
                            values[alias, "", r, j] = (line[j - 1], None)
                    if r >= last:
                        break
        else:
            require(suffix in (".xlsx", ".xlsm"), "Use original Excel XML, CSV or TSV")
            archive_ok(path)
            with ExitStack() as stack:
                books = [
                    load_workbook(path, read_only=True, data_only=do, keep_links=False)
                    for do in (True, False)
                ]
                for b in books:
                    stack.callback(b.close)
                for title, coords in sheets.items():
                    sh, raw = (b[title] for b in books)
                    visible(path,sh,coords)
                    rs, cs = zip(*coords)
                    bounds = dict(
                        min_row=min(rs),
                        max_row=max(rs),
                        min_col=min(cs),
                        max_col=max(cs),
                    )
                    require(
                        (max(rs) - min(rs) + 1) * (max(cs) - min(cs) + 1) <= 8000000,
                        "Split widely separated Excel ranges",
                    )
                    for r, (a, b) in enumerate(
                        zip(
                            sh.iter_rows(**bounds), raw.iter_rows(**bounds), strict=True
                        ),
                        min(rs),
                    ):
                        for j, (v, f) in enumerate(zip(a, b), min(cs)):
                            if (r, j) in coords:
                                values[alias, title, r, j] = (
                                    v.value,
                                    str(f.value) if f.data_type == "f" else None,
                                )
    for obj in rows.values():
        spec = obj["spec"]
        cells = []
        for r, j in obj.pop("coords"):
            addr = col(j) + str(r)
            v, formula = values.get(
                (spec["file"], spec.get("sheet", ""), r, j), (None, None)
            )
            x = numeric(v)
            require(
                x is not None,
                f"{spec['id']} {addr} missing, nonnumeric or formula without cache. No implicit deletion.",
            )
            require(
                abs(x) < 2**53,
                f"{addr} magnitude too large for safe numeric comparison",
            )
            cells.append(dict(address=addr, value=x, stored=str(v), formula=formula))
        obj["cells"] = cells
        obj["formula_count"] = sum(c["formula"] is not None for c in cells)
    return rows
