"""Make local exhibits for a known pair of panels. Confirm context separately."""

import argparse
import json
import os
from pathlib import Path

from reader_access import require_source

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw
from read_series import require, sha
from vision import candidate, features, gray
from patches import contained, check_surroundings


def load(path, box, page):
    require(path.is_file() and not path.is_symlink(), "Expected a regular image or PDF")
    require_source(path)
    h = sha(path)
    if path.suffix.lower() == ".pdf":
        import pypdfium2 as pdfium

        with pdfium.PdfDocument(path) as doc:
            require(1 <= page <= len(doc), "Invalid PDF page")
            pg = doc[page - 1]
            scale = 2400 / pg.get_width()
            require(scale * pg.get_height() < 12000, "Page too tall")
            im = pg.render(scale=scale).to_pil().copy()
    else:
        with Image.open(path) as src:
            require(1 <= page <= getattr(src, "n_frames", 1), "Invalid plane number")
            src.seek(page - 1)
            require(
                src.width * src.height <= 50000000,
                "Crop original to 50 MP or below first",
            )
            im = src.copy()
    meta = dict(
        name=path.name,
        sha256=h,
        frame_or_page=page,
        context=list(im.size),
        mode=im.mode,
    )
    if not box:
        box = [0, 0, *im.size]
    l, t, r, b = box
    require(0 <= l < r <= im.width and 0 <= t < b <= im.height, "Region outside image")
    meta["box"] = box
    view = im.crop(box)
    if im.mode in ("RGB", "RGBA", "L", "P", "CMYK", "LA"):
        original = view.convert("RGBA")
        white = Image.new("RGBA", view.size, "white")
        white.alpha_composite(original)
        original = white.convert("RGB")
        meta["display"] = "RGB display with any transparency composited on white"
    else:
        original = Image.fromarray(gray(view)).convert("RGB")
        meta["display"] = (
            "grayscale percentile-stretched preview. Inspect native channels"
        )
    x = gray(original if im.mode in ("RGBA", "LA", "P", "CMYK") else view)
    meta["preview_size"] = list(x.shape[::-1])
    require(sha(path) == h, "Input changed during read")
    return original, x, meta


def solutions(x, y):
    g = features(y)
    opts = []
    for flip, inv in [(0, 0), (1, 0), (0, 1), (1, 1), (None, None)]:
        proof = None
        if flip is None:
            if opts:
                break
            fallback = contained(x, y, wide=True)
            if not fallback:
                break
            M, p, q, proof = fallback
        else:
            v = cv.flip(x, 1) if flip else x
            r = candidate(features(255 - v if inv else v), g, False)
            if r is None:
                continue
            M, p, q = r
        if flip:
            p[:, 0] = x.shape[1] - 1 - p[:, 0]
            M = M @ np.array([[-1, 0, x.shape[1] - 1], [0, 1, 0], [0, 0, 1]])
        size = y.shape[::-1]
        mask = cv.warpAffine(np.ones_like(x), M, size, flags=cv.INTER_NEAREST)
        hull = cv.fillConvexPoly(np.zeros_like(y), cv.convexHull(q.astype(np.int32)), 1)
        ix = (mask & hull).astype(bool)
        z = cv.warpAffine(x, M, size)
        if ix.sum() < 400 or min(z[ix].std(), y[ix].std()) < 1:
            continue
        corr = float(np.corrcoef(z[ix], y[ix])[0, 1])
        if abs(corr) < 0.68:
            continue
        # Diagnostic comparisons only. No pixel independence or P value presumed.
        a = 255 - z if corr < 0 else z
        hp = lambda im: im.astype(float) - cv.GaussianBlur(im.astype(float), (0, 0), 2)
        u, w = hp(a), hp(y)
        core = cv.erode(ix.astype("uint8"), np.ones((7, 7), "uint8")).astype(bool)
        informative = core & ((abs(u) > 3) | (abs(w) > 3))

        def local(idx):
            if idx.sum() < 100 or min(u[idx].std(), w[idx].std()) < 0.1:
                return None
            return float(np.corrcoef(u[idx], w[idx])[0, 1])

        shifted = []
        for shift in [(8, 0), (0, 8), (-8, 0), (0, -8)]:
            r2 = np.roll(u, shift, (0, 1))
            common = core & np.roll(core, shift, (0, 1))
            # Keep the shifted comparison inside both arrays.
            common[:8] = False
            common[-8:] = False
            common[:, :8] = False
            common[:, -8:] = False
            if common.sum() >= 100 and min(r2[common].std(), w[common].std()) > 0.1:
                shifted.append(float(np.corrcoef(r2[common], w[common])[0, 1]))
        meta = dict(
            matrix_preview_A_to_B=M.tolist(),
            mirrored=bool(np.linalg.det(M[:, :2]) < 0),
            inverted_for_overlay=bool(corr < 0),
            axes_scale=np.linalg.svd(M[:, :2], compute_uv=False).tolist(),
            inliers=len(q) if proof is None else None,
            method="feature registration" if proof is None else proof["method"],
            template_control=proof,
            **check_surroundings(a, y, mask, ix),
            pixel_count=int(ix.sum()),
            support_fraction_B=float(ix.mean()),
            grayscale_r=corr,
            detail_r=local(core),
            detail_pixels=int(informative.sum()),
            detail_r_above_noise=local(informative),
            shifted_detail_r=shifted,
            hull_A=cv.convexHull(p).reshape(-1, 2).tolist(),
            hull_B=cv.convexHull(q).reshape(-1, 2).tolist(),
        )
        opts.append((len(q) * abs(corr), meta, a, ix))
    accepted = []
    for option in sorted(opts, key=lambda t: t[0], reverse=True):
        # Near-identical support from inverse or mirrored feature searches
        # must not inflate the number of distinct local alignments.
        mask = option[3]
        if any(
            np.count_nonzero(mask & prev[3]) > 0.25 * min(mask.sum(), prev[3].sum())
            for prev in accepted
        ):
            continue
        accepted.append(option)
    return accepted


