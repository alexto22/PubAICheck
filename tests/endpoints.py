"""Exact proportional comparison of two table shapes. All observations are fictional."""

import json
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1] / "scripts"
with tempfile.TemporaryDirectory() as td:
    d = Path(td)
    a = d / "A.prism"
    b = d / "B.prism"
    with ZipFile(a, "w") as z:

        def add(p, k):
            z.writestr(p, json.dumps(k))

        sets = [
            ("x", "xy", "11,0,12,17,,19,24,56,42\n12,0,10,30,,50,70,90,110\n"),
            ("y", "column", "0,0.05\n0.01,0.07\n0.03,0.09\n,0.11\n"),
            (
                "changed",
                "column",
                "0,0.05\n0.01,0.07\n0.03,0.09\n,0.1100000000000001\n",
            ),
            ("order", "column", "0,0.05\n0.01,0.07\n0.03,0.11\n,0.09\n"),
            ("absent", "column", "0,0.05\n0.01,0.07\n0.03,0.09\n"),
            ("invalid", "column", "0,0.05\n0.01,0.07\n0.03,0.09\n,NaN\n"),
        ]
        add("document.json", dict(sheets={"data": [k for k, _, _ in sets]}))
        for k, fmt, body in sets:
            add(
                f"data/sheets/{k}/sheet.json",
                dict(
                    uid=k,
                    title="T " + k,
                    table=dict(uid="t" + k, format=fmt, dataSets=["var" + k]),
                ),
            )
            z.writestr(f"data/tables/t{k}/data.csv", body)
        add("graphs/G/sheet.json", dict(uid="G", title="Graph", inputDataSets=["vary"]))
        z.writestr("graphs/G/data.bin", b"\x00Volume (L)-\x00<unsafe>-\x00")
    b.write_bytes(a.read_bytes())
    out = d / "out"
    subprocess.run(
        [
            root / "run", "--internal",
            a,
            b,
            "--out",
            out,
            "--mode",
            "quick",
            "--prism-tables",
            "versions",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    doc = json.loads((out / "audit.json").read_text())
    r = [
        s for s in doc["signals"] if s["test"] == "Prism row and endpoint proportional"
    ]
    assert len(r) == 1, r
    p = r[0]["details"]
    assert (p["scale"], p["n"], p["x_cell"], p["copies"]) == ("0.001", 7, "A2", 2)
    assert p["pairs"][3]["xy"] == "F2" and p["pairs"][3]["endpoint"] == "B1"
    assert len(r[0]["locations"]) == 4
    idx = json.loads((out / "prism-map.json").read_text())["projects"][0]
    v = idx["endpoint_check"]["coverage"]
    assert v["eligible_xy_rows"] == 2 and v["compared"] == 6 and len(v["omitted"]) == 1
    assert idx["graphs"][0]["text_fragments"][0]["offset"] == 1
    html = (out / "prism-map.html").read_text()
    assert "Volume (L)" in html and "&lt;unsafe&gt;" in html and "<unsafe>" not in html
    subprocess.run([root / "check", out], check=True, stdout=subprocess.DEVNULL)
    print(
        "PASS exact XY to column comparison, disjoint blank cells, true zero, changed digit, different order, missing entry, invalid token, graph hints and project copies"
    )
