import time, itertools

import numpy as np, cv2 as cv
import field_correspondence as fc, round_fields as rf, blot_rows as br

cv.setNumThreads(1)


def well(z):
    a = cv.resize(z, (88, 88), interpolation=cv.INTER_AREA)
    h = cv.GaussianBlur(a, (3, 3), 0.55) - cv.GaussianBlur(a, (0, 0), 2.4)
    h[(rf.xx - rf.cen) ** 2 + (rf.yy - rf.cen) ** 2 > (88 * 0.437) ** 2] = 0
    s = h[rf.disc].std()
    if s >= 1:
        return np.clip(h, -6 * s, 6 * s)


import prepared_numbers as numeric
from PIL import Image
from multipanel import rgb


def run(root, d):
    start = time.monotonic()
    parts = {}
    bands = []
    wells = {}
    hits = []
    weak = []
    counts = {}

    nums, gaps = numeric.check(d["numbers"], root)
    cached = {}
    boxes = {}
    errors = []
    for idx, (file, label, c, *box) in enumerate(d["images"]):
        i = str(idx)
        try:
            if file not in cached:
                cached.clear()
                with Image.open(root / file) as im:
                    cached[file] = rgb(im)
            im = cached[file]
            x, y, r, t = box
            if not 0 <= x < r <= im.shape[1] or not 0 <= y < t <= im.shape[0]:
                raise ValueError("outside source")
            z = im[y:t, x:r, ::-1].copy()
            boxes[i] = (file, box)
        except Exception as e:
            errors.append([i, str(e)])
            continue
        b = [0, 0, z.shape[1], z.shape[0]]
        g = np.float32(cv.cvtColor(z, cv.COLOR_BGR2GRAY))
        parts[i] = fc.fingerprint(z, i, b)
        if c == "band":
            bands.append((i, b, cv.resize(g, br.SIZE)))
        if c == "well":
            u = well(g)
            if u is not None:
                wells[i] = (i, b, u)
    scope = br.empty()
    hits.extend(br.search(bands, scope, []))
    counts["blots"] = scope
    for x, y in itertools.combinations(wells.values(), 2):
        h = rf.align(x, y)
        if h:
            ok = (
                h["fine"] > 0.48
                and sorted(h["sectors"])[1] > 0.28
                and h["fine"] - h["displaced"] > 0.32
            )
            (hits if ok else weak).append(h)
    pairs = [
        (i, j)
        for i, j in itertools.combinations(parts, 2)
        if boxes[i][0] != boxes[j][0] or fc.iou(boxes[i][1], boxes[j][1]) < 0.05
    ]
    counts["all"] = len(pairs)
    counts["empty"] = [i for i, v in parts.items() if v is None]
    pairs = [(i, j) for i, j in pairs if parts[i] and parts[j]]
    counts["compared"] = len(pairs)
    for w, raw, nat in [(140, False, False), (202, True, False), (208, False, True)]:
        feat = {
            i: fc.describe(v["gray"], w, raw, nat)
            for i, v in parts.items()
            if v and (not nat or 0.42 < v["gray"].shape[0] / v["gray"].shape[1] < 1.73)
        }
        for i, j in pairs:
            fit = fc.compare(feat.get(i), feat.get(j), w)
            if fit:
                h = fc.assess(parts[i], parts[j], fit, w, nat)
                if h:
                    (hits if fc.strong(h) or narrow(h) else weak).append(h)
    return dict(
        counts=counts,
        hits=hits,
        weak=weak,
        numbers=nums,
        numberGaps=gaps,
        imageGaps=errors,
        seconds=time.monotonic() - start,
    )


def narrow(h):
    # Additional support for narrow overlaps with strong independent local detail.
    if min(min(r - x, t - y) for x, y, r, t in h["regions"]) < 10:
        return False
    return (
        h["active"] >= 2
        and h["contrast"] >= 0.23
        and h["independent"] >= 2
        and h["anchors"] >= 10
        and h["pixels"] >= 800
        and len(h["supported_tiles"]) >= 6
        and h["detail"] >= 0.78
        and h["fine"] >= 0.56
        and h["local_detail"] - max(h["shift"]) >= 0.32
    )
