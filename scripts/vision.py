"""Feature registration on derived grayscale views. Originals are never written."""

from hashlib import sha256
from itertools import combinations_with_replacement

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw
from patches import contained, translation_clone, check_surroundings, artwork_check

cv.setNumThreads(1)
cv.setRNGSeed(27)


def gray(im):
    if im.width * im.height > 50000000:
        raise ValueError("over 50 MP. Supply reviewed tiles")
    scale = min(1, 1500 / max(im.size))
    if scale < 1:
        im = im.resize(tuple(max(1, round(i * scale)) for i in im.size))
    arr = np.asarray(
        im.convert("RGB") if im.mode in ("P", "CMYK", "RGBA", "LA") else im,
        dtype=np.float32,
    )
    if arr.ndim == 3:
        arr = arr.max(2)
    lo, hi = np.nanpercentile(arr, [0.1, 99.9])
    if hi <= lo:
        lo, hi = np.nanmin(arr), np.nanmax(arr)
    return np.clip((arr - lo) * (255 / max(1e-12, float(hi - lo))), 0, 255).astype(
        "uint8"
    )


def features(x):
    kp, desc = cv.SIFT_create(nfeatures=1400, contrastThreshold=0.025).detectAndCompute(
        x, None
    )
    return np.float32([k.pt for k in kp]), desc


def candidate(f, g, same, mirrored_width=None):
    points, d = f
    other, e = g
    if min(len(points), len(other)) < 12:
        return
    matches = cv.BFMatcher().knnMatch(d, e, k=4 if same else 2)
    pairs = []
    source = points.copy()
    if mirrored_width is not None:
        source[:, 0] = mirrored_width - 1 - source[:, 0]
    for i, m in enumerate(matches):
        if same:
            m = [t for t in m if np.linalg.norm(source[i] - other[t.trainIdx]) > 24]
        if len(m) >= 2 and m[0].distance < 0.73 * m[1].distance:
            pairs.append((i, m[0].trainIdx))
    if len(pairs) < 12:
        return
    a, b = zip(*pairs)
    p = points[list(a)]
    q = other[list(b)]
    M, inl = cv.estimateAffine2D(
        p,
        q,
        method=cv.RANSAC,
        ransacReprojThreshold=2.5,
        maxIters=3000,
        confidence=0.995,
    )
    if M is None:
        return
    idx = inl.ravel().astype(bool)
    p = p[idx]
    q = q[idx]
    if min(len(np.unique(t.round(), axis=0)) for t in (p, q)) < 10 or len(p) < 12:
        return
    sv = np.linalg.svd(M[:, :2], compute_uv=False)
    if sv[-1] < 0.12 or sv[0] > 8 or sv[0] / sv[-1] > 4:
        return
    if min(cv.contourArea(cv.convexHull(t)) for t in (p, q)) < 500:
        return
    return M, p, q


