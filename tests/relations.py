"""Disposable synthetic recovery and failure tests. No published observations."""

import csv
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import openpyxl

ROOT = Path(__file__).resolve().parents[1]


def call(app, *args, ok=True):
    res = subprocess.run(
        [ROOT / "scripts" / app, *args], capture_output=True, text=True
    )
    assert (res.returncode == 0) == ok, res.stderr + res.stdout
    return res


def test(root):
    rng = np.random.default_rng(71)
    path = root / "cases.xlsx"
    w = openpyxl.Workbook()
    s = w.active
    s.title = "assay"
    group = [8.5, 12.2, 9.1, 7.6, 9.1]
    s.append(["marker", "Reference", None, None, None, None, "Other group"])
    s.append(["marker 1", *group, *group])
    for i in range(8):
        s.append(["time " + str(i), *group, *rng.normal(size=5).tolist()])
    s.append(["later", *rng.normal(size=10).tolist()])
    s.append(["time axis", 1, 2, 3, 4, 5, 1, 2, 3, 4, 5])
    s.append(["constant"] + [42] * 15)
    s.append(["reverse", *group[::-1]])
    s.append(["baseline", *group])
    t = w.create_sheet("quant")
    t.append(
        [
            "original",
            "second",
            "third",
            "unit conversion",
            "declared simulation",
            "other",
            "reference",
        ]
    )
    original = rng.normal(size=60)
    z = np.random.RandomState(11).normal(size=87)[27:]
    simulated = np.round(5 + 1.35 * z, 2)
    for i, x in enumerate(original):
        t.append(
            [
                x,
                x * 2.563 + (i == 27) if i < 54 else None,
                x * -0.5 + 5,
                x * 1000,
                simulated[i],
                rng.normal(),
                z[i],
            ]
        )
    t["H2"] = "=B2"
    t["H3"] = 2
    for i, c in enumerate("IJK"):
        g = np.random.default_rng(7).normal(size=35)[14 + 7 * i : 21 + 7 * i]
        for j, num in enumerate(g):
            t[c + str(j + 2)] = float(20 + i * 3 + num * (2 + i))
    w.save(path)
    out = root / "scan"
    call("run", path, "--out", out, "--seeds", "7,11", "--explore-offset", "50")
    d = json.loads((out / "audit.json").read_text())
    for g in d["gaps"]:
        assert g["check"] not in [
            "series groups",
            "ingest",
            "nearby headers",
            "series comparison",
            "shape discovery",
        ], g
    hits = d["signals"]
    one = next(
        h
        for h in hits
        if h["test"] == "repeated block in a series"
        and h["locations"][0].endswith("!B2:F2")
    )
    assert one["locations"][1].endswith("!G2:K2") and "Other group" in str(
        one["details"]["nearby_text_unverified"]
    )
    assert all(
        not h["locations"][0].endswith("!B12:F12")
        for h in hits
        if h["test"] == "repeated block in a series"
    )
    assert any(
        h["test"] == "ordered block repeated" and len(h["locations"]) >= 8 for h in hits
    )
    assert any(h["test"] == "series in reverse order" for h in hits)
    assert any(
        h["test"] == "paired series rule"
        and h["details"]["mismatch_positions_1_based"] == [28]
        and h["details"]["n"] == 54
        for h in hits
    )
    assert any(
        h["test"] == "RNG sequence candidate"
        and h["details"]["n"] == 21
        and h["details"]["blocks"] == 3
        for h in hits
    )
    assert any(
        h["test"] == "RNG sequence candidate" and h["details"]["n"] == 60 for h in hits
    )
    assert not any("!F2:F61" in str(h["locations"]) for h in hits if "RNG" in h["test"])
    assert [
        e
        for e in hits
        if e["test"] == "paired series rule"
        and abs(e["details"]["scale"] - 1000) < 1e-9
    ]
    assert set(
        x for k in json.loads((out / "queue.json").read_text()) for x in k["ids"]
    ) == {h["id"] for h in hits}

    def series(id, cells):
        return dict(id=id, file="w", sheet="quant", cells=cells)

    plan = dict(
        series=[series(x, x + "2:" + x + "55") for x in "ABCDEFG"],
        checks=[
            dict(id="scale", kind="pair", model="ratio", a="A", b="B"),
            dict(id="relation", kind="pair", model="affine", a="A", b="C", fit_n=5),
            dict(id="conversion", kind="pair", model="fixed", scale=1000, a="A", b="D"),
            dict(
                id="random",
                kind="rng",
                ids=["E"],
                model="affine",
                decimals=2,
                fit_n="all",
                search=dict(
                    engines=["numpy.RandomState.normal", "numpy.default_rng.normal"],
                    seeds=[7, 11],
                    max_offset=29,
                ),
            ),
            dict(
                id="wrong",
                kind="rng",
                ids=["G"],
                model="affine",
                fit_n=12,
                engine="numpy.RandomState.normal",
                seed=11,
                offset=26,
            ),
            dict(
                id="right",
                kind="rng",
                ids=["G"],
                model="affine",
                fit_n=12,
                engine="numpy.RandomState.normal",
                seed=11,
                offset=27,
            ),
        ],
    )

    def replay(doc, folder, ok=True):
        f = root / "plan.json"
        f.write_text(json.dumps(doc))
        return call(
            "trace", f, "--file", "w=" + str(path), "--out", root / folder, ok=ok
        )

    replay(plan, "precise")
    r = json.loads((root / "precise/trace.json").read_text())["results"]
    assert [x["matched"] for x in r] == [53, 54, 54, 54, 0, 54]
    assert (
        r[3]["details"]["draw_offset"],
        r[3]["check_n"],
        r[3]["details"]["discovery"]["shapes_examined"],
    ) == (27, 0, 120)
    with (root / "precise/rows.csv").open() as f:
        bad = [
            row
            for row in csv.DictReader(f)
            if row["check"] == "scale" and row["matches"] == "0"
        ]
    assert len(bad) == 1 and bad[0]["target_cell"] == "B29"
    replay(plan, "precise", False)
    call("check", root / "precise", "--source", path)
    call("check", root / "precise", "--source", root / "plan.json", ok=False)
    (root / "precise/rows.csv").write_text("altered")
    call("check", root / "precise", ok=False)
    for j, mod in enumerate(
        [dict(a="B"), dict(fit_n=54), dict(atol=1e8), dict(decimlas=3)]
    ):
        replay(
            dict(plan, checks=[dict(plan["checks"][0], **mod)]),
            "reject" + str(j),
            False,
        )
    for j, span in enumerate(["A2:B2", "A2:B3", "H2:H3", "B2:B61", "A0:A2"]):
        replay(
            dict(
                plan,
                series=[series("A", span), series("B", "B2:B55")],
                checks=plan["checks"][:1],
            ),
            "invalid" + str(j),
            False,
        )
    print(
        "PASS adjacent groups, repeated times, reversal, axis control, one discrepancy, chains, offsets, unit conversion, rounding, independent series and rejection cases"
    )


