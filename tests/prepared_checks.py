"""Synthetic checks for independent extraction and mathematical review."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from prepared import check, source
from prepared_corners import screen
from prepared_links import evaluate

with TemporaryDirectory() as tmp:
    root = Path(tmp)
    for invalid in ("../missing", "/outside", "bad.prism"):
        try:
            source(root, invalid)
        except (ValueError, FileNotFoundError):
            pass
        else:
            raise AssertionError(invalid)
    rows = [
        ["text", "count", "subjects", [4]],
        ["plot", "items", "subjects", ["a", "b", "c"]],
        ["caption", "repeat", "pulses", [250, "MHz"]],
        ["figure", "span", "pulses", [-8, 8, 8, "ns"]],
    ]
    assert len(evaluate(rows)[0]) == 2
    rows[0][-1] = [3]
    rows[3][-1] = [-8, 8, 4, "ns"]
    assert evaluate(rows) == ([], [])
    a = np.random.default_rng(26).integers(0, 255, (200, 280), dtype="uint8")
    im = Image.fromarray(a)
    Image.fromarray(np.flipud(a).copy()).save(root / "different.png")
    im.save(root / "left.png")
    im.save(root / "right.png")
    im.convert("RGB").save(root / "extra.pdf")
    images = [[n + ".png", n, "field", 0, 0, 280, 200] for n in ("left", "right")]
    small = dict(labels=["0", "1"], regions=[[230, 164, 275, 199]] * 2)
    large = dict(labels=["0", "1"], regions=[[12, 8, 242, 194]] * 2)
    assert screen(images, [small]) == ([], [[0]])
    assert screen(images, [small, large]) == ([[0, 1]], [])
    d = dict(
        images=images,
        numbers=[
            ["text", "dimension", "voltage", ["amplitude", "mV"]],
            ["plot", "dimension", "voltage", ["amplitude", "μV"]],
            ["chart", "parts", "sample", [12, 3, 6]],
        ],
        linked=rows,
        samples={"0": ["a", 12], "1": ["b", 15]},
        figures=["left.png", "different.png"],
        supplements=["extra.pdf"],
    )
    out = check(root, d)
    assert len(out["active"]) == 1 and len(out["numbers"]) == 1
    assert out["pages"] == 1 and not out["supplementGaps"]
    assert len(out["extra"]) == 3, out["extra"]
    assert out["extra"][-1][1] == "left.png"
    assert out["extra"][1][-1] == 1000
    assert len(out["sha256"]) == 4
    assert not check(root, dict(images=[], numbers=[]))["extra"]
    print("Prepared evidence checks passed")
