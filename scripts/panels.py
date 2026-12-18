"""Compare declared panel boxes in one or more figures. Never infer group identities."""

import argparse
import json
import os
import re
from itertools import combinations
from pathlib import Path

from compare import build, load, solutions
from read_series import require, sha


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", type=Path)
    p.add_argument("--file", action="append", required=True, metavar="ALIAS=FILE")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--exhibits", type=int, default=20)
    a = p.parse_args()
    os.umask(0o077)
    try:
        require(
            not a.out.exists() and not a.out.is_symlink(),
            "Choose a new output directory",
        )
        require(1 <= a.exhibits <= 50, "Keep between 1 and 50 exhibits")
        sources = {}
        for v in a.file:
            name, file = v.split("=", 1)
            require(name and name not in sources, "Duplicate or blank alias")
            sources[name] = Path(file)
        plan = json.loads(a.plan.read_text())
        rows = plan["panels"]
        require(2 <= len(rows) <= 32, "Specify 2 to 32 panels")
        require(
            set(sources) == {r["file"] for r in rows},
            "Provide the exact file aliases in the plan",
        )
        panels = {}
        pixels = 0
        for r in rows:
            k = r["id"]
            require(
                re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,31}", k) and k not in panels,
                "Short unique panel IDs needed",
            )
            require(
                isinstance(r["label"], str) and r["label"].strip(),
                "Identify each panel with its location and condition",
            )
            obj = load(sources[r["file"]], r.get("box"), r.get("page", 1))
            pixels += obj[0].width * obj[0].height
            require(
                pixels <= 30000000,
                "Over 30 MP total. Use smaller panels or separate batches.",
            )
            panels[k] = obj
        manifest = {k: v[2] for k, v in panels.items()}
        names = {r["id"]: r for r in rows}
        for k, v in manifest.items():
            v["panel_label"] = names[k]["label"]
            v["shared_control"] = names[k].get("shared_control", "")
            v["channel"] = names[k].get("channel", "")
        expected = len(rows) * (len(rows) - 1) // 2
        a.out.mkdir(parents=True)
        results = []
        kept = 0
        for i, (ka, kb) in enumerate(combinations(panels, 2), 1):
            x = panels[ka]
            y = panels[kb]
            skip = (
                x[2]["sha256"] == y[2]["sha256"]
                and x[2]["frame_or_page"] == y[2]["frame_or_page"]
                and x[2]["box"] == y[2]["box"]
            )
            if skip:
                results.append(
                    dict(a=ka, b=kb, result="same file content and box", parts=0)
                )
                continue
            matches = solutions(x[1], y[1])
            same = x[1].shape == y[1].shape and (x[1] == y[1]).all()
            if not (matches or same):
                results.append(
                    dict(a=ka, b=kb, result="no eligible alignment recovered", parts=0)
                )
                continue
            dest = a.out / f"pair-{i:03d}"
            if kept < a.exhibits:
                build(x, y, dest, matches)
                d = json.loads((dest / "comparison.json").read_text())
                results.append(
                    dict(
                        a=ka,
                        b=kb,
                        result=d["result"],
                        shared_layout_risk=bool(matches)
                        and all(o[1].get("shared_layout_risk", False) for o in matches),
                        parts=d["alignment_count"],
                        folder=dest.name,
                    )
                )
                kept += 1
            else:
                results.append(
                    dict(
                        a=ka,
                        b=kb,
                        result="candidate without exhibit, rerun individually",
                        parts=len(matches),
                        shared_layout_risk=all(
                            o[1].get("shared_layout_risk", False) for o in matches
                        ),
                    )
                )
        require(
            all(sha(sources[r["file"]]) == manifest[r["id"]]["sha256"] for r in rows),
            "Input changed during analysis, discard run",
        )
        for pair in results:
            left, right = (manifest[pair[key]] for key in ("a", "b"))
            pair["labels"] = [left["panel_label"], right["panel_label"]]
            pair["channels"] = [left["channel"], right["channel"]]
            pair["declared_shared"] = bool(
                left["shared_control"]
                and left["shared_control"] == right["shared_control"]
            )
            pair["review"] = (
                "Check declared shared controls, channels and field identity."
                if pair["declared_shared"]
                else "Confirm labels, channels, planned overlaps and whether the acquisitions should differ."
            )
            if pair.get("shared_layout_risk"):
                pair["review"] += (
                    " Check common labels and scale bars. Flat regions give little support."
                )
        record = dict(
            plan=plan,
            script_sha256=sha(Path(__file__)),
            sources=manifest,
            possible=expected,
            examined=len(results),
            pairs=results,
            exhibits=kept,
            limitations="Manually selected boxes. Similarities include axes, acquisition overlap and shared controls. An unsuccessful alignment does not establish independence.",
        )
        (a.out / "panels.json").write_text(
            json.dumps(record, indent=2, allow_nan=False) + "\n"
        )
        (a.out / "checksums.json").write_text(
            json.dumps(
                {
                    str(f.relative_to(a.out)): sha(f)
                    for f in a.out.rglob("*")
                    if f.is_file()
                },
                indent=2,
            )
        )
        print(
            f"{len(results)} pair records, {kept} exhibits. Check panels.json for exclusions and caps."
        )
    except (OSError, ValueError, KeyError, TypeError, IndexError) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
