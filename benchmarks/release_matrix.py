"""Preserve the fixed denominators while showing one previous release at a time.

This report is separate from the historical artifacts inside the skill. Only
public aggregates are needed. Use --render NEW_FILE before exporting the PNGs.
"""
import argparse
import csv
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
from pathlib import Path
import re
from runpy import run_path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BASE = run_path(str(ROOT / "scripts/benchmark_matrix.py"))
require = BASE["require"]
PANELS = ("workbooks", "recovery", "controls", "external")
FILES = ("scores.csv", "whole-workflow.csv", "notes.json", "matrix.html",
         *(p + ".png" for p in PANELS))
# Append a release only once it has passed review and has an exact predecessor.
PREVIOUS = {"v0.7": "v0.6"}
FROZEN = {
    "v0.7": "b967f814394b611121b70badff1b5a876d9bdb3a6aacbf6849389256ced1e69c"
}


def digest(path):
    raw = path.read_bytes()
    if path.suffix != ".png":
        raw = raw.replace(b"\r\n", b"\n")
    return sha256(raw).hexdigest()


def read_scores(path, rows, current, previous):
    """Use the original parser to check order, counts, partitions and repeated rows."""
    with path.open(encoding="utf-8", newline="") as f:
        table = list(csv.reader(f))
    versions = [current, previous]
    require(table and table[0] == ["id", "cases", *versions], "Expected exactly one predecessor")
    require(len(table) == len(rows) + 1, "Missing or extra benchmark row")
    for cells, original in zip(table[1:], rows, strict=True):
        require(len(cells) == 4 and cells[0:2] == [original["id"], original["cases"]],
                "Changed identity, order or denominator at " + original["id"])
        for value in cells[2:]:
            require(re.fullmatch(r"0|[1-9][0-9]*", value) and int(value) <= int(original["cases"]),
                    "Missing or out-of-range count at " + original["id"])
    if len(rows) == 30:
        require(BASE["add_columns"](rows, path) == versions, "Unexpected release columns")
    return table[1:]


def load(current, directory=None):
    require(current in PREVIOUS, "Unregistered release")
    previous = PREVIOUS[current]
    directory = directory or HERE / current / "fixed"
    rows, panels = BASE["baseline"]()
    counts = read_scores(directory / "scores.csv", rows, current, previous)
    expanded = read_scores(directory / "whole-workflow.csv", rows[:5], current, previous)
    # The two views reuse the same papers. Never pool the results.
    for data, extra in zip(counts[:4], expanded[:4], strict=True):
        require(all(int(a) <= int(b) for a, b in zip(data[2:], extra[2:], strict=True)),
                "A previously credited target was lost in the combined view")
    if previous in PREVIOUS:
        for filename, entries in (("scores.csv", counts), ("whole-workflow.csv", expanded)):
            archived = BASE["read"](HERE / previous / "fixed" / filename)
            require([r[3] for r in entries] == [r[previous] for r in archived],
                    "Previous release changed in " + filename)
    notes = json.loads((directory / "notes.json").read_text(encoding="utf-8"))
    require(list(notes) == list(PANELS), "Missing or reordered panel notes")
    for panel in panels:
        note = notes[panel["id"]]
        require(isinstance(note, str) and note.strip(), "Missing interpretation")
        panel["note"] = note
    return rows, panels, previous


def display(version):
    return version + (" pilot" if version == "v0.6" else "")


def render(current, directory=None):
    rows, panels, previous = load(current, directory)
    # Relabel a private copy of the two display slots in the approved renderer.
    # Leave the source matrix, including its two external components, untouched.
    view = [dict(r, revised=r[current], **{"v0.4": r[previous]}) for r in rows]
    view[0]["definition"] = "Main scan · Includes approximate leads"
    for row in view[1:3]:
        row["definition"] = view[0]["definition"]
    view[3].update(benchmark="04　Final workbook set",
                   definition="Original three passes · Includes one partial match")
    for row in view:
        if row["id"] == "transformations.controls":
            row["definition"] = "Includes 8 edited sequences and 72 negatives"
    markup = BASE["render"](view, panels, [])
    markup = markup.replace("Development builds &amp; v0.5", "PubpeerCheck " + display(current))
    for sep in (" ", "<br>"):
        for old, new in (("v0.5", current), ("v0.4", previous)):
            markup = markup.replace("PubpeerCheck" + sep + old, "PubpeerCheck" + sep + display(new))
    require(set(re.findall(r"v\d+\.\d+(?:\.\d+)?", markup)) == {current, previous},
            "Missing release or unexpected historical comparison")
    sections = re.findall(r'<section id="([^"]+)">(.*?)</section>', markup, re.S)
    require([name for name, _ in sections] == list(PANELS), "Changed panel order")
    i = 0
    for name, section in sections:
        cols = [current, previous] + (["PubBug", "Metascience"] if name == "external" else [])
        rendered = re.findall(r'<th scope="row">.*?</th>(.*?)</tr>', section, re.S)
        expected = next(p["rows"] for p in panels if p["id"] == name)
        require(len(rendered) == expected, "Changed row count in " + name)
        for body in rendered:
            row = rows[i]
            i += 1
            cells = re.findall(r'<td[^>]*>(.*?)</td>', body)
            require(len(cells) == len(cols), "Wrong display columns")
            for col, cell in zip(cols, cells, strict=True):
                n, x = int(row["cases"]), int(row[col])
                pct = (Decimal(100 * x) / n).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
                require(cell == f"{pct}%<i>{x} / {n}</i>", "Display mismatch at " + row["id"])
    require(i == 30, "Missing benchmark measure")
    return markup


def verify(current, *, check_links=False):
    folder = HERE / current / "fixed"
    markup = render(current)
    require((folder / "matrix.html").read_text(encoding="utf-8") == markup, "Stale rendered table")
    hashes = folder / "SHA256SUMS.txt"
    require(digest(hashes) == FROZEN[current], "Unexpected checksum list")
    expected = "".join(f"{digest(folder / k)}  {k}\n" for k in FILES)
    require(hashes.read_text(encoding="utf-8") == expected, "Released benchmark files changed")
    if check_links:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        images = [f"(benchmarks/{current}/fixed/{p}.png)" for p in PANELS]
        indices = [readme.find(img) for img in images]
        require(all(readme.count(img) == 1 for img in images) and indices == sorted(indices),
                "Missing or reordered fixed figures in release summary")
    print(f"{current}: 11 sets, 2,782 cases, 24 measures, 6 overlapping external rows and 4 figures verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", nargs="?", default=next(reversed(PREVIOUS)))
    parser.add_argument("--render", type=Path)
    args = parser.parse_args()
    if args.render:
        content = render(args.version)
        with args.render.open("x", encoding="utf-8", newline="\n") as f:
            f.write(content)
    else:
        verify(args.version, check_links=args.version == next(reversed(PREVIOUS)))
