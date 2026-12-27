"""Require every active community tool to have a measured A result."""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ACTIVE = ("Audit Science", "PubBug", "NoFake 0.1.2 with Codex")


def read(name):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def validate(rows):
    for name in ACTIVE:
        for row in rows:
            if row['Tool'] != name or not re.match(r"^A[123]\b", row['A measure']):
                continue
            m = re.fullmatch(r"(\d+)/(\d+) \((\d+\.\d\d)%\)", row['Result'])
            if m:
                found, total = map(int, m.groups()[:2])
                if 0 <= found <= total and total and f"{100*found/total:.2f}" == m.group(3):
                    break
        else:
            raise ValueError(f"Missing or invalid A score for {name}")
    if {r['Tool'] for r in rows} != set(ACTIVE):
        raise ValueError("Unexpected tool in current comparison")


if __name__ == '__main__':
    data = read("community.csv")
    validate(data)
    subset = read("image-subset.csv")
    if not any(r["Tool"] == ACTIVE[-1] and r["Result"] == subset[0]["NoFake 0.1.2 with Codex"]
               for r in data):
        raise ValueError("NoFake subset score differs from the A comparison")
    print(f"Verified A coverage for {len(ACTIVE)} community tools.")
