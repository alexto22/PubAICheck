"""Independent image controls and an end-to-end check of original coordinates."""

import json
import subprocess
import tempfile
from pathlib import Path

import cv2 as cv
import numpy as np
from acceptance import ROOT, image
from PIL import Image


def call(*args):
    r = subprocess.run(
        [str(ROOT / "scripts" / "compare"), *map(str, args)],
        capture_output=True,
        text=True,
    )
    assert not r.returncode, r.stderr


def test(p):
    a = image(214)
    b = cv.resize(a[80:370, 25:530][:, ::-1], (480, 300), interpolation=cv.INTER_CUBIC)
    orig = p / "one.png"
    target = p / "two.jpg"
    cv.imwrite(str(orig), a)
    cv.imwrite(str(target), b)
    call(orig, target, "--out", p / "pair")
    data = json.loads((p / "pair/comparison.json").read_text())
    m = data["registration"]
    assert m["mirrored"]
    x = np.array([220, 195, 1])
    true = [(529 - x[0] + 0.5) * 480 / 505 - 0.5, (x[1] - 80 + 0.5) * 300 / 290 - 0.5]
    assert np.linalg.norm(np.array(m["matrix_context_A_to_B"]) @ x - true) < 1
    assert m["detail_r"] > max(m["shifted_detail_r"]) + 0.5
    assert (p / "pair/A-marked.png").exists() and Image.open(p / "pair/B.png").size == (
        480,
        300,
    )
    c = image(903)
    c[255:435, 313:523] = c[35:215, 42:252][:, ::-1]
    q = p / "clone.png"
    cv.imwrite(str(q), c)
    call(
        q,
        q,
        "--box-a",
        42,
        35,
        252,
        215,
        "--box-b",
        313,
        255,
        523,
        435,
        "--out",
        p / "crops",
    )
    assert json.loads((p / "crops/comparison.json").read_text())["registration"][
        "mirrored"
    ]
    call(
        q,
        q,
        "--box-a",
        0,
        0,
        310,
        235,
        "--box-b",
        52,
        0,
        362,
        235,
        "--out",
        p / "overlap",
    )
    assert (
        json.loads((p / "overlap/comparison.json").read_text())["result"]
        == "overlapping selection"
    )
    # Deliberately require two different transforms for one pair.
    primary = image(841)
    joined = image(731)
    joined[:200, 25:245] = primary[210:410, 160:380][:, ::-1]
    joined[250:470, 305:525] = primary[10:230, 390:610][::-1, ::-1]
    allpanels = np.vstack([primary, joined, image(1109)])
    cv.imwrite(str(p / "tiles.png"), allpanels)
    hh, ww = primary.shape[:2]
    plan = dict(
        panels=[
            dict(
                id="s" + str(i),
                label="Sample " + str(i),
                file="f",
                box=[0, i * hh, ww, (i + 1) * hh],
            )
            for i in range(3)
        ]
    )
    f = p / "boxes.json"
    f.write_text(json.dumps(plan))
    subprocess.run(
        [
            ROOT / "scripts/panels",
            f,
            "--file",
            "f=" + str(p / "tiles.png"),
            "--out",
            p / "batch",
        ],
        check=True,
    )
    results = json.loads((p / "batch/panels.json").read_text())
    assert results["possible"] == results["examined"] == 3
    assert [k["parts"] for k in results["pairs"]] == [2, 0, 0], results["pairs"]
    assert (p / "batch/pair-001/part-2-overlay.png").exists()
    white = np.ones((200, 120), np.uint8) * 255
    cv.imwrite(str(p / "white.png"), white)
    cv.imwrite(str(p / "empty.png"), 255 - white)
    call(p / "white.png", p / "empty.png", "--out", p / "blank")
    assert (
        json.loads((p / "blank/comparison.json").read_text())["result"]
        == "constant preview"
    )
    print(
        "PASS two different local transforms, panel-pair accounting and blank previews"
    )
    neg = p / "control.png"
    cv.imwrite(str(neg), image(918))
    call(neg, orig, "--out", p / "control")
    assert "registration" not in json.loads((p / "control/comparison.json").read_text())
    subprocess.run([ROOT / "scripts/run", q, "--out", p / "screen"], check=True)
    d = json.loads((p / "screen/audit.json").read_text())
    assert any(h["test"] == "within-image registration" for h in d["signals"]), d[
        "gaps"
    ]
    out = p / "private"
    subprocess.run([ROOT / "scripts/contact", p / "screen", "--out", out], check=True)
    contact = json.loads((out / "contact.json").read_text())
    assert len(contact["items"]) >= 1
    assert (out / "index-001.png").exists()
    subprocess.run([ROOT / "scripts/check", out], check=True, stdout=subprocess.DEVNULL)
    Path(contact["items"][0]["path"]).write_bytes(b"changed")
    assert (
        subprocess.run([ROOT / "scripts/check", out], capture_output=True).returncode
        != 0
    )
    print("PASS contact sheet and changed source rejection")
    print(
        "PASS mirror, crop coordinates, self-copy, overlapping regions and independent control"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        test(Path(d))
