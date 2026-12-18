"""Synthetic public-figure fixtures. Confirm geometry, not measurement provenance."""

from pathlib import Path
import sys
import tempfile
import numpy as np
import cv2 as cv
from types import SimpleNamespace
from replays import call, jsonfile, BASE

sys.path.insert(0, str(BASE / "scripts"))
from patches import contained, translation_clone, lane_links
from compare import solutions


def stream(ops, header=""):
    return f"<< {header} /Length {len(ops)} >>\nstream\n{ops}\nendstream"


def pdf(path, y):
    ops = " ".join(f"{14 + 9 * i} {v - 1.5:.6f} 3 3 re f" for i, v in enumerate(y))
    blocks = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /Resources << /XObject << /Q 5 0 R >> >> /MediaBox [0 0 360 360] /Contents 4 0 R >>",
        stream("q 1 0 0 1 30 46 cm /Q Do Q"),
        stream(
            ops, "/Type /XObject /Subtype /Form /BBox [0 0 300 300] /Resources << >>"
        ),
    ]
    s = "%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(blocks, 1):
        offsets.append(len(s))
        s += f"{i} 0 obj\n{obj}\nendobj\n"
    pos = len(s)
    s += "xref\n0 6\n0000000000 65535 f \n" + "".join(
        f"{v:010d} 00000 n \n" for v in offsets
    )
    s += f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{pos}\n%%EOF\n"
    path.write_bytes(s.encode("ascii"))


def test(d):
    root = d / "reader"
    root.mkdir()
    y = 120 + 12 * np.random.default_rng(777).normal(size=19)
    pdf(root / "plot.pdf", y)
    pts = "".join(
        f'<use href="#o" x="{x:.6f}" y="{j * 9}"/>'
        for j, x in enumerate(2 + 0.1 * (y - 120))
    )
    ordinary = "".join(
        f'<circle cx="{j * 9}" cy="{v:.5f}" r="1.5"/>' for j, v in enumerate(y)
    )
    (root / "plot.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><defs><path id="o" d="M -1 -1 L 1 -1 L 1 1 L -1 1 Z"/></defs><g fill="red" transform="translate(80,40) scale(2)">'
        + pts
        + '</g><g transform="translate(12 9)" fill="#11aaaa">'
        + ordinary
        + '</g><g display="none">'
        + ordinary
        + '</g><use href="https://example.invalid/example"/></svg>'
    )
    (root / "attack.svg").write_text(
        '<!DOCTYPE x [<!ENTITY abc SYSTEM "file:///nonexistent">]><svg>&abc;</svg>'
    )
    call("run", root, "--out", d / "scan", "--seeds", "777,1", "--explore-offset", "6")
    a = jsonfile(d / "scan/audit.json")
    r = jsonfile(d / "scan/screening.json")
    assert any(
        "attack.svg" in g["source"] and "Forbidden" in g["reason"] for g in a["gaps"]
    )
    assert len(r["markers"]) == 3, [(g["source"], g["reason"]) for g in a["gaps"]]
    pg = next(v for v in r["markers"] if ".pdf page " in v["source"])
    assert np.allclose(np.asarray(pg["coordinates"])[:, 1], y + 46, atol=0.0002)
    hits = r["replays"]
    assert len(hits) == 3, [(v["location"], v["grade"]) for v in hits]
    for v in hits:
        assert v["grade"] == ("context" if v["axis"] == "x" else "provisional")
        assert (
            v["n"] == 19 and v["plot"] and v["seed"] == 777 and v["mode"] == "ordered"
        )
    call("check", d / "scan")
    call("challenge", "recheck", d / "scan", "--out", d / "again")
    assert all(
        x["status"] == "graphic only"
        for x in jsonfile(d / "again/challenge.json")["rechecks"]
    )
    print(
        "PASS nested PDF, SVG definitions, transformed coordinates, hidden marks and display jitter"
    )


def pixels():
    rng = np.random.default_rng(603113)
    img = rng.normal(11, 2, (240, 310)).clip(0, 255).astype("uint8")
    for pt in [(60, 46), (126, 66), (175, 135), (72, 174), (180, 40)]:
        cv.circle(img, pt, 5, 220, -1)
    x = cv.GaussianBlur(img, (3, 3), 0.7)
    y = x[22:207, 30:242].copy()
    for crop in [
        y,
        255 - y,
        np.rot90(y),
        np.fliplr(y),
        np.rot90(255 - np.fliplr(y), 3),
    ]:
        result = contained(x, crop)
        assert result is not None
        M, p, q, diag = result
        assert len(diag["matched_tiles"]) >= 3
        aligned = cv.warpAffine(x, M, crop.shape[::-1])
        assert (
            min(np.max(np.abs(aligned.astype(float) - v)) for v in (crop, 255 - crop))
            < 1
        )
    # A feature match is acceptable first. Also exercise the no-keypoint route.
    assert (
        np.max(
            abs(
                np.asarray(solutions(x, y)[0][1]["matrix_preview_A_to_B"])
                - np.array([[1, 0, -30], [0, 1, -22]])
            )
        )
        < 1
    )
    from unittest.mock import patch

    with patch("compare.candidate", return_value=None):
        assert solutions(x, y)[0][1]["method"] == "verified template containment"
    assert not contained(x, np.full_like(y, 42))
    # Moving a border still leaves real overlap. The displaced region is not a negative.
    shifted = contained(x, np.roll(y, 24, 1))
    if shifted:
        assert np.allclose(shifted[0], [[1, 0, -6], [0, 1, -22]])
    assert not contained(x, rng.integers(0, 160, size=y.shape, dtype="uint8"))
    a = rng.integers(0, 250, (280, 330), dtype="uint8")
    a[180:267, 210:301] = a[33:120, 24:115]
    m, p, q, details = translation_clone(a)
    assert np.allclose(m, [[1, 0, 186], [0, 1, 147]]) and details["corner_votes"] >= 4
    assert not translation_clone(rng.integers(0, 255, a.shape, dtype="uint8"))
    strips = [rng.integers(60, 215, (90, 40), dtype="uint8") for _ in range(12)]
    events = []
    a = SimpleNamespace(
        args=SimpleNamespace(blot=["aa", "bb", "cc"], lanes=4),
        cover={},
        hit=lambda *args: events.append(args),
        blot_previews={
            "aa": np.hstack(strips[:4]),
            "bb": np.hstack([strips[i] for i in [2, 4, 0, 5]]),
            "cc": np.hstack(strips[7:11]),
        },
    )
    lane_links(a)
    assert len(events) == 1 and {
        (v["lane_A"], v["lane_B"]) for v in events[0][2]["matches"]
    } == {(1, 3), (3, 1)}
    a.blot_previews = {
        "aa": np.hstack([strips[0]] * 4),
        "bb": np.hstack([strips[0]] * 4),
    }
    lane_links(a)
    assert len(events) == 1
    print(
        "PASS sparse orientation, signs, local clone, unique lane mapping and lookalike controls"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        test(Path(temp))
    pixels()
