"""Validate the approved release matrix and render optional newer score columns."""

import argparse
import csv
import hashlib
import json
import re
from decimal import ROUND_HALF_UP, Decimal
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "assets/benchmarks"
FILES = (
    "matrix-v0.5.csv",
    "panels.json",
    "matrix.css",
    "workbooks.png",
    "recovery.png",
    "controls.png",
    "external.png",
)
# Independent of the package manifest so rebuilding the package cannot reset this check.
APPROVED = "b2f7e8610cbf7ddc2f1b9df8d909c1a62d7555d2638bb478d6c028f2edff200d"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def baseline():
    digest = hashlib.sha256()
    for name in FILES:
        data = (DATA / name).read_bytes()
        if not name.endswith(".png"):
            data = data.replace(b"\r\n", b"\n")
        digest.update(hashlib.sha256(data).digest())
    require(
        digest.hexdigest() == APPROVED,
        "Approved scores, layout or figures changed. Restore the baseline and add a separate version.",
    )
    rows = read(DATA / FILES[0])
    panels = json.loads((DATA / FILES[1]).read_text(encoding="utf-8"))
    require(
        [p["rows"] for p in panels] == [5, 9, 10, 6] and len(rows) == 30,
        "Unexpected panel structure",
    )
    require(
        len({r["id"] for r in rows}) == 30
        and sum(int(r["cases"]) for r in rows[:24]) == 2782,
        "Invalid matrix",
    )
    return rows, panels


def add_columns(rows, path):
    if not path:
        return []
    extra = read(path)
    require(len(extra) == len(rows), "Retain every row, including untested rows")
    fields = path.read_text(encoding="utf-8").splitlines()[0].split(",")
    versions = fields[2:]
    require(
        fields[:2] == ["id", "cases"]
        and versions
        and len(set(versions)) == len(versions),
        "Expected id,cases and distinct version headers",
    )
    require(
        all(re.fullmatch(r"v\d+\.\d+(?:\.\d+)?", v) for v in versions),
        "Use version headers such as v0.6",
    )
    numbers = [tuple(map(int, (v[1:] + ".0").split(".")[:3])) for v in versions]
    require(
        numbers == sorted(set(numbers), reverse=True) and numbers[-1] > (0, 5, 0),
        "Add newer versions only, newest first",
    )
    for r, t in zip(rows, extra, strict=True):
        require(
            None not in t and (r["id"], r["cases"]) == (t["id"], t["cases"]),
            "Changed row or denominator at " + r["id"],
        )
        for v in versions:
            x = t[v]
            require(
                x == "" or (x and x.isdecimal() and int(x) <= int(r["cases"])),
                "Invalid count for " + r["id"],
            )
            r[v] = x
    for v in versions:
        for i, j in [(24, 5), (27, 14)]:
            require(rows[i][v] == rows[j][v], "Inconsistent repeated sequence score")
        if all(rows[j][v] for j in (24, 25, 26)):
            require(
                int(rows[24][v]) == sum(int(rows[j][v]) for j in (25, 26)),
                "Inconsistent sequence subsets",
            )
    return versions


def render(rows, panels, versions):
    css = (DATA / "matrix.css").read_text(encoding="utf-8")
    width = 1040 + 160 * len(versions)
    pages = []
    start = 0
    for panel in panels:
        name = panel["id"]
        ext = name == "external"
        cols = (
            versions + ["revised", "v0.4"] + (["PubBug", "Metascience"] if ext else [])
        )
        labels = [
            "PubpeerCheck"
            + ("<br>" if ext else " ")
            + ("v0.5" if v == "revised" else v)
            for v in cols
        ]
        if name == "workbooks":
            labels[len(versions)] = "Development builds &amp; v0.5"
        if ext:
            labels[-2:] = ["PubBug<br>Sequence scan", "Metascience<br>Ordered matcher"]
        header = "".join(f"<th>{x}</th>" for x in [panel["title"], *labels])
        body = []
        for r in rows[start : start + panel["rows"]]:
            n = int(r["cases"])
            key = r["id"]
            nums = [int(r[v]) if r[v] else None for v in cols]
            valid = [x for x in nums if x is not None]
            best = (
                min
                if name == "controls"
                or key in ("external.controls", "external.unrelated")
                else max
            )(valid)
            cells = []
            for i, x in enumerate(nums):
                if x is None:
                    cells.append('<td class="na">—</td>')
                    continue
                winner = (
                    x == best and valid.count(best) == 1 and key != "journal.workbooks"
                )
                cls = ("new" if i == 0 else "old") if winner else ""
                pct = (Decimal(100 * x) / n).quantize(
                    Decimal("0.1"), rounding=ROUND_HALF_UP
                )
                cells.append(f'<td class="{cls}">{pct}%<i>{x} / {n}</i></td>')
            label, definition = r["benchmark"], r["definition"]
            if versions and key == "final.workbooks":
                label = "04　Final workbook set"
                definition = (
                    "Original blind comparison · Later reruns are regression tests"
                )
            body.append(
                f'<tr><th scope="row">{escape(label)}<i>{escape(definition)}</i></th>{"".join(cells)}</tr>'
            )
        start += panel["rows"]
        note = escape(panel["note"])
        if versions:
            note = "v0.5 release notes · " + note + " A dash means untested."
        pages.append(
            f'<section id="{name}"><table><thead><tr>{header}</tr></thead><tbody>{"".join(body)}</tbody></table><footer>{note}</footer></section>'
        )
    if versions:
        css += f"section{{max-width:{width}px}}table{{min-width:{width - 52}px}}th:first-child,#workbooks th:first-child{{width:480px}}#external th:first-child{{width:346px}}"
    return f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>PubpeerCheck benchmarks</title><style>{css}</style><body data-width="{width}">{"".join(pages)}</body></html>'


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--columns", type=Path)
    parser.add_argument("--html", type=Path)
    args = parser.parse_args()
    rows, panels = baseline()
    versions = add_columns(rows, args.columns)
    html = render(rows, panels, versions)
    if args.html:
        args.html.write_text(html, encoding="utf-8")
    print(
        "Verified 4 panels, 24 original measures, 6 comparison rows and",
        len(versions),
        "additional versions.",
    )
