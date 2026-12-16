"""Compare automatic screening on a fixed, synthetic development set.

Inputs must be reviewed source checkouts, never an article or lab directory.
The external reference is optional developer tooling, not a runtime dependency.
"""

import argparse
import base64
import hashlib
import json
import os
import platform
import runpy
import subprocess
import time
from pathlib import Path

import numpy as np
from openpyxl import Workbook

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CASES = runpy.run_path(str(ROOT / "tests/reporting.py"))["CASES"]
MODELS = runpy.run_path(str(ROOT / "tests/model.py"))["EXAMPLES"]
NAMES = [
    "Aliased scaling",
    "Projection before folds",
    "Resampling",
    "Supervised feature selection",
    "Scoring training data",
    "Training predictions",
    "Nested prediction call",
    "Validation input",
    "Evaluation set",
    "Separate validation",
    "Reassigned data",
    "Unrelated transform",
    "Row normalization",
    "Separate scopes",
    "Comments and strings",
    "Training-only resampling",
]
PIN = json.loads((HERE / "pin.json").read_text())
FORMULAS = [
    ("random", "=RAND()", True),
    ("bounded random", "=RANDBETWEEN(1,10)", True),
    ("offset", "=AVERAGE(A2:A7)+2.5", True),
    ("scale", "=AVERAGE(A2:A7)*1.3", True),
    ("normal summary", "=AVERAGE(A2:A7)", False),
    ("decimal conversion", "=AVERAGE(A2:A7)*100", False),
    ("fixed quantile", "=NORM.INV(0.5,0,1)", False),
    ("quoted function", '=IF(A2=0,"RAND()",0)', False),
]
CURVES = [
    ("same fluctuations under changed trend", 0, 1, True),
    ("same trend independent noise", 0, 2, False),
    ("different trend independent noise", 1, 2, False),
]


def fixture(packet):
    packet.mkdir()
    for i, (_, _, _, text) in enumerate(CASES):
        (packet / f"item{i:02d}.txt").write_text(text)
    for i, (text, _) in enumerate(MODELS):
        (packet / f"model{i:02d}.py").write_text(text)
    book = Workbook()
    ws = book.active
    ws.title = "Examples"
    ws.append(["Value", "Expression"])
    for i, (_, f, _) in enumerate(FORMULAS):
        ws.append([11 + (i * 17) % 13, f])
    book.save(packet / "example.xlsx")
    x = np.arange(100.0)
    rng = np.random.default_rng(42)
    a = x + rng.normal(size=len(x))
    ys = [a, a - 3 * x + 7, x + rng.normal(size=len(x))]
    np.savetxt(
        packet / "signals.csv",
        np.column_stack([x, *ys]),
        delimiter=",",
        fmt="%.17g",
        header="Wavelength (nm),Run A,Run B,Run C",
        comments="",
    )
    return [[dict(x=u, y=v) for u, v in zip(x, y, strict=True)] for y in ys]


def local(root, packet, out):
    start = time.perf_counter()
    subprocess.run(
        [root / "scripts/run", packet, "--out", out, "--mode", "full"],
        stdout=subprocess.PIPE,
        check=True,
    )
    elapsed = time.perf_counter() - start
    subprocess.run([root / "scripts/check", out], stdout=subprocess.PIPE, check=True)
    doc = json.loads((out / "audit.json").read_text())
    records = (
        json.loads((out / "screening.json").read_text())
        if (out / "screening.json").exists()
        else {}
    )
    labels = [0] * (len(CASES) + len(FORMULAS) + len(CURVES))
    details = []
    for h in doc["signals"]:
        locations = " ".join(map(str, h["locations"]))
        for i in range(len(CASES)):
            if f"item{i:02d}.txt" in locations:
                labels[i] += 1
        details.append((h["test"], [str(v).rsplit("/", 1)[-1] for v in h["locations"]]))
    for i in range(len(FORMULAS)):
        labels[len(CASES) + i] = sum(
            1
            for r in records.get("formulas", [])
            if r.get("signal") and r["cell"] == f"B{i + 2}"
        )
    prof = records.get("profiles", {})
    for i, (_, a, b, _) in enumerate(CURVES):
        target = {
            chr(66 + a) + "2:" + chr(66 + a) + "101",
            chr(66 + b) + "2:" + chr(66 + b) + "101",
        }
        # Count the same two full ranges once per raw signal, before worklist grouping.
        labels[len(CASES) + len(FORMULAS) + i] = sum(
            {str(x).split("!")[-1] for x in h["locations"] if "signals.csv!" in str(x)}
            == target
            for h in doc["signals"]
        )
    for i in range(len(MODELS)):
        labels.append(
            sum(
                any(f"model{i:02d}.py" in str(x) for x in h["locations"])
                for h in doc["signals"]
            )
        )
    return labels, dict(
        elapsed_s=elapsed,
        observations=details,
        coverage_gaps=[g["check"] for g in doc["gaps"]],
        curve_pairs=len(prof.get("pairs", [])),
        audit_sha256=hashlib.sha256(
            (root / "scripts/audit.py").read_bytes()
        ).hexdigest(),
    )