def solve(x, y):
    return next(iter(solutions(x, y)), None)


def matrix(src, meta):
    l, t, r, b = src["box"]
    w, h = src["preview_size"]
    sx = w / (r - l)
    sy = h / (b - t)
    return np.array(
        [[sx, 0, (-l + 0.5) * sx - 0.5], [0, sy, (-t + 0.5) * sy - 0.5], [0, 0, 1.0]]
    )


def marked(original, hull, size):
    im = original.copy()
    w, h = size
    p = [
        ((x + 0.5) * im.width / w - 0.5, (y + 0.5) * im.height / h - 0.5)
        for x, y in hull
    ]
    draw = ImageDraw.Draw(im)
    th = max(2, round(max(im.size) / 240))
    draw.line(p + p[:1], fill="white", width=th + 2)
    draw.line(p + p[:1], fill="#E94D09", width=th)
    return im


def build(one, two, out, found=None):
    A, x, a = one
    B, y, b = two
    require(
        a["sha256"] != b["sha256"]
        or a["box"] != b["box"]
        or a["frame_or_page"] != b["frame_or_page"],
        "Same bytes and panel. Record the file identity, or select distinct regions.",
    )
    overlap = False
    if a["sha256"] == b["sha256"] and a["frame_or_page"] == b["frame_or_page"]:
        overlap = all(
            max(a["box"][k], b["box"][k]) < min(a["box"][k + 2], b["box"][k + 2])
            for k in [0, 1]
        )
    d = dict(
        A=a,
        B=b,
        same_source_overlap=overlap,
        opencv=cv.__version__,
        script_sha256=sha(Path(__file__)),
        vision_sha256=sha(Path(__file__).with_name("vision.py")),
        patches_sha256=sha(Path(__file__).with_name("patches.py")),
        note="Orange outlines mark registration support. Agreement in grayscale can come from shared labels, axes or channels. Shifted controls are descriptive only.",
    )
    exact = A.size == B.size and A.tobytes() == B.tobytes()
    equal = x.shape == y.shape and np.array_equal(x, y)
    results = solutions(x, y) if found is None else found
    result = next(iter(results), None)
    d["alignment_count"] = len(results)
    d["additional_registrations"] = []
    d.update(equal_RGB_display=exact, equal_grayscale_preview=equal)
    out.mkdir(parents=True, exist_ok=False)
    A.save(out / "A.png")
    B.save(out / "B.png")
    for k, (_, meta, z, ix) in enumerate(results, 1):
        prefix = "" if k == 1 else f"part-{k}-"
        meta["file_prefix"] = prefix
        C = (
            np.linalg.inv(matrix(b, meta))
            @ np.vstack([meta["matrix_preview_A_to_B"], [0, 0, 1]])
            @ matrix(a, meta)
        )
        meta["matrix_context_A_to_B"] = C[:2].tolist()
        if k == 1:
            d["registration"] = meta
        else:
            d["additional_registrations"].append(meta)
        for name, im, src in [("A", A, a), ("B", B, b)]:
            marked(im, meta["hull_" + name], src["preview_size"]).save(
                out / (prefix + name + "-marked.png")
            )
        before = Image.fromarray(z)
        after = Image.fromarray(y)
        overlay = np.dstack((z, y, y))
        overlay[~ix] = [234, 237, 239]
        diff = cv.absdiff(z, y)
        diff[~ix] = 0
        before.save(out / (prefix + "A-aligned-gray.png"))
        after.save(out / (prefix + "B-gray.png"))
        Image.fromarray(overlay).save(out / (prefix + "overlay.png"))
        Image.fromarray(diff).save(out / (prefix + "absolute-difference.png"))
        Image.fromarray(ix.astype("uint8") * 255).save(out / (prefix + "support.png"))
    d["constant_preview"] = bool(min(np.ptp(x), np.ptp(y)) == 0)
    d["result"] = (
        "overlapping selection"
        if overlap
        else "constant preview"
        if d["constant_preview"]
        else (
            "same RGB display"
            if exact
            else ("candidate" if result or equal else "no eligible match recovered")
        )
    )
    (out / "comparison.json").write_text(json.dumps(d, indent=2, allow_nan=False))
    (out / "checksums.json").write_text(
        json.dumps({p.name: sha(p) for p in out.iterdir()}, indent=2)
    )
    print(d["result"] + ". Verify biological context before reporting.")


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("a", "b"):
        p.add_argument(k, type=Path)
        p.add_argument(
            "--box-" + k, nargs=4, type=int, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM")
        )
        p.add_argument("--page-" + k, default=1, type=int)
    p.add_argument("--out", type=Path, required=True)
    t = p.parse_args()
    try:
        require(not t.out.exists(), "Select a new output directory")
        build(load(t.a, t.box_a, t.page_a), load(t.b, t.box_b, t.page_b), t.out)
    except (ValueError, OSError) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
