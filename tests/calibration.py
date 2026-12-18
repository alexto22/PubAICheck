"""Independent published reference, synthetic positive and decoy safeguards. No study values."""

import sys, json, tempfile, shutil, subprocess, hashlib
from pathlib import Path
from types import SimpleNamespace
from replays import call, jsonfile, BASE, sha
import numpy as np
import openpyxl

sys.path.insert(0, str(BASE / "scripts"))
from normal_reference import draw
from seed_index import grid
from patches import check_surroundings
import cv2 as cv


def fixtures():
    # The published 5 x 5 example read down columns and hashed as signed 1e-4 units.
    # https://www.mathworks.com/help/matlab/ref/double.randn.html
    expected = "6ed83de77b52b0115a242c4149eb41b067f4b8e9d6744f7972ea36151ecbe679"
    actual = draw(5489, 25)
    assert (
        hashlib.sha256(np.rint(actual * 10000).astype("<i4").tobytes()).hexdigest()
        == expected
    )
    assert not np.allclose(actual, np.random.RandomState(5489).normal(size=25))
    assert np.allclose(draw(5489, 5100)[:25], actual)
    # Common graphics on separately generated backgrounds are a context lead even at high visual agreement.
    g = np.random.default_rng(847193)
    a, b = [g.integers(0, 7, (256, 256), dtype=np.uint8) for _ in range(2)]
    for u in (a, b):
        for i in range(7):
            cv.line(u, (10, 29 + i * 30), (238, 29 + i * 30), 200, 1)
        cv.putText(u, "units", (15, 20), cv.FONT_HERSHEY_SIMPLEX, 0.5, 220, 1)
    mask = np.ones_like(a, dtype=bool)
    assert check_surroundings(a, b, mask, mask)["shared_layout_risk"]
    assert not check_surroundings(a, a, mask, mask)["shared_layout_risk"]


def run(p):
    src = p / "sheet.xlsx"
    w = openpyxl.Workbook()
    w.remove(w.active)

    def add(name, v):
        sh = w.create_sheet(name)
        sh.append(["signal"])
        for z in v:
            sh.append([z])

    for m in range(3):
        k = [19980212, 20120229, 20230101][m]
        v = np.random.default_rng(k).normal(size=22)
        add("calendar" + str(m), (13 + 0.1 * v).round(5))
    v = draw(5489, 300)[220:264] * 0.002
    t = np.array(
        [float(format(x, ".5g")) if abs(x) < 0.001 else np.round(x, 6) for x in v]
    )
    add("mixed", t)
    add("uniform", np.random.RandomState(876).uniform(0.3, 0.75, 24).round(5))
    if shutil.which("Rscript"):
        raw = subprocess.run(
            [
                "Rscript",
                "--vanilla",
                "-e",
                'set.seed(19960229);cat(sprintf("%.6f",runif(18,10,20)))',
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        add("calendarR", np.fromstring(raw, sep=" "))
    # One planted negative-grid hit must be reported separately from production signals.
    seed = grid(SimpleNamespace(seeds=list(range(27)), standard_grid=True), 0)[0][0]
    add("planted_control", np.random.RandomState(seed).normal(size=28).round(6))
    w.save(src)
    out = p / "scan"
    call("run", src, "--out", out, "--decoys", "1")
    call("check", out)
    scr = jsonfile(out / "screening.json")
    audit = jsonfile(out / "audit.json")
    assert not [
        g for g in audit["gaps"] if "Error" in g["reason"] or "failed" in g["reason"]
    ], audit["gaps"]
    assert len(scr["decoys"]) == 1
    assert [(r["seed"], r["n"]) for r in scr["decoys"][0]["matches"]] == [(seed, 28)], (
        scr["decoys"][0]["matches"]
    )
    assert not any(h["details"].get("seed") == seed for h in audit["signals"])
    for k in ["calendar0", "calendar1", "calendar2", "uniform"] + (
        ["calendarR"] if shutil.which("Rscript") else []
    ):
        assert any(r["source"].endswith("::" + k) for r in scr["replays"]), k
    q = [r for r in scr["replays"] if r["source"].endswith("::mixed")]
    assert (
        q
        and q[0]["n"] == 44
        and q[0]["scientific_below"] == 0.001
        and q[0]["significant"] == 5
    ), [(r["location"], r.get("n")) for r in q]
    call("challenge", "recheck", out, "--out", p / "control")
    call("check", p / "control")
    assert all(
        r["status"] == "reproduced relationship" and not r["control_warning"]
        for r in jsonfile(p / "control/challenge.json")["rechecks"]
    )
    data = out / "screening.json"
    digest = out / "checksums.json"
    scr["decoys"][0]["positions"] += 1
    data.write_text(json.dumps(scr))
    old = jsonfile(digest)
    old[data.name] = sha(data)
    digest.write_text(json.dumps(old))
    call("check", out, ok=False)
    print(
        "PASS published reference sample, calendar seeds, mixed precision, isolated control and layout warnings"
    )


if __name__ == "__main__":
    fixtures()
    with tempfile.TemporaryDirectory() as d:
        run(Path(d))
