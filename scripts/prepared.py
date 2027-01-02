"""Additional checks of reviewer-prepared records for a single reader packet."""
import argparse
import hashlib
import json
from pathlib import Path
import time
from reader_access import require_source
from prepared_images import run
from prepared_extended import extended
from prepared_corners import screen
from prepared_links import evaluate
from prepared_extra import numerical, supplements


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def source(root, name):
    if (
        not isinstance(name, str)
        or not name
        or ":" in name
        or "\\" in name
        or Path(name).is_absolute()
    ):
        raise ValueError("Use a relative source path")
    require_source(name)
    path = (root / name).resolve(strict=True)
    if root not in path.parents or not path.is_file() or ".." in Path(name).parts:
        raise ValueError("Source outside reader directory")
    require_source(path)
    return path


def check(root, d):
    start = time.monotonic()
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Reader directory required")
    if set(d) - {
        "images",
        "numbers",
        "linked",
        "samples",
        "figures",
        "supplements",
        "coverage",
        "article",
        "charts",
    }:
        raise ValueError("Unknown preparation key")
    images = d["images"]
    numbers = d["numbers"]
    samples = d.get("samples", {})
    figures = d.get("figures", [])
    pdfs = d.get("supplements", [])
    names = set([*figures, *pdfs, *d.get("charts", [])])
    if "article" in d:
        if Path(d["article"]).suffix.lower() != ".txt":
            raise ValueError("Use a reader-visible .txt extract")
        names.add(d["article"])
    for file, label, kind, *box in images:
        if (
            kind not in ("band", "field", "well", "other")
            or len(box) != 4
            or any(type(v) != int for v in box)
        ):
            raise ValueError("Bad panel record")
        names.add(file)
    for k, (group, n) in samples.items():
        if (
            str(int(k)) != k
            or not 0 <= int(k) < len(images)
            or type(n) != int
            or n < 1
            or not group
        ):
            raise ValueError("Invalid panel sample size")
    for loc, kind, group, values in numbers:
        if kind == "column":
            names.add(values[0])
    paths = {name: source(root, name) for name in sorted(names)}
    hashes = {name: digest(p) for name, p in paths.items()}
    if bool(figures) != bool(pdfs):
        raise ValueError("Supply both figures and supplements or neither")
    if any(Path(n).suffix.lower() != ".pdf" for n in pdfs):
        raise ValueError("Expected supplementary PDFs")
    v = run(root, d)
    active, secondary = screen(images, v["hits"])
    pairs = []
    for ids in active:
        i, j = map(int, v["hits"][ids[0]]["labels"])
        if images[i][0] != images[j][0]:
            pairs.append((ids[0], [i, j]))
    extra = numerical(
        dict(links=pairs, dimensions=[x for x in numbers if x[1] == "dimension"]),
        samples,
    )
    linked, gaps = evaluate(d.get("linked", []))
    sup = supplements(root, figures, pdfs) if pdfs else dict(extra=[], gaps=[], pages=0)
    additions = extended(d, paths, v, gaps)
    if any(digest(p) != hashes[name] for name, p in paths.items()):
        raise ValueError("Source changed during scan")
    v.update(
        extended=additions,
        active=active,
        secondary=secondary,
        extra=extra + sup["extra"],
        linked=linked,
        linkedGaps=gaps,
        supplementGaps=sup["gaps"],
        pages=sup["pages"],
        sha256=hashes,
        seconds=time.monotonic() - start,
        coverage=d.get("coverage", "unspecified"),
        version="0.27.1-beta",
    )
    return v


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reader", type=Path)
    p.add_argument("records", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    if a.reader.resolve() in a.output.resolve().parents or a.output.exists():
        p.error("Use a new output path outside reader")
    data = a.records.read_bytes()
    v = check(a.reader, json.loads(data))
    v["records_sha256"] = hashlib.sha256(data).hexdigest()
    blob = json.dumps(v, default=lambda x: x.tolist(), allow_nan=False)
    with a.output.open("x", encoding="utf8") as f:
        f.write(blob)
    print(
        "Active pairs",
        len(v["active"]),
        "secondary",
        len(v["secondary"]),
        "numerical",
        len(v["numbers"]) + len(v["linked"]),
        "additional",
        len(v["extra"]),
        "extended candidates",
        len(v["extended"]["leads"]),
    )
    if v["extended"]["gaps"] or any(
        v[k] for k in ("imageGaps", "numberGaps", "linkedGaps", "supplementGaps")
    ):
        print("Partial coverage. Review the gap lists in the saved output.")
        raise SystemExit(2)


if __name__ == "__main__":
    main()