def evidence(a, x, y, M, p, q, labels, diagnostic=None):
    size = y.shape[::-1]
    hull = cv.convexHull(q.astype("int32"))
    valid = cv.warpAffine(np.ones_like(x), M, size)
    roi = cv.fillConvexPoly(np.zeros_like(y), hull, 1) & valid
    warped = cv.warpAffine(x, M, size)
    ix = roi.astype(bool)
    if ix.sum() < 400 or min(warped[ix].std(), y[ix].std()) < 1:
        return False
    corr = float(np.corrcoef(warped[ix], y[ix])[0, 1])
    local = diagnostic and "region" in diagnostic
    if abs(corr) < 0.68 and not local:
        return False
    checks = {}
    if labels[0] != labels[1]:
        aligned = warped if corr >= 0 else 255 - warped
        checks = check_surroundings(aligned, y, valid, ix)
        if checks["shared_layout_risk"]:
            masked = artwork_check(aligned, y, valid)
            checks["artwork_verification"] = masked
            if masked["reject"] and not local:
                log = a.cover.setdefault("vision", {})
                log["rejected_transforms"] = log.get("rejected_transforms",0) + 1
                notes = log.setdefault("outline_checks", [])
                if len(notes) < 200:
                    notes.append(dict(locations=labels, A_to_B=M.tolist(), raw_r=corr, **masked))
                return False
    # Red shows source intensity, cyan target. Agreement is neutral.
    overlay = np.dstack((warped if corr >= 0 else 255 - warped, y, y))
    cv.polylines(overlay, [hull], True, (255, 204, 50), 2)
    thumbs = []
    for img, pts in [(x, p), (y, q)]:
        rgb = cv.cvtColor(img, cv.COLOR_GRAY2RGB)
        cv.polylines(rgb, [cv.convexHull(pts.astype("int32"))], True, (255, 204, 50), 2)
        thumbs.append(Image.fromarray(rgb))
    thumbs.append(Image.fromarray(overlay))
    sheet = Image.new("RGB", (1440, 526), "#142838")
    draw = ImageDraw.Draw(sheet)
    for i, (img, title) in enumerate(
        zip(thumbs, ["A   Source", "B   Target", "A aligned to B   /   Red and cyan"])
    ):
        img.thumbnail((466, 470))
        sheet.paste(
            img, (i * 480 + (480 - img.width) // 2, 43 + (470 - img.height) // 2)
        )
        draw.text((i * 480 + 14, 10), title, fill="white", font_size=18)
    out = f"registration-{a.images:04d}.png"
    sheet.save(a.out / out)
    a.hit(
        "within-image registration" if labels[0] == labels[1] else "image registration",
        labels,
        dict(
            inliers=len(q) if diagnostic is None else None,
            **checks,
            **(diagnostic or {"method": "feature registration"}),
            correlation=corr,
            inverted_for_overlay=bool(corr < 0),
            area_px=int(ix.sum()),
            A_to_B=M.tolist(),
            preview_A=list(x.shape[::-1]),
            preview_B=list(y.shape[::-1]),
            hull_A=cv.convexHull(p).reshape(-1, 2).tolist(),
            hull_B=hull.reshape(-1, 2).tolist(),
        ),
        out,
    )
    return True


class Gallery:
    def __init__(self, a):
        self.a = a
        self.frames = []
        self.hashes = {}
        self.pixels = 0

    def add(self, label, im):
        a = self.a
        if len(self.frames) >= a.args.max_images or self.pixels >= 65000000:
            a.skip("vision", label, "gallery cap. Split into targeted pairs")
            return
        if im.mode in ("RGBA", "LA", "P") and (
            "A" in im.getbands() or "transparency" in im.info
        ):
            white = Image.new("RGBA", im.size, "white")
            white.alpha_composite(im.convert("RGBA"))
            im = white.convert("RGB")
        x = gray(im)
        if x.min() == x.max():
            a.skip("vision", label, "constant preview. No texture to compare")
            return
        h = sha256(str(x.shape).encode() + x.tobytes()).hexdigest()
        if h in self.hashes:
            a.hit(
                "identical display plane",
                [self.hashes[h], label],
                dict(shape=list(x.shape), sha256=h),
            )
            return
        self.hashes[h] = label
        self.pixels += x.size
        self.frames.append((label, x, features(x)))

    def scan(self):
        a = self.a
        info = a.cover["vision"] = dict(
            unique_views=[
                dict(name=k, keypoints=len(f[0]), shape=list(x.shape))
                for k, x, f in self.frames
            ],
            pairs=0,
            feature_eligible=0,
            registrations=0,
            fallback_pairs=0,
            fallback_registrations=0,
            skipped_fallback=0,
            clone_checks=0,
        )
        info["possible_pairs"] = len(self.frames) * (len(self.frames) + 1) // 2
        remaining = 45000000 if a.args.mode == "deep" else 12000000
        candidates = []
        regional_pairs = []
        registered = set()
        for (la, x, f), (lb, y, g) in combinations_with_replacement(self.frames, 2):
            info["pairs"] += 1
            if la != lb and a.args.mode != "quick":
                regional_pairs.append((la,x,lb,y))
            if a.args.mode != "quick" and min(len(f[0]), len(g[0])) < 160:
                candidates.append((la, x, lb, y))
            if min(len(f[0]), len(g[0])) < 12:
                continue
            info["feature_eligible"] += 1
            if a.images >= getattr(a.args, "max_evidence", 80):
                a.skip("vision", "gallery", f"{a.images} evidence sheets reached")
                break
            # At most one accepted transform per pair. Cache variants only for the current source.
            if not hasattr(self, "variants") or self.variants[0] != la:
                self.variants = (la, {(False, False): f})
            variants = self.variants[1]
            options = [(False, False)]
            if la != lb or a.args.mode != "quick":
                options.append((True, False))
                if a.args.mode != "quick":
                    options.extend([(False, True), (True, True)])
            for mirrored, inverted in options:
                if (mirrored, inverted) not in variants:
                    derived = cv.flip(x, 1) if mirrored else x
                    variants[mirrored, inverted] = features(
                        255 - derived if inverted else derived
                    )
                f0 = variants[mirrored, inverted]
                r = candidate(f0, g, la == lb, x.shape[1] if mirrored else None)
                if r is None:
                    continue
                M, p, q = r
                if mirrored:
                    p[:, 0] = x.shape[1] - 1 - p[:, 0]
                    M = M @ np.array([[-1, 0, x.shape[1] - 1], [0, 1, 0], [0, 0, 1]])
                if evidence(a, x, y, M, p, q, [la, lb]):
                    a.images += 1
                    registered.add((la,lb))
                    info["registrations"] += 1
                    if (
                        candidates
                        and candidates[-1][0] == la
                        and candidates[-1][2] == lb
                    ):
                        candidates.pop()
                    break
        if a.args.mode == "quick":
            return
        # Perform the more specific keypoint pass first. Only sparse failures can consume the fallback allowance.
        for la, x, lb, y in sorted(
            candidates, key=lambda c: (c[0] == c[2], max(c[1].size, c[3].size))
        ):
            if a.images >= getattr(a.args, "max_evidence", 80) or remaining < max(
                x.size, y.size
            ):
                info["skipped_fallback"] += 1
                continue
            if min(*x.shape, *y.shape) < 36:
                continue
            remaining -= max(x.size, y.size)
            if la == lb:
                info["clone_checks"] += 1
                hit = translation_clone(x)
            else:
                info["fallback_pairs"] += 1
                hit = contained(
                    x, y, wide=a.args.mode == "deep" or len(self.frames) <= 6
                )
            if not hit:
                continue
            M, p, q, proof = hit
            if evidence(a, x, y, M, p, q, [la, lb], proof):
                a.images += 1
                info["registrations"] += 1
                info["fallback_registrations"] += 1
                registered.add((la,lb))
        if info["skipped_fallback"]:
            a.skip(
                "sparse image fallback",
                "gallery",
                str(info["skipped_fallback"])
                + " pairs beyond evidence or pixel limit. Use focused comparisons.",
            )

        from regional import regional
        log = info["regional"] = dict(windows=0,raw=0,rejected=0,checks=[],unlogged=0,
                                      accepted=0,skipped=0,pairs=0)
        for la,x,lb,y in regional_pairs:
            if (la,lb) in registered:
                continue
            if (a.images >= getattr(a.args, "max_evidence", 80) or
                    log["pairs"] >= 24 or max(x.size,y.size)>512*512 or
                    min(*x.shape,*y.shape)<48):
                log["skipped"] += 1
                continue
            log["pairs"] += 1
            hit = regional(x,y,log,[la,lb])
            if hit:
                M,p,q,proof = hit
                if evidence(a,x,y,M,p,q,[la,lb],proof):
                    a.images += 1
                    info["registrations"] += 1
                    log["accepted"] += 1
        if log["skipped"]:
            a.skip("regional translation","gallery",str(log["skipped"])+" outside size or pair budget")
