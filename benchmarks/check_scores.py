"""Check published aggregate counts against both Markdown summaries. No study inputs required."""

import csv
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
    selected = [
        ("sequences", "targets"),
        ("groups", "known"),
        ("transformations", "targets"),
        ("fresh", "transformed"),
        ("fresh", "artwork"),
    ]
    for key in selected:
        n, old, new = scores[key]
        check(any(r[1:] == [f"{old}/{n}", f"{new}/{n}"] for r in overview), key)
    n, old, new = scores["final", "workbooks"]
    for hits in [old, 10, new]:
        rate = (Decimal(100 * hits) / n).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
        expected = [f"{hits}/{n}", f"{rate}%"]
        check(any(r[1:3] == expected for r in overview), expected)
    print(f"{len(counts)} sets, {sum(counts.values()):,} cases. Both summaries agree.")


if __name__ == "__main__":
    main()
