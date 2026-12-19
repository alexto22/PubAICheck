"""Generate labelled synthetic fixtures locally and run through the public CLI."""

import csv
import gzip
import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2 as cv
import numpy as np
import tifffile
from docx import Document
from flowio import create_fcs
from openpyxl import Workbook
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def image(seed):
    rng = np.random.default_rng(seed)
    x = rng.integers(0, 30, (500, 640), dtype="uint8")
    for i in range(400):
        pt = tuple(rng.integers([8, 8], [630, 490]).tolist())
        cv.circle(x, pt, int(rng.integers(2, 14)), int(rng.integers(50, 255)), -1)
    return cv.GaussianBlur(x, (5, 5), 1.0)


def fixture(p):
    p.mkdir()
    x = image(811)
    b = image(712)
    cv.imwrite(str(p / "a.png"), x)
    cv.imwrite(str(p / "negative.png"), b)
    M = cv.getRotationMatrix2D((320, 250), 27, 0.88)
    M[0, :] *= 1.12
    y = cv.warpAffine(x, M, (680, 500))[75:425, 110:540]
    cv.imwrite(
        str(p / "rotated.jpg"),
        cv.convertScaleAbs(y, alpha=0.8, beta=18),
        [cv.IMWRITE_JPEG_QUALITY, 88],
    )
    cv.imwrite(str(p / "mirror.png"), cv.flip(x, 1))
    clone = image(612)
    clone[280:460, 380:570] = clone[40:220, 40:230]
    cv.imwrite(str(p / "clone.png"), clone)
    tifffile.imwrite(p / "a.tiff", x.astype("uint16") * 250, metadata=None)
    lane = image(123)[:120, :70]
    cv.imwrite(str(p / "blot.png"), np.hstack((lane, image(334)[:120, :70], lane)))
    Image.fromarray(image(100)).save(p / "page.pdf")
    rng = np.random.default_rng(829)
    c = rng.uniform(12, 19, size=24)
    z = np.random.RandomState(42).normal(size=36)[4:28] * 1.7 + 23.2
    w = Workbook()
    s = w.active
    # The old negative control is a seeded uniform. It now falls inside the
    # supplemental grid. Keep the original values and test both grids.
    remote = np.random.default_rng(910842729).uniform(12, 19, size=24)
    s.append(
        [
            "Measurement",
            "Independent",
            "Other",
            "Reordered",
            "Difference",
            "Outside grid",
        ]
    )
    for i, t in enumerate(z):
        s.append([t, c[i], c[i], c[::-1][i], c[i] + 3.5, remote[i]])
    h = w.create_sheet("internal")
    h.sheet_state = "hidden"
    h["A1"] = "=1+2"
    w.save(p / "data.xlsx")
    with (p / "numbers.csv").open("w", newline="") as f:
        r = random.Random(123)
        csv.writer(f).writerow([r.random() for i in range(17)])
    with (p / "blank.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Value"])
        for i, x in enumerate(z[:18]):
            if i == 9:
                writer.writerow(["NA"])
            writer.writerow([x])
    with (p / "pcg.csv").open("w", newline="") as f:
        csv.writer(f).writerows(
            [["Column"]] + [[x] for x in np.random.default_rng(7).uniform(size=20)]
        )
    d = Document()
    d.add_paragraph("We report t(28) = 2.20, p = 0.900.")
    d.save(p / "text.docx")
    (p / "correct.txt").write_text("t(28) = 2.20, p = 0.036.")
    vals = rng.uniform(size=(80, 4)).astype("float32")
    for name, v, cols in [
        ("set1", vals, "ABCD"),
        ("set2", vals[12:, ::-1], "DCBA"),
        ("other", rng.uniform(size=(50, 4)), "ABCD"),
    ]:
        with (p / (name + ".fcs")).open("wb") as f:
            create_fcs(f, v.ravel().tolist(), list(cols))
    for name, start in [("one", 0), ("two", 5)]:
        with gzip.open(p / (name + ".fastq.gz"), "wt") as f:
            for i in range(start, 30):
                f.write(f"@fixture{i}\nACGT\n+\n!!!!\n")
    (p / "unknown.xyz").write_text("unknown")
    (p / "broken.fcs").write_bytes(b"broken")


def digest(p):
    return {t.name: hashlib.sha256(t.read_bytes()).hexdigest() for t in p.iterdir()}


