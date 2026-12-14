"""Exercise genuine mixed channels, known blanks, review and invalidation paths."""

import json
import subprocess
import tempfile
from pathlib import Path

import cv2 as cv
import numpy as np
from acceptance import ROOT, image


def test(root):
    p = root / "media"
    p.mkdir()
    out = root / "out"
    x = image(616)
    y = image(572)
    z = image(990)
    blank = np.zeros_like(x)
    cv.imwrite(str(p / "one.png"), np.dstack((blank, y, x)))
    cv.imwrite(str(p / "two.png"), np.dstack((z, x, blank)))
    cv.imwrite(str(p / "blank.png"), blank)
    (p / "table.csv").write_text(
        "A,B\n" + "".join(f"{i + 0.120543},{i + 0.120543}\n" for i in range(15))
    )

    def cmd(tool, *args):
        r = subprocess.run(
            [str(ROOT / "scripts" / tool), *map(str, args)],
            text=True,
            capture_output=True,
        )
        return r

    assert cmd("run", p, "--out", p / "inside").returncode != 0
    r = cmd("run", p, "--channels", "--out", out)
    if r.returncode:
        raise ValueError(r.stderr)
    d = json.loads((out / "audit.json").read_text())
    review = out / "review.json"
    old = review.read_text()
    row = json.loads(old)

    def ok(*args):
        return cmd("check", out, *args).returncode == 0

    tests = {
        "refuse nested outputs": not (p / "inside").exists(),
        "channels": any(
            h["test"] == "identical display plane"
            and "channel R" in str(h["locations"])
            and "channel G" in str(h["locations"])
            for h in d["signals"]
        ),
        "empty field": any("constant preview" in g["reason"] for g in d["gaps"]),
        "sealed run": ok(),
        "reject pending": not ok("--complete"),
    }
    review.write_text("[]")
    tests["reject missing rows"] = not ok()
    for entry in row:
        entry.update(
            status="explained",
            claim="Synthetic",
            verification="Known fixture",
            alternative="Simulation",
            impact="None",
            resolution="Archive",
        )
    review.write_text(json.dumps(row))
    tests["complete accepted"] = ok("--complete")
    manifest = out / "summary.md"
    orig = manifest.read_bytes()
    manifest.write_bytes(orig + b"changed")
    tests["detect report mutation"] = not ok()
    manifest.write_bytes(orig)
    (p / "table.csv").write_text("altered")
    tests["detect input mutation"] = not ok()
    for label, v in tests.items():
        print("PASS" if v else "FAIL", label)
    print(sum(tests.values()), "/", len(tests))
    if not all(tests.values()):
        print(cmd("check", out).stdout)
        raise SystemExit(1)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        test(Path(t))
