"""Turn one local JATS article into a labelled table/figure index and literal cells."""

import argparse
import json
import os
from pathlib import Path

from reader_access import require_source

from defusedxml import ElementTree as ET
from issues import require
from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter as letter
from verify import seal, sha


def text(n):
    return " ".join("".join(n.itertext()).split()) if n is not None else ""


def value(n):
    """Prevent merged footnote digits or scientific exponents from becoming observations."""
    parts = []

    def walk(el):
        if el.text:
            parts.append(el.text)
        for child in el:
            if child.tag in (
                "sup",
                "sub",
                "xref",
                "inline-formula",
                "math",
                "graphic",
                "inline-graphic",
                "disp-formula",
                "alternatives",
            ):
                parts.append(" [" + child.tag + " " + text(child) + "] ")
            else:
                if child.tag in ("p", "break", "list", "list-item"):
                    parts.append(" | ")
                walk(child)
            if child.tail:
                parts.append(child.tail)

    walk(n)
    v = " ".join("".join(parts).split())
    if v.startswith("| "):
        v = v[2:]
    require(len(v) <= 32767, "Cell exceeds Excel text limit")
    return v


def detail(el):
    return dict(
        id=el.get("id", ""),
        label=text(el.find("label")),
        caption=text(el.find("caption")),
        graphic_refs=[
            a
            for c in el.iter()
            if c.tag in ("graphic", "media", "inline-graphic")
            for k, a in c.attrib.items()
            if k.split("}")[-1] == "href"
        ],
    )


def tabulate(t):
    require(len(list(t.iter("table"))) == 1, "Nested table")
    specs = []
    grid = set()
    tags = []
    for child in t:
        if child.tag == "tr":
            tags.append(("row", child))
        elif child.tag in ("thead", "tbody", "tfoot"):
            tags.extend((child.tag, tr) for tr in child.findall("tr"))
    require(
        len(tags) == len(t.findall(".//tr")) > 0 and len(tags) <= 10000,
        "Unsupported or missing rows",
    )
    xmax = 0
    for y, (kind, r) in enumerate(tags, 1):
        x = 1
        for ordinal, c in enumerate(r, 1):
            require(c.tag in ("td", "th"), "Unsupported child inside row")
            while (y, x) in grid:
                x += 1
            width = int(c.get("colspan", "1"))
            height = int(c.get("rowspan", "1"))
            require(
                1 <= width
                and 1 <= height
                and x + width - 1 <= 512
                and y + height - 1 <= len(tags),
                "Invalid span",
            )
            require(len(grid) + width * height <= 200000, "Table size limit")
            for dy in range(height):
                for dx in range(width):
                    pos = (y + dy, x + dx)
                    require(pos not in grid, "Overlapping span")
                    grid.add(pos)
            val = value(c)
            specs.append(
                dict(
                    cell=letter(x) + str(y),
                    row=y,
                    ordinal=ordinal,
                    type=c.tag,
                    section=kind,
                    rowspan=height,
                    colspan=width,
                    value=val,
                )
            )
            x += width
            xmax = max(xmax, x - 1)
    require(xmax and xmax * len(tags) <= 200000, "Table dimensions too large")
    return dict(
        rows=len(tags),
        columns=xmax,
        cells=specs,
        unoccupied=len(tags) * xmax - len(grid),
    )


def read(src, doi):
    require(
        src.is_file() and not src.is_symlink() and src.stat().st_size <= 20_000_000,
        "Use one local XML article up to 20 MB",
    )
    require_source(src)
    digest = sha(src)
    root = ET.parse(src).getroot()
    for e in root.iter():
        e.tag = e.tag.split("}")[-1]
    require(
        root.tag == "article" and root.find("body") is not None,
        "One full article required",
    )
    meta = root.find("front/article-meta")
    require(meta is not None, "Article metadata required")
    ids = [
        dict(type=c.get("pub-id-type", ""), value=text(c))
        for c in meta.findall("article-id")
    ]
    if doi:
        known = {v["value"].casefold() for v in ids if v["type"] == "doi"}
        require(
            {doi.casefold()} == known, "Article DOI missing, ambiguous or different"
        )
    doc = dict(
        source=str(src.resolve()),
        source_sha256=digest,
        script_sha256=sha(Path(__file__)),
        ids=ids,
        title=text(meta.find("title-group/article-title")),
        figures=[],
        tables=[],
        gaps=[],
        supplements=[],
        notes="Body only. Text normalized for whitespace. Wrapped annotations retained as text. Spans occupy cells only at top left. Links not fetched. Verify each cited value in the original.",
    )
    body = root.find("body")
    doc["figures"] = [detail(f) for f in body.iter("fig")]
    doc["supplements"] = [detail(f) for f in body.iter("supplementary-material")]
    outside = len(list(root.iter("table-wrap"))) - len(list(body.iter("table-wrap")))
    if outside:
        doc["gaps"].append(f"{outside} table wrappers outside article body")
    n_other = len(list(body.iter("table"))) - sum(
        len(list(w.iter("table"))) for w in body.iter("table-wrap")
    )
    if n_other:
        doc["gaps"].append("Check nested or unwrapped table structures")
    total = 0
    for i, w in enumerate(body.iter("table-wrap"), 1):
        item = detail(w)
        item.update(order=i, footnotes=text(w.find("table-wrap-foot")))
        doc["tables"].append(item)
        try:
            t = list(w.iter("table"))
            require(len(t) == 1, "Need one machine-readable table inside wrapper")
            require(i <= 500, "Table count limit")
            a = tabulate(t[0])
            total += a["rows"] * a["columns"]
            require(total <= 400000, "Article table size limit")
            item.update(**a, sheet=f"Table-{i:03d}")
            if a["unoccupied"]:
                doc["gaps"].append(
                    f"Table {i} has unoccupied cells. Check row lengths."
                )
        except ValueError as ex:
            doc["gaps"].append(f"Table {i} skipped. {ex}")
    require(sha(src) == digest, "Source changed while reading")
    return doc


def save(d, out):
    out.mkdir(parents=True)
    accepted = [t for t in d["tables"] if "sheet" in t]
    if accepted:
        b = Workbook()
        b.remove(b.active)
        for t in accepted:
            sh = b.create_sheet(t["sheet"])
            for spec in t["cells"]:
                c = sh[spec["cell"]]
                c.value = spec["value"]
                c.data_type = "s"
        p = out / "tables.xlsx"
        b.save(p)
        b.close()
        b = load_workbook(p, data_only=False, keep_links=False)
        for t in accepted:
            sh = b[t["sheet"]]
            for spec in t["cells"]:
                c = sh[spec["cell"]]
                require(
                    c.data_type != "f" and (c.value or "") == spec["value"],
                    "Workbook cell did not round-trip",
                )
        b.close()
    (out / "jats.json").write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
    seal(out)
    print(
        f"{len(accepted)} of {len(d['tables'])} tables, {len(d['figures'])} figure records, {len(d['gaps'])} limitations"
    )


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--doi", help="Require the specified primary DOI without URL prefix")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    try:
        require(not a.out.is_symlink() and not a.out.exists(), "Choose a fresh output")
        save(read(a.source, a.doi), a.out)
    except (ValueError, ET.ParseError, OSError) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