def check(root):
    p = root / "input"
    out = root / "output"
    fixture(p)
    before = digest(p)
    args = [
        str(ROOT / "scripts/run"),
        str(p),
        "--mode",
        "deep",
        "--out",
        str(out),
        "--blot",
        str(p / "blot.png"),
        "--lanes",
        "3",
    ]
    subprocess.run(args, check=True)
    d = json.loads((out / "audit.json").read_text())
    hits = d["signals"]

    def find(test, term=""):
        return [h for h in hits if test in h["test"] and term in str(h["locations"])]

    earlier = root / "primary"
    original = "0,1,2,3,7,10,11,12,21,42,99,100,123,321,777,1000,1234,2020,2021,2022,2023,2024,2025,2026,12345,123456,123456789"
    subprocess.run(
        [
            ROOT / "scripts/run",
            p / "data.xlsx",
            "--mode",
            "deep",
            "--out",
            earlier,
            "--seeds",
            original,
        ],
        check=True,
    )
    narrow = json.loads((earlier / "audit.json").read_text())
    narrow_hits = [h for h in narrow["signals"] if "RNG" in h["test"]]
    controls = [h["details"] for h in find("RNG", "Sheet!B")]
    checks = {
        "input preservation": before == digest(p),
        "spreadsheet duplicate": find("identical_column"),
        "constant offset": find("constant_offset"),
        "reversed rows": find("permuted measurements"),
        "ordered legacy NumPy with offset": any(
            h["details"]["draw_offset"] == 4
            and h["details"]["seed"] == 42
            and abs(h["details"]["scale"] - 1.7) < 1e-8
            for h in find("RNG", "data.xlsx")
        ),
        "PCG source CSV": find("RNG", "pcg.csv"),
        "Python row RNG": find("RNG", "numbers.csv"),
        "independent contiguous fragments, never joining missing values": sorted(
            (
                h["locations"][0].split("!")[-1],
                h["details"]["seed"],
                h["details"].get("draw_offset"),
                h["details"]["n"],
            )
            for h in find("RNG", "blank.csv")
        )
        == [("A12:A20", 42, 13, 9), ("A2:A10", 42, 4, 9)],
        "baseline search still finds the positive column": any(
            "Sheet!A2:A25" in str(h["locations"]) and h["details"].get("seed") == 42
            for h in narrow_hits
        ),
        "no RNG on unrelated column with original seed grid": not any(
            "Sheet!B" in str(h["locations"]) for h in narrow_hits
        ),
        "supplemental grid identifies the formerly out-of-grid uniform exactly": bool(
            controls
        )
        and all(
            q["seed"] == 829
            and q["generator"] == "numpy.default_rng.uniform"
            and q["draw_offset"] == 0
            and q["n"] == 24
            and abs(q["scale"] - 7) < 1e-9
            and abs(q["intercept"] - 12) < 1e-9
            for q in controls
        ),
        "no RNG on independent out-of-grid column": not find("RNG", "Sheet!F"),
        "DOCX P mismatch across all tails": any(
            h["details"].get("review_only")
            and len(h["details"].get("alternatives", {})) == 3
            for h in find("reporting / P value", "text.docx")
        ),
        "rounded correct t test": not find("reporting", "correct.txt"),
        "rotated stretched crop": find("image registration", "rotated.jpg"),
        "flip": find("image registration", "mirror.png"),
        "within-panel": find("within-image", "clone.png"),
        "independent field": not find("registration", "negative.png"),
        "TIFF": find("identical display plane", "a.tiff"),
        "PDF object": any(
            "object" in t["name"] for t in d["coverage"]["vision"]["unique_views"]
        )
        or find("plane", "object"),
        "blot lanes": find("repeated_lane"),
        "FCS subset reordered channels": len(find("multichannel")) == 1
        and find("multichannel")[0]["details"]["shared_unique"] == 68,
        "FASTQ partial": find("FASTQ")
        and find("FASTQ")[0]["details"]["shared_distinct_records"] == 25,
        "hidden sheet": any(
            any(s["state"] == "hidden" for s in v.get("sheets", []))
            for v in d["inputs"].values()
        ),
        "hidden sheet excluded from numeric screens": any(
            g["source"].endswith("::internal") and g["check"] == "ordered numbers"
            for g in d["gaps"]
        )
        and not any(
            "::internal!" in str(h["locations"]) for h in hits if "RNG" in h["test"]
        ),
        "missing cached formula": any("cache" in g["reason"] for g in d["gaps"]),
        "corrupt and unsupported": all(
            any(x in str(g) for g in d["gaps"]) for x in ("unknown.xyz", "broken.fcs")
        ),
        "no unexpected engine failures": not any(
            g
            for g in d["gaps"]
            if g["check"]
            in (
                "PaperConan",
                "registration",
                "PDF page",
                "PDF object",
            )
            or (
                g["check"] == "ordered numbers"
                and not (
                    g["source"].endswith("::internal")
                    and g["reason"]
                    == "Sheet hidden or visibility unavailable. Excluded from numeric screens."
                )
            )
            or (g["check"] == "generator discovery")
            or (g["check"] == "ingest" and "broken.fcs" not in g["source"])
        ),
        "evidence files": all((out / h["image"]).is_file() for h in hits if h["image"]),
        "decision ledger": len(json.loads((out / "review.json").read_text()))
        == len(hits),
        "refuse overwrite": subprocess.run(args, capture_output=True).returncode != 0,
    }
    for label, v in checks.items():
        print("PASS" if v else "FAIL", label)
    print(sum(bool(v) for v in checks.values()), "/", len(checks))
    if not all(checks.values()):
        print(d["gaps"])
        sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        check(Path(sys.argv[1]))
    else:
        with TemporaryDirectory() as t:
            check(Path(t))
