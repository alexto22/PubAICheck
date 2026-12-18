"""Compare named printed groups with measured public ranges. Never infer a replicate ID."""

import argparse
from collections import defaultdict
import json
import math
import os
from pathlib import Path
from datetime import datetime, timezone
from openpyxl import load_workbook
from openpyxl.utils import coordinate_to_tuple

from read_series import read, sha, require, visible
from challenge import permitted
from verify import seal
from agreement import relation, statistic


def header(path, spec):
    """Read an optional original Excel group header and preserve the exact spelling."""
    tag = spec.get("heading_cell")
    if not tag:
        return None
    require(
        path.suffix.lower() in (".xlsx", ".xlsm"), "Header anchors require a worksheet"
    )
    book = load_workbook(path, data_only=True, read_only=True, keep_links=False)
    try:
        sh = book[spec["sheet"]]
        rc = coordinate_to_tuple(tag)
        visible(path, sh, {rc})
        val = sh.cell(*rc).value
        require(isinstance(val, str) and val.strip(), "No public text header at " + tag)
        require(val == spec["heading_text"], "Source header differs at " + tag)
        return dict(cell=tag, text=val)
    finally:
        book.close()


def calibrated(panel, item):
    given = dict(item["printed"])
    if "mean_pixel" in item:
        require("mean" not in given, "Choose a decimal or pixel interval for the mean")
        mapping = panel["linear_axis"]
        unit1, unit2 = map(float, mapping["values"])
        px1, px2 = map(float, mapping["pixels"])
        y = float(item["mean_pixel"])
        error = float(mapping["uncertainty_px"])
        require(
            all(math.isfinite(z) for z in [unit1, unit2, px1, px2, y, error])
            and abs(px2 - px1) > 2 * error > 0
            and unit2 != unit1,
            "Invalid axis calibration",
        )
        require(
            mapping["render"].strip()
            and min(px1, px2) - error <= y <= max(px1, px2) + error,
            "Describe the exact rendering and use points within the axis",
        )
        v = sorted(
            unit1 + (t - px1) * (unit2 - unit1) / (px2 - px1)
            for t in [y - error, y + error]
        )
        given["mean"] = dict(low=v[0], high=v[1])
    return given


def compare(panel, files, original):
    require(
        panel["figure"] in files
        and all(
            panel[x].strip()
            for x in ["location", "units", "quantity", "transcription", "unit_evidence"]
        ),
        "Record published location, units, quantity, transcription and unit evidence",
    )
    printed = panel["groups"]
    source = panel["series"]
    require(
        1 <= len(printed) == len(source) <= 48,
        "Supply 1–48 labelled groups on each side",
    )
    require(
        len({d["label"] for d in printed})
        == len(printed)
        == len({s["label"] for s in source}),
        "Each group label must be distinct",
    )
    require(
        all(
            isinstance(s["label"], str) and s["label"].strip() for s in printed + source
        ),
        "Blank label",
    )
    given = {d["label"]: calibrated(panel, d) for d in printed}
    stats = {}
    refs = {}
    disagreements = []
    unit = panel["summary_unit"]
    require(unit in ("row", "unit_mean"), "Choose row or unit_mean summary")
    used = set()
    for spec in source:
        key = spec["label"]
        run = original[spec["id"]]
        x = [c["value"] for c in run["cells"]]
        digest = sha(files[spec["file"]])
        coords = {(digest, spec.get("sheet", ""), c["address"]) for c in run["cells"]}
        require(
            not coords.intersection(used) or panel.get("sharing_reason", "").strip(),
            "Reused group cells need a sharing reason",
        )
        used.update(coords)
        rep = spec.get("unit_ids")
        item = dict(
            source=spec["id"],
            row_statistics=statistic(x),
            heading=header(files[spec["file"]], spec),
        )
        n = spec.get("reported_independent_n")
        technical = spec.get("reported_repeats")
        if n is not None:
            require(
                type(n) is int and n > 0, "Use a positive integer for independent n"
            )
        if technical is not None:
            require(
                n and type(technical) is int and technical > 0,
                "Provide independent n and positive repeat count",
            )
            if n * technical != len(x):
                disagreements.append(
                    dict(
                        group=key,
                        expected_rows_if_complete=n * technical,
                        observed_rows=len(x),
                    )
                )
        if rep is not None:
            require(
                len(rep) == len(x)
                and all(isinstance(k, str) and k.strip() for k in rep)
                and spec.get("id_evidence", "").strip(),
                "Provide one documented ID per observation and an evidence reference",
            )
            d = defaultdict(list)
            for k, j in zip(rep, x):
                d[k].append(j)
            m = {k: math.fsum(y) / len(y) for k, y in d.items()}
            item.update(
                unit_means=m,
                unit_statistics=statistic(list(m.values())),
                rows_per_unit={k: len(y) for k, y in d.items()},
            )
            if n is not None and n != len(m):
                disagreements.append(
                    dict(group=key, reported_independent_n=n, observed_units=len(m))
                )
            if technical and any(len(y) != technical for y in d.values()):
                disagreements.append(
                    dict(
                        group=key,
                        reported_repeats=technical,
                        rows_per_unit=item["rows_per_unit"],
                    )
                )
        else:
            require(
                unit == "row", "Cannot collapse observations without source-linked IDs"
            )
            item["unit_statistics"] = None
        refs[key] = item
        stats[key] = item["row_statistics" if unit == "row" else "unit_statistics"]
    result = relation(given, stats)
    result.update(
        location=panel["location"],
        quantity=panel["quantity"],
        units=panel["units"],
        printed_order=list(given),
        source_order=list(stats),
        summaries=refs,
        summary_unit=unit,
        observed=stats,
        reported=given,
        denominator_checks=disagreements,
        missing_unit_map=[k for k, v in refs.items() if not v["unit_statistics"]],
        caution="Reviewer-supplied labels, mapping and tolerances. Verify the legend, bar order, units and any exclusions. Rows alone do not identify biological n.",
    )
    return result


