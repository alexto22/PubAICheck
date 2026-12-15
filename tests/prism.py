"""Fictional saved links. Tests must preserve every ambiguous or chained input."""

import json
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1] / "scripts"
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    src = d / "A.prism"
    with ZipFile(src, "w") as z:

        def add(path, **obj):
            z.writestr(path, json.dumps(obj))

        add("document.json", sheets={"data": ["input"]})
        for u in ("input", "out", "chained", "unused"):
            add(
                f"data/sheets/{u}/sheet.json",
                uid=u,
                title="<Test>" + u,
                table={"uid": u + "-table", "dataSets": [u + "-value"]},
            )
            z.writestr(f"data/tables/{u}-table/data.csv", "1,2\n3,4\n")
        add(
            "analyses/a/sheet.json",
            uid="a",
            title="Fit",
            isCalculated=False,
            inputSheets=[{"uid": "input"}],
            resultSheets=[{"uid": "r"}, {"uid": "c"}],
        )
        add("analyses/a/result_sheets/r.json", uid="r", dataSheet="out", name="A")
        add("analyses/a/result_sheets/c.json", uid="c", dataSheet="chained", name="B")
        add("analyses/b/sheet.json", uid="b", title="Followup", inputSheets=["chained"])
        add(
            "graphs/g/sheet.json",
            uid="g",
            title="Plot",
            inputDataSets=["out-value", "missing"],
        )
        z.writestr("analyses/a/results.json", "")
    for sel in ("inputs", "all"):
        out = d / sel
        subprocess.run(
            [root / "run", "--internal", src, "--mode", "quick", "--prism-tables", sel, "--out", out],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        subprocess.run([root / "check", out], check=True, stdout=subprocess.DEVNULL)
        doc = json.loads((out / "prism-map.json").read_text())
        t = doc["projects"][0]["tables"]
        assert [r["role"] for r in t] == [
            "input sheet",
            "stored result",
            "result also used as input",
            "unclassified",
        ]
        assert [r["selected_for_scan"] for r in t] == [True, sel == "all", True, True]
        assert (
            t[1]["graph_ids"] == ["g"] and t[1]["output_of"][0]["calculated"] == False
        )
        assert len(next(iter(doc["identical_csv"].values()))) == 4
        assert len(json.loads((out / "audit.json").read_text())["staged_aliases"]) == (
            3 if sel == "inputs" else 4
        )
        assert "prism-map.html" in (out / "worklist.html").read_text()
        assert "&lt;Test&gt;" in (out / "prism-map.html").read_text()
    copy = d / "B.prism"
    copy.write_bytes(src.read_bytes())
    out = d / "versions"
    subprocess.run(
        [
            root / "run", "--internal",
            src,
            copy,
            "--mode",
            "quick",
            "--prism-tables",
            "versions",
            "--out",
            out,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    obj = json.loads((out / "audit.json").read_text())
    matches = [
        x for x in obj["signals"] if x["test"] == "identical Prism version table"
    ]
    assert len(matches) == 3 and all(len(x["locations"]) == 2 for x in matches)
    assert len(obj["staged_aliases"]) == 3
    subprocess.run([root / "check", out], check=True, stdout=subprocess.DEVNULL)
    print(
        "PASS Prism version aliases, input and saved-result roles, chained input, stale flag, graph, ambiguous links, escaping and full inventory"
    )
