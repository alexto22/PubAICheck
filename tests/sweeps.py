"""Exercise discovery, independent cell order and withheld false-match controls."""

import sys
import tempfile
import json
from pathlib import Path
import numpy as np
import openpyxl
from replays import BASE, sha, jsonfile, call

sys.path.insert(0, str(BASE / "scripts"))
from normal_reference import draw


def main(p):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    def matrix(title, values):
        sh = wb.create_sheet(title)
        sh.append(["metric"] + ["s" + str(j) for j in range(values.shape[1])])
        for i, v in enumerate(values):
            sh.append(["id" + str(i), *v.tolist()])
        return sh

    def series(title, values):
        sh = wb.create_sheet(title)
        sh.append(["observed"])
        for item in values:
            sh.append([item])
        return sh

    v = np.random.RandomState(22).uniform(size=35).round(2)
    matrix("rows", v.reshape(7, 5))
    matrix("columns", v.reshape(7, 5, order="F"))
    matrix("hidden", v.reshape(7, 5)).sheet_state = "hidden"
    matrix("interrupt", v[:20].reshape(4, 5)).row_dimensions[4].hidden = True
    series("no_join", list(v[:8]) + [None] + list(v[8:16]))
    series("masked", v[:18]).column_dimensions["A"].hidden = True
    series("ordinary", np.random.default_rng(713449).normal(size=230))
    a = np.random.RandomState(63).normal(size=1300)[1201:1242]
    series("index", np.delete((11 + 2 * a).round(6), 6))
    b = draw(5489, 90200)[90000:]
    t = np.linspace(0, 1, len(b))
    y = (55 + 23 * t + 81 * t * t + 0.4 * b).round(7)
    series("profile", y)
    fake = y.copy()
    fake[-49:] = np.random.default_rng(912345).normal(size=49)
    series("false_end", fake)
    w = np.random.RandomState(37).normal(size=97)
    values = np.array([float(format(abs(2.0 + 1.6 * t), ".7g")) for t in w])
    series("fold", values)
    reader = p / "reader"
    reader.mkdir()
    f = reader / "test.xlsx"
    wb.save(f)
    scan = p / "scan"
    ex = p / "extra"
    call("run", reader, "--out", scan, "--mode", "quick")
    call("check", scan)
    call("sweep", scan, "--out", ex)
    call("check", ex)
    source = ex / "sweep.json"
    sig = ex / "checksums.json"
    info = jsonfile(source)
    result = {q["sheet"]: q for q in info["records"]}
    assert set(result) == {"rows", "columns", "index", "profile", "fold"}, list(result)
    assert result["rows"]["order"] == "row-major" and result["rows"]["verification"][
        "addresses"
    ][:2] == ["B2", "C2"]
    assert result["columns"]["order"] == "column-major" and result["columns"][
        "verification"
    ]["addresses"][:2] == ["B2", "B3"]
    assert result["rows"]["matched"] == result["columns"]["matched"] == 35
    assert (
        result["profile"]["kind"] == "filtered profile"
        and result["profile"]["draw_offset"] == 90000
    )
    assert "matched" not in result["profile"]
    assert (
        result["fold"]["matched"] == 97
        and result["fold"]["model"][2] == "absolute significant"
    )
    assert (
        result["index"]["matched"] == 34
        and result["index"]["prefix_check"][0]["omitted_draw"] == 1207
    )
    assert not any(r["verification"]["control_warning"] for r in result.values())
    assert info["scope"]["masked"] and info["scope"]["gaps"]
    original = f.read_bytes()
    f.write_bytes(original + b"changed")
    call("check", ex, ok=False)
    f.write_bytes(original)
    call("sweep", scan, "--out", ex, ok=False)
    keep = source.read_bytes()
    old = sig.read_bytes()
    for field, value in [
        ("order", "column-major"),
        ("draw_offset", 4),
        ("matched", 34),
    ]:
        record = jsonfile(source)
        r = next(q for q in record["records"] if q["sheet"] == "rows")
        r[field] = value
        source.write_text(json.dumps(record))
        hashes = jsonfile(sig)
        hashes[source.name] = sha(source)
        sig.write_text(json.dumps(hashes))
        call("check", ex, ok=False)
        source.write_bytes(keep)
        sig.write_bytes(old)
    call("check", ex)
    print(
        "PASS two matrix orders, visibility, gap, absolute values, filtered profile, wrong tail, original and resealed changes"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        main(Path(d))
