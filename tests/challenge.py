"""Fixed synthetic challenge panel. A regression fixture, not a population benchmark."""

import json
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2 as cv
import numpy as np
from acceptance import ROOT, image


def test(root):
    f = root / "inputs"
    f.mkdir()
    out = root / "run"
    a = image(923)
    x = cv.warpAffine(a, cv.getRotationMatrix2D((315, 225), 38, 1), (640, 500))
    cases = {
        "base": a,
        "horizontal": a[:, ::-1],
        "vertical": a[::-1],
        "rotation": x,
        "crop": a[70:420, 110:520],
        "stretched": cv.resize(a, (840, 426)),
        "contrast": cv.convertScaleAbs(a, alpha=0.65, beta=23),
        "reflected_crop": x[80:385, 152:547][:, ::-1],
        "blur": cv.GaussianBlur(a, (7, 7), 1.8),
        "pseudocolour": np.dstack([a, a * 0, a * 0]),
        "recompressed": cv.imdecode(
            cv.imencode(".jpg", a, [cv.IMWRITE_JPEG_QUALITY, 42])[1],
            cv.IMREAD_GRAYSCALE,
        ),
        "shear": cv.warpAffine(
            a, np.float32([[1, 0.14, 0], [-0.09, 1, 20]]), (640, 500)
        ),
        "small_patch": a[143:238, 65:163],
        "inversion": 255 - a,
    }
    for label, val in cases.items():
        cv.imwrite(str(f / (label + ".png")), val)
    for k in range(6):
        cv.imwrite(str(f / f"control{k}.png"), image(500 + k))
    streams = []
    for seed in [0, 42, 12345]:
        for generator in [np.random.default_rng, np.random.RandomState]:
            for family in ["uniform", "normal"]:
                streams.append(getattr(generator(seed), family)(size=30)[5:])
        for method in ["random", "gauss", "normalvariate"]:
            r = random.Random(seed)
            streams.append([getattr(r, method)() for _ in range(30)][5:])
    m = np.asarray(streams).T
    np.savetxt(
        f / "streams.csv",
        m * np.linspace(-10, 12, len(streams)) + 3,
        delimiter=",",
        fmt="%.16g",
    )
    np.savetxt(
        f / "off_grid.csv",
        np.random.default_rng(188001).normal(size=(110, 20)),
        delimiter=",",
        fmt="%.12g",
    )
    subprocess.run([str(ROOT / "scripts/run"), str(f), "--out", str(out)], check=True)
    d = json.loads((out / "audit.json").read_text())
    hits = d["signals"]
    pairs = {
        tuple(sorted(Path(x).stem for x in h["locations"]))
        for h in hits
        if h["test"] in ("image registration", "identical display plane")
    }
    yes = [k for k in cases if k != "base" and tuple(sorted((k, "base"))) in pairs]
    no = [k for k in cases if k != "base" and k not in yes]
    neg = [pair for pair in pairs if any(k.startswith("control") for k in pair)]
    rng = [x for x in hits if x["test"] == "ordered RNG match"]
    print("Base pairs detected", len(yes), "of", len(cases) - 1, yes)
    print("Misses", no, "pairs involving unrelated controls", neg)
    print(
        "Seeded ordered sequences",
        len(rng),
        "of",
        len(streams),
        "with all 25 observations",
        sum(h["details"]["n"] == 25 for h in rng),
    )
    print("Limitations", d["gaps"])
    # The original whole-field checks must still succeed. The additional
    # translation pass has an explicit gallery budget, even on this fixture.
    region = d["coverage"]["vision"]["regional"]
    assert region["pairs"] <= 24 and region["skipped"] > 0
    expected = [{
        "check": "regional translation", "source": "gallery",
        "reason": f'{region["skipped"]} outside size or pair budget',
    }]
    if not shutil.which("Rscript"):
        expected.append({
            "check": "R RNG", "source": "reference streams",
            "reason": "requires Rscript and at most 128 signed 32-bit seeds",
        })
    assert sorted(d["gaps"], key=lambda x: x["check"]) == sorted(expected, key=lambda x: x["check"])
    assert not neg and len(yes) == 13
    assert len(rng) == len(streams) and all(
        "streams.csv" in h["locations"][0] and h["details"]["n"] == 25 for h in rng
    )


if __name__ == "__main__":
    if len(sys.argv) > 1:
        test(Path(sys.argv[1]))
    else:
        with tempfile.TemporaryDirectory() as t:
            test(Path(t))
