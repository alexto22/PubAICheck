"""Prove that identical arithmetic can be routed differently by claim and evidence."""

import sys
import hashlib
import json
import subprocess
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def test(root):
    out = root / "run"
    out.mkdir()
    issues = root / "issues.json"
    cases = [
        (
            "Only the axis text is wrong",
            "display",
            "conflict",
            "reproduced",
            "informational",
        ),
        (
            "The reported dose crosses a threshold",
            "interpretation",
            "conflict",
            "reproduced",
            "verified inconsistency",
        ),
        (
            "Values converted from seconds to minutes",
            "result",
            "compatible",
            "corroborated",
            "explained",
        ),
        (
            "It may be a shared baseline",
            "independence",
            "uncertain",
            "reproduced",
            "unresolved",
        ),
        ("Unverified resemblance", "source", "conflict", "lead", "unreviewed"),
        (
            "Replayed comparison pending review",
            "result",
            "conflict",
            "reproduced",
            "unreviewed",
        ),
        (
            "A disclosed simulation reproduces",
            "source",
            "compatible",
            "reproduced",
            "explained",
        ),
        (
            "The exported records disagree",
            "source",
            "conflict",
            "reproduced",
            "strong unexplained relationship",
        ),
    ]
    ids = ["E" + str(i) for i in range(len(cases))]
    signals = [dict(id=e, test="fixture") for e in ids]
    audit = out / "audit.json"
    audit.write_text(
        json.dumps(
            dict(
                version="2.0",
                inputs={},
                args={"demo": True},
                gaps=[dict(check="Example", reason="test limitation")],
                signals=signals,
            )
        )
    )
    (out / "checksums.json").write_text(
        json.dumps({"audit.json": hashlib.sha256(audit.read_bytes()).hexdigest()})
    )
    ledger = [
        dict(
            id=e,
            status=c[-1],
            claim="fixture",
            verification="replay",
            alternative="conversion",
            impact="checked",
            resolution="reconcile",
        )
        for c, e in zip(cases, ids)
    ]
    (out / "review.json").write_text(json.dumps(ledger))

    def run(*args, ok=True):
        r = subprocess.run(
            [sys.executable, "-B", ROOT / "scripts/verify.py", out, *args], text=True, capture_output=True
        )
        assert (r.returncode == 0) == ok, (r.stderr, r.stdout)
        return json.loads(r.stdout)

    run("--init-issues", issues)
    obj = json.loads(issues.read_text())
    assert obj["version"] == 2
    prototype = obj["issues"].pop()
    for e, (name, stake, compat, level, status) in zip(ids, cases):
        item = deepcopy(prototype)
        item.update(
            id="I" + e,
            signals=[e],
            location="sheet 1",
            claim="fixture",
            observation="Two reported dose values differ",
            verification="second calculation",
            limits="scope",
            resolution="original record",
        )
        item["sources"]["S1"].update(record="fixture", locator="A2")
        item["causes"][0].update(
            mechanism="conversion",
            state="demonstrated" if compat == "compatible" else "plausible",
            refs=["S1"],
            support="units",
            against="timing",
            test="rerun",
            reproduction="checked units",
        )
        item["decision"].update(
            headline=name,
            stake=stake,
            evidence=level,
            compatibility=compat,
            alternative_checked=level != "lead",
            why="direction of change",
            countercheck="Converted the dose and compared both entries.",
            challenge=dict(source="S1", locator="A2", method="manual",
                           alternative="A unit conversion accounts for the difference.",
                           test="Converted the recorded milligrams to micrograms.",
                           expected="The values agree after conversion",
                           observed={"compatible":"The two converted values agree",
                                     "uncertain":"The second unit is missing",
                                     "conflict":"A twofold difference remains"}[compat],
                           disposition={"compatible":"supported","uncertain":"inconclusive",
                                        "conflict":"contradicted"}[compat]) if level!="lead" else None,
        )
        for kind in ("fabrication", "falsification"):
            item[kind].update(
                state="no evidence identified", basis="insufficient records"
            )
        obj["issues"].append(item)
    issues.write_text(json.dumps(obj))
    brief = root / "brief.md"
    reader = root / "reader.md"
    out1 = run("--issues", issues, "--brief", brief, "--reader", reader)
    assert (
        "Synthetic demonstration" in reader.read_text()
        and "Synthetic demonstration" in brief.read_text()
    )
    assert "original record" not in reader.read_text()
    assert "original record" in brief.read_text()
    assert "1 coverage limitation." in reader.read_text()
    assert out1["report_sections"] == {
        "Main finding": 3,
        "Correction note": 1,
        "Clarification": 1,
        "Explained": 2,
        "Internal follow-up": 1,
    }
    for i, c in enumerate(cases):
        assert (c[0] in reader.read_text()) == (i in (1, 3, 7)), c[0]
        assert c[0] in brief.read_text()
    run("--issues", issues, "--complete", ok=False)
    run("--issues", issues, "--reader", reader, ok=False)
    run("--issues", issues, "--reader", out / "bad.md", ok=False)
    for i in [0, 2, 3, 4, 6]:
        reject = deepcopy(obj)
        reject["issues"][i]["fabrication"].update(
            state="evidence for review", refs=["S1"]
        )
        issues.write_text(json.dumps(reject))
        run("--issues", issues, ok=False)
    reject = deepcopy(obj)
    reject["issues"][2]["causes"][0]["state"] = "plausible"
    issues.write_text(json.dumps(reject))
    run("--issues", issues, ok=False)
    issues.write_text(json.dumps(dict(obj, version=1)))
    run("--issues", issues, ok=False)
    print(
        "PASS display vs dose, plausible vs explained, shared baseline, simulation, unresolved replay, reader separation and review rejection checks"
    )


if __name__ == "__main__":
    with TemporaryDirectory() as p:
        test(Path(p))
