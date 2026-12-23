"""End-to-end synthetic release check. No study workbooks or external downloads."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from null_workbooks import score
import evidence_levels

with TemporaryDirectory() as tmp:
    case = Path(tmp) / "0"
    reader = case / "reader"
    reader.mkdir(parents=True)
    book = Workbook()
    s = book.active
    s.title = "Example"
    s.append(["A", "B"])
    for row in [(1, 3), (2, 5), (3, 8), (4, 10), (2.5, 6.5)]:
        s.append(row)
    s["D2"] = "=T.TEST(A2:A6,B2:B6,2,2)"
    s["D3"] = "=T.TEST(A2:A5,B2:B5,2,2)"
    stream = book.create_sheet("Synthetic")
    stream.append(["Values"])
    for x in np.random.RandomState(42).normal(size=24):
        stream.append([float(x)])
    book.save(reader / "values.xlsx")
    out = case / "run"
    subprocess.run([sys.executable, "-B", ROOT / "scripts/investigate.py",
                    reader, "--out", out], check=True)
    summary = score(case)
    assert summary["fields"] > 0 and summary["any"] == 1
    ledger = json.loads((out / "fields/fields.json").read_bytes())
    assert [x["formula_cell"] for x in ledger["formula_checks"]["review"]] == ["D2"]
    assert any(x["sheet"] == "Synthetic" and x["seed"] == 42 for x in ledger["records"])
    assert json.loads((out / "audit/audit.json").read_bytes())["skill_version"] == "0.10.0-alpha"
    assert ledger["scope"]["checked_prefixes"]["confirming_checks"] > 0
    evidence_levels.check(out)
    index = out / evidence_levels.REPORT
    changes = json.loads(index.read_bytes())
    assert changes["records"] and sum(changes["counts"].values()) == len(changes["records"])
    changes["records"][0]["matched"] = 10**8
    index.write_text(json.dumps(changes), encoding="utf-8")
    try:
        evidence_levels.check(out)
    except ValueError:
        pass
    else:
        raise AssertionError("Evidence tamper was accepted")
    print("PASS six stages, field evidence, summary-in-range and clean range, calibration count")
