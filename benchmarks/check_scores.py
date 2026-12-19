"""Check published aggregate counts against both Markdown summaries. No study inputs required."""

import csv
import hashlib
import runpy
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXPECTED = {
    "holdout": 10,
    "confirm": 12,
    "transfer": 12,
    "final": 16,
    "journal": 8,
    "sequences": 540,
    "transformations": 304,
    "groups": 1080,
    "images": 360,
    "transforms": 220,
    "fresh": 220,
}


def check(condition, label):
    if not condition:
        raise ValueError(label)


def table_rows(name):
    for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
        if line.startswith("|"):
            yield [
                cell.strip().replace("**", "") for cell in line.strip("|").split("|")
            ]


def main():
    counts = Counter()
    scores = {}
    with (HERE / "scores-v0.5.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            key = (row["set"], row["subset"])
            check(key not in scores, f"Duplicate subset {key}")
            n, old, new = (int(row[k]) for k in ("cases", "v0.4", "revised"))
            check(0 <= old <= n and 0 <= new <= n and n > 0, key)
            counts[key[0]] += n
            scores[key] = [n, old, new]
    check(counts == EXPECTED, counts)
    check(sum(counts.values()) == 2782, "Unexpected total")
    published = []
    for cells in table_rows("BENCHMARKS.md"):
        if len(cells) == 5 and cells[4].isdigit():
            published.append(list(map(int, cells[2:5])))
        elif len(cells) == 5 and cells[1].isdigit():
            published.append(list(map(int, cells[1:4])))
    check(
        published == list(scores.values()), "Detailed Markdown scores differ from CSV"
    )
    overview = list(table_rows("README.md"))
    # A package manifest refresh must not silently change release history.
    source = (HERE / "scores-v0.5.csv").read_bytes().replace(b"\r\n", b"\n")
    check(
        hashlib.sha256(source).hexdigest()
        == "610e9f7489638904d8b2696abd82b3cfe29fef4218112443884893de1d85a614",
        "Historical score table changed",
    )
    rules = (
        (ROOT / "BENCHMARKS.md")
        .read_text(encoding="utf-8")
        .split("## How to check the release")[0]
    )
    check(
        hashlib.sha256(rules.encode()).hexdigest()
        == "85830040cb0ca2ca163ffa442ea9af079844d86485377de11c7b1b3f37b94a56",
        "Archived v0.5 scoring rules changed. Document new protocols separately.",
    )
    matrix = runpy.run_path(str(ROOT / "scripts/benchmark_matrix.py"))
    rows, panels = matrix["baseline"]()
    expected = {".".join(k): v for k, v in scores.items()}
    actual = {
        r["id"]: [int(r[k]) for k in ("cases", "v0.4", "revised")] for r in rows[:24]
    }
    check(actual == expected, "Matrix differs from original scores")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    images = [f"(assets/benchmarks/{p['id']}.png)" for p in panels]
    positions = [readme.find(img) for img in images]
    check(
        positions == sorted(positions)
        and all(readme.count(img) == 1 for img in images),
        "Figure order or count changed",
    )
    n, old, new = scores["final", "workbooks"]
    for hits in [old, 10, new]:
        rate = (Decimal(100 * hits) / n).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
        expected = [f"{hits}/{n}", f"{rate}%"]
        check(any(r[1:3] == expected for r in overview), expected)
    print(f"{len(counts)} sets, {sum(counts.values()):,} cases. Both summaries agree.")
    release = runpy.run_path(str(HERE / "release_matrix.py"))
    check(
        release["digest"](HERE / "v0.7/SHA256SUMS.txt")
        == "f59b0a81e835a4698cb559d954d687b223a4c1c3aa408b417a00de16131a152d",
        "The original three v0.7 studies changed",
    )
    runpy.run_path(str(HERE / "v0.7/check.py"))["main"]()
    versions = release["PREVIOUS"]
    for version in versions:
        release["verify"](version, check_links=version == next(reversed(versions)))


if __name__ == "__main__":
    main()
