"""Check the v0.7 public tables using only the standard library and aggregate counts."""
import csv
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import html
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
PANELS = ["01-papers", "02-detection", "03-false-positives"]


def plain(s):
    return " ".join(html.unescape(re.sub("<[^>]*>", " ", s)).split())


def check(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    for line in (HERE / "SHA256SUMS.txt").read_text().splitlines():
        expected, filename = line.split("  ")
        data = (HERE / filename).read_bytes()
        if not filename.endswith(".png"):
            data = data.replace(b"\r\n", b"\n")
        check(hashlib.sha256(data).hexdigest() == expected, filename)

    with (HERE / "Scores.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    markup = (HERE / "Benchmarks.html").read_text(encoding="utf-8")
    panels = re.findall(r'<section id="([^"]+)">(.*?)</section>', markup, re.S)
    check([p for p, _ in panels] == PANELS, "Panel order")
    counts = {}
    seen = set()
    i = 0
    for panel, section in panels:
        tables = re.findall(r"<thead>(.*?)</thead><tbody>(.*?)</tbody>", section, re.S)
        for header, body in tables:
            tools = [plain(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", header, re.S)][1:]
            for name, values in re.findall(r'<th scope="row">(.*?)</th>(.*?)</tr>', body, re.S):
                metric = plain(name.split("<i>")[0])
                cells = re.findall(r"<td[^>]*>(.*?)</td>", values, re.S)
                for tool, cell in zip(tools, cells, strict=True):
                    r = rows[i]
                    i += 1
                    key = (panel, metric, tool)
                    check(key == (r["Panel"], r["Metric"], r["Tool"]), key)
                    identity = (*key, r["Scope"], r["Measure"])
                    check(identity not in seen, identity)
                    seen.add(identity)
                    if not r["Count"]:
                        check(not r["Rate"] and not r["Cases"] and r["Status"] == "No comparable result", key)
                        expected = "—"
                        value = None
                    else:
                        x, n = int(r["Count"]), int(r["Cases"])
                        check(0 <= x <= n and n > 0 and r["Status"] == "Measured", key)
                        rate = (Decimal(x * 100) / n).quantize(Decimal(".1"), rounding=ROUND_HALF_UP)
                        check(r["Rate"] == f"{rate}%", key)
                        expected = f"{rate}% {x} / {n}"
                        value = (x, n)
                    counts.setdefault(key, []).append(value)
                    check(plain(cell) == expected, key)
    check(i == len(rows) == 333, "Expected 333 entries")
    for panel, metric, expected in [
        (0, "Phase 1 validation", (78, 100)),
        (0, "Phase 2 validation", (105, 120)),
        (0, "Unseen examples", (10, 20)),
        (0, "Known-case detection", (115, 120)),
        (1, "All documented pairs", (102, 134)),
        (1, "Fresh image cases · round 3", (6, 11)),
        (2, "Any image lead", (36, 40)),
    ]:
        check(counts[PANELS[panel], metric, "Candidate"] == [expected], metric)
    print("Three v0.7 panels verified. All 333 entries agree with the score ledger.")


if __name__ == "__main__":
    main()