def curve_test(root):
    x = np.arange(100, dtype=float)
    rng = np.random.default_rng(42)
    a = x + rng.normal(size=len(x))
    data = np.column_stack((x, a, a - 3*x + 7, x + rng.normal(size=len(x)), 2*x))
    path = root / "curves.csv"
    np.savetxt(path, data, delimiter=",")
    plan = dict(series=[dict(id=k, file="w", cells=f"{k}1:{k}100") for k in "ABCDE"],
                checks=[dict(id="grid", kind="curves", axis="A", ids=list("BCDE"))])
    spec = root / "curve.json"
    spec.write_text(json.dumps(plan))
    out = root / "grid"
    call("trace", spec, "--file", f"w={path}", "--out", out)
    call("check", out, "--source", path)
    pairs = json.loads((out / "trace.json").read_text())["results"][0]["pairs"]
    assert len(pairs) == 6
    shared, independent, linear = pairs[:3]
    assert shared["raw_r"] < -0.99 and shared["second_r"] > 0.999999
    assert independent["raw_r"] > 0.99 and abs(independent["second_r"]) < 0.4
    assert linear["second_r"] is None
    print("Synthetic shared and independent fluctuations:", shared, independent)
    for span in ("B1:B100", "C2:C100"):
        plan["series"][2]["cells"] = span
        spec.write_text(json.dumps(plan))
        call("trace", spec, "--file", f"w={path}", "--out", root / "badgrid", ok=False)
    plan["series"][2]["cells"] = "C1:C100"
    spec.write_text(json.dumps(plan))
    data[30, 0] += 0.2
    np.savetxt(path, data, delimiter=",")
    call("trace", spec, "--file", f"w={path}", "--out", root / "irregular", ok=False)


if __name__ == "__main__":
    with TemporaryDirectory() as p:
        test(Path(p))
        curve_test(Path(p))