def reference(root, packet, curves):
    code = {}
    for k, v in PIN["files"].items():
        b = (root / "src/lib" / k).read_bytes()
        if hashlib.sha256(b).hexdigest() != v:
            raise ValueError("Unexpected source revision " + k)
        code[k] = b.decode()
    payload = dict(
        code=code,
        models=[x[0] for x in MODELS],
        texts=[x[-1] for x in CASES],
        workbook=base64.b64encode((packet / "example.xlsx").read_bytes()).decode(),
        curves=curves,
    )
    result = subprocess.run(
        ["node", "--permission", "--allow-fs-read=" + str(HERE), HERE / "compare.mjs"],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode:
        raise ValueError(result.stderr[-1000:])
    data = json.loads(result.stdout)
    if not data["parsed"]["formulaCount"] or data["sweep"]["pairsChecked"] != len(
        CURVES
    ):
        raise ValueError("Incomplete external parsing")
    labels = [sum(v for k, v in x.items() if k != "cues") for x in data["text"]]
    for i in range(len(FORMULAS)):
        labels.append(
            sum(
                f"B{i + 2}" in r["cells"]
                for r in data["hits"]
                if r["kind"] in ("random_formula", "tweaked_formula")
            )
        )
    for _, a, b, _ in CURVES:
        labels.append(
            sum(
                r["colA"] == a and r["colB"] == b for r in data["sweep"]["flaggedPairs"]
            )
        )
    labels.extend(len(v) for v in data["traces"])
    return labels, data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", required=True, type=Path)
    p.add_argument("--pubbug", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    os.umask(0o077)
    args.out.mkdir(parents=True)
    packet = args.out / "synthetic"
    curves = fixture(packet)
    rows = [dict(group="text", case=n, target=t) for n, _, t, _ in CASES]
    rows.extend(dict(group="workbook", case=n, target=t) for n, _, t in FORMULAS)
    rows.extend(dict(group="curve", case=n, target=t) for n, _, _, t in CURVES)
    rows.extend(
        dict(group="model", case=n, target=bool(t))
        for n, (_, t) in zip(NAMES, MODELS, strict=True)
    )
    summary = {}
    for name, run in [
        (
            "baseline",
            lambda: local(args.baseline.resolve(), packet, args.out / "baseline"),
        ),
        ("pubbug", lambda: reference(args.pubbug, packet, curves)),
        ("current", lambda: local(ROOT, packet, args.out / "current")),
    ]:
        labels, details = run()
        (args.out / (name + ".json")).write_text(json.dumps(details, indent=2) + "\n")
        for case, n in zip(rows, labels, strict=True):
            case[name] = n
        summary[name] = dict(
            targets_found=sum(bool(r[name]) for r in rows if r["target"]),
            control_leads=sum(bool(r[name]) for r in rows if not r["target"]),
            additional_alerts=sum(max(0, r[name] - 1) for r in rows),
        )
    totals = {
        name: dict(
            targets=sum(r["target"] for r in rows if r["group"] == name),
            controls=sum(not r["target"] for r in rows if r["group"] == name),
        )
        for name in sorted({r["group"] for r in rows})
    }
    obj = dict(
        scope="Synthetic development examples only. Selected detectors, before manual review. Additional alerts count extra responses within the same scored case. Other background observations remain in separate logs.",
        case_counts=totals,
        python=platform.python_version(),
        numpy=np.__version__,
        node=subprocess.check_output(["node", "-v"], text=True).strip(),
        pubbug_revision=PIN["revision"],
        summary=summary,
        cases=rows,
    )
    (args.out / "scores.json").write_text(json.dumps(obj, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
