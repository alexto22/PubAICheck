"""End-to-end visual reporting, direct cell read, exclusions and fail-closed checks."""

import copy
import hashlib
import json
import sys
import subprocess
import tempfile
from pathlib import Path

import openpyxl
import pypdfium2 as pdf
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def call(name, *args, ok=True):
    x = subprocess.run([sys.executable,"-B",ROOT / "scripts" / ({"check":"verify"}.get(name,name)+".py"), *args], text=True, capture_output=True)
    assert (x.returncode == 0) == ok, (x.stdout, x.stderr)


with tempfile.TemporaryDirectory() as t:
    d = Path(t)
    out = d / "scan"
    out.mkdir()
    source = d / "numbers.xlsx"
    b = openpyxl.Workbook()
    for row in [
        ["Group", "One", "Two", "Three"],
        ["Sample A", 3817, 54, 12],
        ["Sample B", 3817, 93, 8],
    ]:
        b.active.append(row)
    b.save(source)
    photo = d / "sample.png"
    Image.new("RGB", (340, 185), "#E2E7EC").save(photo)
    audit = out / "audit.json"
    audit.write_text(
        json.dumps(
            dict(
                version="2.0",
                signals=[dict(id="E1", test="manual")],
                inputs={str(source): {"sha256": sha(source)}},
                gaps=[],
            )
        )
    )
    (out / "checksums.json").write_text(json.dumps({"audit.json": sha(audit)}))
    ledger = out / "review.json"
    ledger.write_text(
        json.dumps(
            [
                dict(
                    id="E1",
                    status="unresolved",
                    claim="groups",
                    verification="checked",
                    alternative="shared",
                    impact="test",
                    resolution="key",
                )
            ]
        )
    )
    issues = d / "issues.json"
    call("check", out, "--init-issues", issues)
    obj = json.loads(issues.read_text())
    case = obj["issues"][0]
    case.update(
        signals=["E1"],
        location="Source table 2",
        claim="test",
        observation="The first value appears in both rows.",
        verification="Read the two original cells",
        limits="No group IDs.",
        resolution="Which sample was used?",
    )
    case["sources"]["S1"].update(record="sample", locator="B2")
    case["causes"][0].update(
        mechanism="shared", refs=["S1"], support="unknown", against="no IDs", test="acquisition"
    )
    case["decision"].update(
        headline="Two rows share one value",
        stake="independence",
        evidence="reproduced",
        alternative_checked=True,
        why="The groups may share a reference.",
        countercheck="Other values differ.",
        challenge=dict(method="manual",source="S1",locator="B2",
                       alternative="Both rows share a control",test="Compare the remaining entries",
                       expected="All values match",observed="Only one value matches",
                       disposition="inconclusive"),
    )
    issues.write_text(json.dumps(obj))
    layout = d / "layout.json"
    call("present", out, "--issues", issues, "--init-plan", layout)
    plan = json.loads(layout.read_text())
    plan.update(
        date="2026-01-02",
        title="Synthetic regression",
        scope="Illustrative file only.",
        limitations="Exercise only.",
    )
    if sys.platform=="win32":
        plan["fonts"]=["C:/Windows/Fonts/"+v+".ttf" for v in ("arial","arialbd","ariali")]
    page = plan["pages"][0]
    page["images"] = [
        dict(
            file="sample.png",
            sha256=sha(photo),
            origin="synthetic placeholder",
            caption="Test crop",
            circles=[[130, 100, 30, 22]],
        )
    ]
    page["table"] = dict(
        file=source.name,
        sheet="Sheet",
        rows=[
            ["Group", "A", "B", "C"],
            ["@A2", "@B2", "@C2", "@D2"],
            ["@A3", "@B3", "@C3", "@D3"],
        ],
        caption="Training table",
        widths=[170, 110, 110, 125],
        highlight=[[1, 1], [2, 1]],
    )

    def run(doc, folder, ok):
        layout.write_text(json.dumps(doc))
        call(
            "present",
            out,
            "--issues",
            issues,
            "--plan",
            layout,
            "--out",
            d / folder,
            ok=ok,
        )
        if not ok:
            assert not (d / folder).exists()

    run(plan, "published", True)
    with pdf.PdfDocument(d / "published/Evidence.pdf") as doc:
        assert len(doc) == 2
        data = doc[0].get_textpage().get_text_bounded()
        assert data.count("3817") == 2 and "OPEN QUESTION" in data
        assert case["resolution"] not in data
        assert case["decision"]["why"] in data and case["limits"] in data
    run(dict(plan, pages=[]), "omitted", False)
    bad = copy.deepcopy(plan)
    bad["pages"][0]["images"][0]["sha256"] = "bad"
    run(bad, "tampered", False)
    bad = copy.deepcopy(plan)
    bad["pages"][0]["table"]["rows"][1][2] = "@A200"
    run(bad, "empty", False)
    ledger.write_text(json.dumps([dict(id="E1", status="unreviewed")]))
    run(plan, "pending", False)
    run(dict(plan, pages=[]), "scope", True)
    with pdf.PdfDocument(d / "scope/Evidence.pdf") as doc:
        assert len(doc) == 1
    # Compact source-linked decisions should not edit the original ledger.
    base = ledger.read_bytes()
    case["disposition"] = "unresolved"
    issues.write_text(json.dumps(obj))
    call(
        "check",
        out,
        "--issues",
        issues,
        "--export-ledger",
        d / "expanded.json",
        "--complete",
    )
    assert ledger.read_bytes() == base
    assert (
        json.loads((d / "expanded.json").read_text())["decisions"][0]["issue_id"]
        == case["id"]
    )
    run(plan, "compact", True)
    case["disposition"] = "verified inconsistency"
    issues.write_text(json.dumps(obj))
    run(plan, "bad-disposition", False)
    case["disposition"] = "unreviewed"
    issues.write_text(json.dumps(obj))
    source.write_bytes(b"changed")
    run(dict(plan, pages=[]), "input", False)
    print(
        "PASS direct table-to-PDF, pending and omitted decisions, modified image, empty cell, changed workbook, scope-only deck"
    )