def run(plan, files):
    items = plan["panels"]
    require(1 <= len(items) <= 50, "Supply 1–50 panels")
    specs = [s for item in items for s in item["series"]]
    src = {s["file"] for s in specs}
    require(
        set(files) == src | {i["figure"] for i in items},
        "Use only referenced source and figure aliases",
    )
    require(
        all(
            set(s)
            <= set(
                "file id sheet cells label heading_cell heading_text unit_ids id_evidence reported_independent_n reported_repeats".split()
            )
            for s in specs
        ),
        "Unexpected series fields",
    )
    simple = [
        {k: v for k, v in s.items() if k in ("id", "file", "sheet", "cells", "label")}
        for s in specs
    ]
    data = read({k: v for k, v in files.items() if k in src}, simple)
    return [compare(item, files, data) for item in items], data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", type=Path)
    p.add_argument("--file", action="append", required=True, metavar="ALIAS=PATH")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    try:
        os.umask(0o077)
        require(
            not a.out.exists() and not a.out.is_symlink(), "Use a new output directory"
        )
        files = {}
        for pair in a.file:
            name, value = pair.split("=", 1)
            require(name.strip() and name not in files, "Duplicate or empty file alias")
            files[name] = permitted(value)
        plan = permitted(a.plan)
        before = {str(v): sha(v) for v in [plan, *files.values()]}
        note = json.loads(plan.read_text())
        panels, data = run(note, files)
        require(
            before == {str(v): sha(v) for v in [plan, *files.values()]},
            "Sources changed during comparison",
        )
        record = dict(
            kind="mapping",
            inputs=before,
            aliases={k: str(v) for k, v in files.items()},
            plan=note,
            panels=panels,
            cells=data,
            utc=datetime.now(timezone.utc).isoformat(),
            script_sha256=sha(Path(__file__)),
        )
        a.out.mkdir(parents=True)
        (a.out / "mapping.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        )
        seal(a.out)
        for r in panels:
            print(
                r["location"],
                (
                    "Named groups fit."
                    if r["consistent"]
                    else "A unique alternative order fits."
                    if r["alternate_order_only"]
                    else "Named groups do not all fit. Review assignments."
                ),
                len(r["denominator_checks"]),
                "denominator differences.",
                len(r["missing_unit_map"]),
                "groups without documented replicate IDs.",
            )
    except (
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        OSError,
        IndexError,
        ArithmeticError,
    ) as err:
        p.error(str(err))


if __name__ == "__main__":
    main()
