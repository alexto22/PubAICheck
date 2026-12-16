"""Synthetic regression for conditional follow-up and rate arithmetic."""

import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as d:
    p = Path(d)

    def run(obj, folder, ok=True):
        source = p / "check.json"
        source.write_text(
            json.dumps(dict(source="training", assumptions="single cohort", **obj))
        )
        r = subprocess.run(
            [ROOT / "scripts/reconcile", source, "--out", p / folder],
            text=True,
            capture_output=True,
        )
        assert (r.returncode == 0) == ok, r.stderr
        if ok:
            return json.loads((p / folder / "reconciliation.json").read_text())[
                "result"
            ]


    base = dict(ref="synthetic A", test="t", stat="2.10", df=[10], tail="two",
                adjustment="none", op="<", p="0.05")
    changes = [{}, dict(tail="upper"), dict(op="=", p=".062"),
               dict(op="=", p=".12"), dict(adjustment="Holm"), dict(tail="unknown"),
               dict(df=[10.5]), dict(test="F", stat="4.00", df=[2,30], tail="upper"),
               dict(test="chi2", stat="5.991", df=[2], tail="upper", op="=", p=".050"),
               dict(test="pearson", stat=".500", df=[10], op="=", p=".098"),
               dict(test="z", stat="-1.96", df=[], tail="lower", op="=", p=".025"),
               dict(test="z", stat="1.96", df=[], op=">="), dict(stat="0.00", op="=", p="1.00"),
               dict(stat="2.10", op="=", p="0.05"), dict(test="spearman")]
    cases = [dict(base, **v) for v in changes]
    rows = run(dict(kind="reporting", alpha=.05, rows=cases), "report")["rows"]
    assert [r["status"] for r in rows] == [
        "mismatch", "compatible", "compatible", "mismatch", "unchecked", "unchecked",
        "unchecked", "compatible", "compatible", "compatible", "compatible",
        "compatible", "compatible", "mismatch", "unchecked"]
    assert [i for i, r in enumerate(rows) if r.get("decision_reversal")] == [0]
    assert abs(rows[0]["p_at_printed_stat"] - .06207724) < 1e-8
    assert abs(rows[7]["p_at_printed_stat"] - .02884462) < 1e-8
    print("PASS 15 synthetic reporting cases including rounding, tails and skipped tests")

    ev = [
        dict(time=t, event=e, ref="r" + str(i), subject=str(i))
        for i, (t, e) in enumerate([(1, 1), (4, 0), (4, 1), (5, 0)])
    ]
    group = dict(
        group="A",
        cohort_assumption="shared by design",
        events=ev,
        visits=[
            dict(time=4, count=3, ref="v1"),
            dict(time=5, count=3, ref="v2"),
            dict(time=6, count=1, ref="v3", subjects=["3"]),
        ],
        curve_checks=[dict(time=5, observed_percent=50, tolerance_pp=0, ref="y5")],
    )
    p1 = dict(kind="followup", visit_shifts=[0, -1], groups=[group])
    c = run(p1, "cohort")["groups"][0]
    assert [k["survival_percent"] for k in c["life_table"]] == [75.0, 50.0, 50.0]
    assert (
        c["visits"][0]["excess_over_followup"] == 0
        and c["visits"][0]["maximum_strictly_later"] == 1
    )
    assert (
        c["visits"][2]["excess_over_followup"] == 2
        and c["visits"][2]["excess_even_if_censored_retained"] == 1
    )
    assert c["visits"][3]["excess_over_followup"] == 0
    assert (
        c["visits"][4]["known_subject_conflicts"] == ["3"]
        and c["curve_checks"][0]["compatible"]
    )
    run(dict(p1, visit_shifts=[-1]), "missing", False)
    group["events"][2]["subject"] = "1"
    run(p1, "duplicate", False)
    args = dict(
        kind="rates",
        scales=[10, 100],
        rates=[
            dict(
                period=t,
                group=g,
                count=x,
                count_ref="x",
                denominator=den,
                denominator_abs_error=0.1,
                denominator_ref="d",
                displayed=disp,
                display_abs_error=0.1,
                display_ref="y",
            )
            for t in ("a", "b")
            for g, x, den, disp in [("Red", 8, 100, 4), ("Blue", 3, 200, 3)]
        ],
    )
    assert [k["compatible"] for k in run(args, "rates")["scenarios"]] == [0, 0, 0, 4]
    run(dict(args, rates=args["rates"][1:]), "rates2", False)
    args["rates"][0]["denominator_abs_error"] = 110
    run(args, "invalid", False)
    print(
        "PASS ties and censoring, time shifts, known IDs, conditional counts, uncertainty bounds, group mapping and incomplete cases"
    )
