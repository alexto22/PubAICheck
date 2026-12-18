"""Synthetic controls for long offsets, partial streams, table gaps and explicit search budgets."""

from pathlib import Path
from replays import call, jsonfile, sha
import json, tempfile
import openpyxl
import numpy as np


def test(root):
    reader = root / "reader"
    reader.mkdir()
    workbook = openpyxl.Workbook()
    workbook.remove(workbook.active)

    def series(name, x):
        s = workbook.create_sheet(name)
        s.append(["value"])
        for val in x:
            s.append([val])

    z = np.random.RandomState(5489).random_sample(18001)
    other = np.random.default_rng(5417291)
    series("late", (-3.5 + 2.3 * z[1570:1600]).round(6))
    y = other.uniform(size=32)
    pos = np.array([1, 3, 4, 7, 10, 11, 14, 16, 20])
    draw = [812, 129, 105, 610, 799, 1598, 21, 971, 361]
    y[pos] = 0.3 + 0.4 * z[draw]
    series("fraction", y)
    series("low_precision", y.round(6))
    y[pos] = [0.3 + 0.4 * z[812]] * len(pos)
    series("replicated", y)
    y = other.normal(7, 3, size=32)
    y[pos] = np.array([6.5] * 6 + [4.11, 5.96, 7.02]) + z[draw]
    series("varied", y)
    y[pos] = np.arange(len(pos)) + 3.0 + z[draw]
    series("no_common", y)
    series("beyond_limit", z[17000:17020])
    series("anchor", np.random.RandomState(1234).normal(size=16).round(6))
    normal = np.random.RandomState(1234).normal(size=1800)
    f = (0.56 + 0.1 * normal[1500:1560]).round(6)
    f[[19, 43, 50]] += 0.19
    series("with_exceptions", f)
    x = reader / "test.xlsx"
    workbook.save(x)
    output = root / "full"
    call("run", reader, "--out", output)
    call("check", output)
    block = jsonfile(output / "screening.json")
    assert not [
        j for j in jsonfile(output / "audit.json")["gaps"] if "Error" in j["reason"]
    ]
    at = lambda name: [r for r in block["replays"] if r["source"].endswith("::" + name)]
    assert at("late")[0]["draw_offset"] == 1570 and at("late")[0]["n"] == 30
    assert not at("beyond_limit")
    a = at("with_exceptions")
    assert (
        len(a) >= 2
        and a[0]["extension"]["matched"] == 57
        and a[0]["extension"]["exception_indices"] == [19, 43, 50]
    )
    groups = jsonfile(output / "queue.json")
    assert len([g for g in groups if any(r["signal"] in g["ids"] for r in a)]) == 1
    sel = block["interspersed"]
    assert len(sel) == 2, [(r["location"], r["n"]) for r in sel]
    assert {r["source"].split("::")[-1] for r in sel} == {"fraction", "varied"}
    for r in sel:
        assert r["positions"] == pos.tolist() and r["draws"] == draw
        assert r["common_offset_matches"] == (9 if r["mechanism"] == "fixed" else 6)
    call("challenge", "recheck", output, "--out", root / "challenge")
    call("check", root / "challenge")
    replay = jsonfile(root / "challenge/challenge.json")["rechecks"]
    assert all(
        r["status"].startswith("reproduced") and not r["control_warning"]
        for r in replay
    ), [(r["location"], r["status"], r.get("reason")) for r in replay]
    assert all(
        r["primary"]["matched"] == 9 and r["source_n"] == 32 and r["unmatched"] == 23
        for r in replay
        if r["mode"] == "subset"
    )
    for flag, arg in [("--seeds", "1234"), ("--explore-offset", "0")]:
        out = root / flag[2:]
        call("run", reader, flag, arg, "--out", out)
        call("check", out)
        screen = jsonfile(out / "screening.json")
        assert not screen["interspersed"] and not any(
            r["seed"] == 5489 for r in screen["replays"]
        )
        if flag == "--explore-offset":
            assert not any(r["draw_offset"] > 0 for r in screen["replays"])
    # A recomputed file checksum cannot excuse a broken reference draw.
    b = output / "screening.json"
    c = output / "checksums.json"
    block["interspersed"][0]["draws"][1] += 1
    b.write_text(json.dumps(block))
    m = jsonfile(c)
    m[b.name] = sha(b)
    c.write_text(json.dumps(m))
    call("check", output, ok=False)
    print(
        "PASS long and nominated offsets, partial groups with exceptions, interspersed controls and explicit budgets"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as p:
        test(Path(p))
