"""Measure the chance of any generator lead in a controlled workbook, across six passes."""

import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from openpyxl import Workbook
from scipy.stats import beta


def packet(i):
    # Independent of the numerical reference grid. One packet is one trial.
    rng = np.random.default_rng(np.random.SeedSequence([19340172, i]))
    return {
        "continuous": rng.normal(size=24),
        "rounded": rng.normal(size=24).round(1),
        "correlated": np.cumsum(rng.normal(size=24)),
        "rank": np.sort(rng.normal(size=24)),
        "gap": np.insert(rng.normal(size=18).astype(object), 9, None),
        "large": 1e12 + rng.normal(size=24) * 0.001,
        "matrix": rng.normal(size=(16, 3)),
        "counts": rng.poisson(10, size=24),
    }


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def trial(d):
    reader = d / "reader"
    reader.mkdir(parents=True)
    f = reader / "values.xlsx"
    book = Workbook()
    book.remove(book.active)
    for k, x in packet(int(d.name)).items():
        sheet = book.create_sheet(k)
        sheet.append(["measurement"])
        for v in x:
            sheet.append([v] if x.ndim == 1 else v.tolist())
    book.save(f)
    out = d / "run"
    with (d / "run.log").open("wb") as log:
        subprocess.run(
            [
                sys.executable,
                "-B",
                Path(__file__).with_name("investigate.py"),
                reader,
                "--out",
                out,
            ],
            check=True,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    return score(d)


def score(d):
    out = d / "run"
    cov = read(out / "coverage.json")
    result = {"trial": int(d.name), "input_sha256": sha(d / "reader/values.xlsx")}
    for s in ("audit", "sweep", "patterns", "extensions", "approximate", "fields"):
        m = out / s / "checksums.json"
        p = out / s / (s + ".json")
        if (
            cov[s]["state"] != "verified"
            or sha(m) != cov[s]["checksum"]
            or read(m)[p.name] != sha(p)
        ):
            raise ValueError("Invalid stage " + str(p))
        report = read(p)
        if s == "audit":
            if [v.get("sha256") for v in report["inputs"].values()] != [
                result["input_sha256"]
            ]:
                raise ValueError("Unexpected workbook")
            result[s] = sum(
                "RNG" in h["test"]
                or "rounded stream" in h["test"]
                or "replay_index" in h["details"]
                for h in report["signals"]
            )
        else:
            result[s] = len(report["records"])
    result["any"] = int(any(result[s] for s in cov))
    result["limits"] = sum(bool(c["gaps"] or c["limits"]) for c in cov.values())
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--jobs", type=int, choices=[1, 2, 3], default=1)
    parser.add_argument("--trials", type=int, default=60)
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("Use a positive number of trials")
    args.out.mkdir(parents=True)
    with (
        ThreadPoolExecutor(args.jobs) as pool,
        (args.out / "trials.csv").open("w", newline="") as f,
    ):
        rows = []
        for row in pool.map(trial, [args.out / str(i) for i in range(args.trials)]):
            if not rows:
                w = csv.DictWriter(f, fieldnames=list(row))
                w.writeheader()
            rows.append(row)
            w.writerow(row)
            f.flush()
    n = len(rows)
    k = sum(r["any"] for r in rows)
    upper = 1 if k == n else float(beta.ppf(0.95, k + 1, n - k))
    result = dict(
        workbooks=n,
        any_generator_lead=k,
        one_sided_exact_upper_95=upper,
        with_limits=sum(r["limits"] > 0 for r in rows),
        sha256=sha(args.out / "trials.csv"),
        scope="This synthetic packet family and the executed search only. No inference for real publications or individual findings.",
    )
    (args.out / "summary.json").write_text(
        json.dumps(result, indent=2), encoding="utf8"
    )
    print(result)


if __name__ == "__main__":
    main()
