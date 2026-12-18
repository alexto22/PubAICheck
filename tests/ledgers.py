"""Both directions of the source-to-claim reconciliation on generated fixtures."""

from pathlib import Path
import tempfile, json, sys
import numpy as np
import openpyxl
from replays import BASE, call, jsonfile

sys.path.insert(0, str(BASE / "scripts"))
from agreement import relation


def test(d):
    x = d / "source.xlsx"
    w = openpyxl.Workbook()
    w.active.title = "unordered"
    s = w.active
    s.append(["record ID", "Group", "Value", "Reported group", "n", "mean"])
    ids = list(range(35))
    ids[6], ids[7] = ids[7], ids[6]
    for j, m in enumerate(ids):
        row = ["left", 0.5 + j % 3] if j < 18 else ["right", 9.5]
        s.append(
            [m, *row] + ([["left", 17, 9.5], ["right", 18, 1.5]][j] if j < 2 else [])
        )
    s = w.create_sheet("other")
    s.append(["Group", "Value", "Reported group", "mean", "SD", "SEM"])
    s.append(["A", 2, "A", 3, 1.414, 1])
    s.append(["A", 4, "B", 6, 1.414, 1])
    s.append(["B", 5])
    s.append(["B", 7])
    v = np.random.default_rng(99014).normal(size=100)
    s = w.create_sheet("source")
    s.append(["X"])
    for u in v:
        s.append([u])
    s = w.create_sheet("numbers")
    s.append(["test", "noise"])
    for j in range(20):
        s.append([1 + j % 2, 2 + j % 2])
    s = w.create_sheet("volumes")
    s.append(["test", "noise"])
    for i in range(30):
        s.append([0.7 + i / 99, 4 + i / 80])
    s.append([])
    for u in v[-30:]:
        s.append([u, u])
    s = w.create_sheet("labels")
    s.append(["A", "B", "C"])
    for row in zip([1, 2, 10, 11], [3, 5, 6, 4], [2, 1, 9, 10]):
        s.append(row)
    s.column_dimensions["C"].hidden = True
    w.save(x)
    call("run", x, "--seeds", "33", "--out", d / "scan")
    call("check", d / "scan")
    section = jsonfile(d / "scan/screening.json")["agreement"]
    counts = [r for r in section["checks"] if r["method"] == "count and repeated tail"]
    assert (
        len(counts) == 1
        and counts[0]["intervening_blank_or_nonnumeric_rows"] == 1
        and counts[0]["shared_tail"] == 30
        and counts[0]["count"]["total"] == 30
    )
    assert len(section["order_context"]) == 1 and section["order_context"][0][
        "transitions"
    ][0]["cells"].endswith("A8:A9")
    explicit = [r for r in section["checks"] if r["method"] == "named group summaries"]
    assert (
        len(explicit) == 2
        and explicit[0]["alternate_order_only"]
        and explicit[0]["compatible_order"] == ["right", "left"]
    )
    assert (
        not explicit[0]["consistent"]
        and explicit[1]["consistent"]
        and "signal" not in explicit[1]
    )
    assert not relation(
        {"a": {"mean": "1"}, "b": {"mean": "1"}},
        {"a": {"mean": 1.2}, "b": {"mean": 1.1}},
    )["unique"]
    fig = d / "article.txt"
    fig.write_text(
        "Synthetic A 4.50 and B 6.00. Two biological units, each measured twice. U U V V."
    )
    groups = [
        dict(label=k, printed=dict(n=2, mean=v)) for k, v in zip("AB", ["4.50", "6.00"])
    ]
    meas = [
        dict(
            id="group" + k,
            file="workbook",
            sheet="labels",
            cells=f"{k}2:{k}5",
            heading_cell=k + "1",
            heading_text=k,
            label=k,
            reported_independent_n=2,
            reported_repeats=2,
            unit_ids=["U", "U", "V", "V"],
            id_evidence="IDs in synthetic article",
        )
        for k in "AB"
    ]
    record = dict(
        figure="fig",
        location="Example",
        quantity="example measurement",
        units="units",
        transcription="Printed text",
        summary_unit="unit_mean",
        unit_evidence="Labelled IDs",
        groups=groups,
        series=meas,
    )
    plan = d / "mapping-plan.json"

    def execute(tag, ok):
        plan.write_text(json.dumps(dict(panels=[record])))
        call(
            "map-groups",
            plan,
            "--file",
            "workbook=" + str(x),
            "--file",
            "fig=" + str(fig),
            "--out",
            d / tag,
            ok=ok,
        )

    execute("mapped", True)
    call("check", d / "mapped")
    res = jsonfile(d / "mapped/mapping.json")["panels"][0]
    assert (
        res["alternate_order_only"]
        and res["compatible_order"] == ["B", "A"]
        and not res["denominator_checks"]
    )
    assert (
        res["observed"]["A"]["n"] == 2
        and res["summaries"]["A"]["row_statistics"]["n"] == 4
    )
    assert np.isclose(res["observed"]["A"]["sem"], 4.5)
    meas[0]["reported_repeats"] = 3
    execute("uneven", True)
    assert (
        len(jsonfile(d / "uneven/mapping.json")["panels"][0]["denominator_checks"]) == 2
    )
    call("check", d / "mapped", ok=False)
    meas[0]["cells"] = "C2:C5"
    execute("hidden", False)
    meas[0]["cells"] = "A2:A5"
    meas[0].pop("unit_ids")
    execute("nomap", False)
    print(
        "PASS agreement, contradictions, ambiguous labels, nested units, count boundaries, hidden columns and tamper tests"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        test(Path(temp))
