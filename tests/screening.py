"""Synthetic workbook, curve alignment and aggregation tests. No macros are executed."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from curve_screen import align, candidate, compare, sibling_summary
from formulas import classify
from verify import sha


def workbook(path):
    book = Workbook()
    ws = book.active
    ws.title = "Summary"
    ws.append(["Readings", "Arithmetic", "Control", "Neighbour", "Hidden"])
    ws.append([4.25, "=AVERAGE(A2:A6)+2", "=AVERAGE(A2:A6)", "=A2*2", "=RAND()"])
    ws.append([5.29, "=AVERAGE(A2:A6)*1.2", "=AVERAGE(A2:A6)*100", 10.58, "=RAND()"])
    ws.append([3.23, "=RANDBETWEEN(1,20)", '=IF(A3=1,"RAND()",0)', "=A4*2", "=RAND()"])
    ws.append([9.11, "=A5*RAND()", "=NORM.INV(0.5,1,0.1)"])
    ws.append([6.19, "=0.3+STDEV(A2:A6)", "=SUM(A2:A6)+0"])
    ws.append([4.66, "=RAND()"])
    ws.row_dimensions[7].hidden = True
    ws.column_dimensions["E"].hidden = True
    hidden = book.create_sheet("Excluded")
    hidden.sheet_state = "veryHidden"
    hidden["A1"] = "=RAND()"
    literal = book.create_sheet("Shared")
    literal["A1"] = 1
    literal["B1"] = "=AVERAGE(A1:A5)+1"
    literal["B2"] = "=AVERAGE(A2:A6)+1"
    traces = book.create_sheet("Wavelength")
    traces.append(
        [
            "Wavelength (nm)",
            "Sample",
            "Independent",
            "Shared fluctuations",
            "Same measurements",
        ]
    )
    rng = np.random.default_rng(901)
    x = np.arange(60.0)
    a = rng.normal(size=60)
    b = rng.normal(size=60)
    for i, y, z in zip(x, a, b, strict=True):
        traces.append([i, i + y, i + z, 4 - i + y, i + y])
    partial = book.create_sheet("Time points")
    partial.append(["Early", "Middle", "Late"])
    for i, (y, z) in enumerate(zip(a[:8], b[:8], strict=True)):
        partial.append([y, z, y if i < 5 else i + 0.5])
    book.save(path)
    with ZipFile(path) as z:
        members = {k: z.read(k) for k in z.namelist()}
    sheet = "xl/worksheets/sheet3.xml"
    members[sheet] = (
        members[sheet]
        .replace(
            b"<f>AVERAGE(A1:A5)+1</f>",
            b'<f t="shared" ref="B1:B2" si="1">AVERAGE(A1:A5)+1</f>',
        )
        .replace(b"<f>AVERAGE(A2:A6)+1</f>", b'<f t="shared" si="1"/>')
    )
    with ZipFile(path, "w") as z:
        for k, data in members.items():
            z.writestr(k, data)


def run(*args, ok=True):
    result = subprocess.run(
        [ROOT / "scripts" / args[0], *args[1:]], capture_output=True, text=True
    )
    assert (result.returncode == 0) == ok, result.stderr + result.stdout


def test_overlap(folder):
    # One exact clone, a shift and a change of scale. All six pairings
    # already have direct evidence in the two existing numeric screens.
    rng = np.random.default_rng(1231)
    x = np.arange(45.0)
    y = np.round(10 + rng.normal(size=45), 6)
    path = folder / "series.csv"
    raw = np.column_stack(
        (x, y, y, y + 3, 5 * y + 33, 15 + rng.normal(size=45), 15 + rng.normal(size=45))
    )
    np.savetxt(
        path, raw, delimiter=",", header="Time (s),L,R,M,N,S,T", comments="", fmt="%.6f"
    )
    out = folder / "overlap"
    run("run", path, "--out", out, "--mode", "quick")
    run("check", out)
    data = json.loads((out / "audit.json").read_text())
    profiles = json.loads((out / "screening.json").read_text())["profiles"]
    matched = [p for p in profiles["pairs"] if p.get("candidate")]
    assert len(matched) == 6 and all(
        p.get("linked_to") and "signal" not in p for p in matched
    )
    assert not any(h["test"].startswith("curve /") for h in data["signals"])
    groups = json.loads((out / "queue.json").read_text())
    assigned = {key: i for i, g in enumerate(groups) for key in g["ids"]}
    assert len(assigned) == len(data["signals"])
    by_test = {v["test"]: v["id"] for v in data["signals"]}
    assert (
        assigned[by_test["ordered series repeated"]]
        == assigned[by_test["table / identical_column"]]
    )


def test():
    for x, expected in [
        ("=AVERAGE(A1:A3)+1", "summary offset"),
        ("=SUM(A1:A5)*1000", "decimal conversion"),
        ("=1.3*MEDIAN(A1:A5)", "summary scale"),
        ("=_xlfn.RANDARRAY(2,2)", "random function"),
        ("=NORM.INV(0.25,0,1)", None),
        ("=NORM.INV(RAND(),0,1)", "random function"),
        ("=AVERAGE(A1:A3)+0", None),
        ("=AVERAGE(A1:A3)*1", None),
        ("=AVERAGE(A1:A3)", None),
        ('="RAND()"', None),
        ('=IF(A1="RANDBETWEEN(1,4)",10,5)', None),
        ("=AVERAGE(IF(A1:A5>0,A1:A5))-2.5", "summary offset"),
    ]:
        assert classify(x)[0] == expected, (x, classify(x))
    x = np.arange(100.0)
    rng = np.random.default_rng(1042)
    y = x + rng.normal(size=len(x))
    z = x + rng.normal(size=len(x))
    y2 = y - 3 * x
    row = align(x, y, x[::-1], y2[::-1])
    assert (
        row["grid"] == "observed"
        and row["reversed_axes"] == [False, True]
        and row["second_r"] > 0.99999999
    )
    # Verify the trend term in physical units on a nonzero, non-unit grid.
    grid = 340 + 2.5 * x
    changed = 1.37 * y - 0.27 * grid + 31.25
    estimate = align(grid, y, grid, changed)
    fit = estimate["with_axis"]
    assert np.allclose(
        [fit[k] for k in ("multiplier", "trend", "intercept")],
        [1.37, -0.27, 31.25],
        atol=1e-10,
    )
    assert fit["max_error"] < 1e-10 and estimate["max_error"] > 0.1
    independent = align(x, y, x, z)
    assert independent["raw_r"] > 0.99 and abs(independent["second_r"]) < 0.4
    pair = [row, independent, align(x, y2, x, z)]
    sibling_summary(pair)
    assert candidate(row) and not candidate(independent)
    assert row["other_pairs"] == 2 and row["siblings_at_least_as_high"] == 0
    grid = np.arange(0, 99.1, 0.5)
    interp = align(x, y, grid, np.interp(grid, x, y))
    assert (
        interp["grid"] == "linear interpolation"
        and interp["n"] == 100
        and interp["raw_r"] > 0.999999
    )
    assert compare(x, x**2)["second_r"] is None
    for bad in [x + 200, np.ones(100), np.r_[x[:30], x[30:] + 10], x[:11]]:
        try:
            align(x, y, bad, y[: len(bad)])
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid axis accepted")
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        test_overlap(folder)
        path = folder / "workbook.xlsx"
        workbook(path)
        csv = folder / "example.csv"
        csv.write_text("Values,Test\n1,=RAND()\n2,=AVERAGE(A2:A3)+5\n")
        before = sha(path)
        out = folder / "scan"
        run("run", path, csv, "--out", out, "--mode", "quick")
        assert sha(path) == before
        doc = json.loads((out / "audit.json").read_text())
        details = json.loads((out / "screening.json").read_text())
        rows = details["formulas"]
        assert not any("Excluded" in v["source"] for v in rows)
        summary = {
            v["cell"]: v["kind"] for v in rows if v["source"].endswith("::Summary")
        }
        assert summary == {
            "B2": "summary offset",
            "B3": "summary scale",
            "C3": "decimal conversion",
            "D3": "literal among formulas",
            "B4": "random function",
            "B5": "random function",
            "B6": "summary offset",
        }, summary
        assert any(
            r.get("shared_formula_origin") == "B1"
            and r["formula"] == "=AVERAGE(A2:A6)+1"
            for r in rows
        )
        assert len([r for r in rows if r.get("storage")]) == 2
        assert not any(
            r.get("signal") for r in rows if r["kind"] == "decimal conversion"
        )
        prof = details["profiles"]
        primary = next(p for p in prof["pairs"] if p["a"] == 0 and p["b"] == 2)
        assert (
            primary["other_pairs"] == 5
            and primary["distinct_profiles"]["profile_count"] == 3
        )
        assert primary["distinct_profiles"]["other_pairs"] == 2
        assert len(prof["curves"]) == 4 and len(prof["pairs"]) == 6, prof["curves"]
        assert any(
            p.get("linked_to") and p["a"] == 0 and p["b"] == 3 and "signal" not in p
            for p in prof["pairs"]
        )
        assert any(
            p.get("signal") and p["a"] == 0 and p["b"] == 2 for p in prof["pairs"]
        ), prof["pairs"]
        assert not any(p.get("signal") and 1 in (p["a"], p["b"]) for p in prof["pairs"])
        assert any(
            w["source"].endswith("::Time points")
            and w["same_length_pairs"] == 3
            and w["equal_pairs"] == 1
            for w in prof["aligned_windows"]
        )
        assert any(
            b["orientation"] == "column" and b["equal_pairs"] == 1
            for b in prof["duplication"]
        )
        assert not any("Error" in g["reason"] for g in doc["gaps"]), doc["gaps"]
        run("check", out)
        # A broken join must fail even if someone updates the local file checksum.
        side = out / "screening.json"
        details["formulas"][0]["signal"] = "E77777"
        side.write_text(json.dumps(details))
        manifest = out / "checksums.json"
        digest = json.loads(manifest.read_text())
        digest["screening.json"] = sha(side)
        manifest.write_text(json.dumps(digest))
        run("check", out, ok=False)
        (out / "screening.json").write_text("{}")
        run("check", out, ok=False)
    print(
        "PASS visible formulas, shared references, controls, duplicate rates, aligned windows, automatic curves, interpolation and tamper checks"
    )


if __name__ == "__main__":
    test()
