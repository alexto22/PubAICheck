"""Synthetic regression for the handoff from a broad screen to an evidence review."""

import hashlib
import json
import sys
import subprocess
import tempfile
from copy import deepcopy
from pathlib import Path

root = Path(__file__).resolve().parents[1]


def run(k, *args, ok=True):
    p = subprocess.run([sys.executable,"-B",root / "scripts" / ({"check":"verify","review-batch":"collection"}.get(k,k)+".py"), *args], capture_output=True, text=True)
    assert (p.returncode == 0) == ok, (k, p.stdout, p.stderr)
    return p.stdout


def read(p):
    return json.loads(p.read_text())


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


with tempfile.TemporaryDirectory() as td:
    t = Path(td)
    plan = t / "plan.json"
    b = t / "batch"
    f = t / "source.csv"
    f.write_text("time,value\n4,20\n")
    plan.write_text(
        json.dumps(
            dict(
                studies=[
                    dict(
                        id=k,
                        title="Mock <script> " + k,
                        record="local",
                        availability="Included" if fs else "Metadata only",
                        files=fs,
                        mode="quick",
                    )
                    for k, fs in [("A", [f.name]), ("B", [])]
                ]
            )
        )
    )
    run("batch", plan, "--out", b)
    cases = t / "cases.json"
    e = t / "old record.txt"
    e.write_text("retained bytes")
    run("check", b / "A", "--init-issues", cases)
    obj = read(cases)
    item = obj["issues"][0]
    item.update(
        claim="sample size",
        location="trial 2",
        observation="Eight records",
        verification="Independent count",
        limits="Possible replacement",
        resolution="Dated sample log",
    )
    item["sources"]["S1"].update(
        record="local", locator="panel 2", local=e.name, sha256=digest(e)
    )
    item["causes"][0].update(
        mechanism="Outdated plot",
        support="Older PDF",
        against="No original records",
        test="Recalculate",
        state="plausible",
        refs=["S1"],
    )
    for k in ["fabrication", "falsification"]:
        item[k].update(
            state="no evidence identified", basis="Insufficient evidence", refs=["S1"]
        )
    item["decision"].update(
        evidence="reproduced",
        stake="result",
        compatibility="conflict",
        alternative_checked=True,
        why="Endpoint changes",
        countercheck="Recomputed using earlier records",
        challenge=dict(method="manual",source="S1",locator="panel 2",
                       alternative="The figure uses the earlier cohort",
                       test="Counted records in the archived panel",
                       expected="Six records in the plot",observed="Eight records in the plot",
                       disposition="contradicted"),
        headline="Manual <img> concern",
    )

    def save():
        cases.write_text(json.dumps(obj))

    save()

    def collect(path, *extra, ok=True):
        return run(
            "review-batch",
            b,
            "--plan",
            plan,
            "--out",
            t / path,
            "--issues",
            "A=" + str(cases),
            *extra,
            ok=ok,
        )

    run("check", b / "A", "--issues", cases, "--complete", ok=False)
    run("check", b / "A", "--issues", cases, "--reader", t / "reader.md")
    assert "Manual <img>" not in (t / "reader.md").read_text()
    x = json.loads(collect("pending"))
    assert (
        x["manual_pending"] == 1
        and x["findings"] == 0
        and x["unavailable"] == 1
        and x["screened"] == 1
    )
    item["disposition"] = "verified inconsistency"
    save()
    run("check", t / "pending", ok=False)
    run("check", b / "A", "--issues", cases, "--complete")
    question = deepcopy(item)
    question["id"] = "Q"
    question["decision"].update(compatibility="uncertain", headline="Conditional only")
    question["decision"]["challenge"].update(disposition="inconclusive",observed="The archived panel is ambiguous")
    question["disposition"] = "unresolved"
    obj["issues"].append(question)
    minor = deepcopy(item)
    minor["id"] = "R"
    minor["decision"].update(stake="display", headline="Label typo")
    obj["issues"].append(minor)
    save()
    totals = json.loads(collect("first"))
    assert (
        totals["findings"] == 1 and totals["questions"] == 1 and totals["pending"] == 0
    )
    html = (t / "first/index.html").read_text()
    assert item["resolution"] not in html
    assert item["resolution"] in (t / "first/collection.json").read_text()
    assert (
        "Label typo" not in html
        and "Manual &lt;img&gt;" in html
        and "Mock &lt;script&gt;" in html
        and "Conditional only" in html
    )
    collect("first", ok=False)
    collect("second", "--complete", ok=False)
    collect("bad", "--issues", "C=" + str(cases), ok=False)
    collect("bad", "--issues", "A=" + str(cases), ok=False)
    run("check", t / "first")
    e.write_text("changed")
    run("check", t / "first", ok=False)
    run("check", b / "A", "--issues", cases, ok=False)
    e.write_text("retained bytes")
    run("check", t / "first")
    inv = b / "inventory.json"
    old = inv.read_text()
    v = read(inv)
    v["studies"].pop()
    inv.write_text(json.dumps(v))
    collect("missing", ok=False)
    inv.write_text(old)
    f.write_text("changed input")
    run("check", t / "first", ok=False)
    f.write_text("time,value\n4,20\n")
    (b / "A").rename(t / "saved")
    collect("gone", ok=False)
    assert not (b / "A").exists()
    print(
        "PASS manual review gate, pinned external sources, partial coverage, excluded corrections, decision drift, tampered inventory, missing scans and escaping"
    )
