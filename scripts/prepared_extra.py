"""Check full-figure placement in PDF supplements, shared-field n and SI units."""
import itertools, cv2 as cv, numpy as np


def numerical(meta, counts):
    out = []
    for k, (i, j) in meta["links"]:
        a = counts.get(str(i))
        b = counts.get(str(j))
        if a and b and a[1] != b[1]:
            out.append(
                ["shared field with different printed sample sizes", k, [i, a], [j, b]]
            )
    scale = {"p": -12, "n": -9, "u": -6, "m": -3, "": 0, "k": 3, "M": 6}

    def unit(u):
        return u.replace("µ", "u").replace("μ", "u").strip()

    dims = meta["dimensions"]
    for a, b in itertools.combinations(dims, 2):
        if a[2] != b[2] or a[0] == b[0] or not a[2]:
            continue
        u, v = unit(a[3][-1]), unit(b[3][-1])
        if not u or not v or u == v or u[-1] != v[-1] or u[-1] not in "AVWF":
            continue
        if u[:-1] in scale and v[:-1] in scale:
            out.append(
                [
                    "same quantity with different SI scale; verify printed magnitudes",
                    a,
                    b,
                    10 ** abs(scale[u[:-1]] - scale[v[:-1]]),
                ]
            )
    return out


def describe(g):
    if max(g.shape) > 1050:
        g = cv.resize(
            g,
            None,
            fx=1050 / max(g.shape),
            fy=1050 / max(g.shape),
            interpolation=cv.INTER_AREA,
        )
    kp, d = cv.SIFT_create(nfeatures=1400).detectAndCompute(g, None)
    if d is None or len(d) < 20:
        return
    return np.float32([k.pt for k in kp]), d, g


def align(a, b):
    if not a or not b:
        return
    x, d, g = a
    y, e, z = b
    m = [
        u
        for u, v in cv.BFMatcher().knnMatch(d, e, k=2)
        if u.distance < 0.74 * v.distance
    ]
    if len(m) < 18:
        return
    src = x[[u.queryIdx for u in m]]
    tgt = y[[u.trainIdx for u in m]]
    mat, mask = cv.estimateAffinePartial2D(src, tgt, ransacReprojThreshold=3)
    if mat is None or abs(mat[0, 1]) > 0.04 or mat[0, 0] <= 0:
        return
    ok = mask.ravel() > 0
    h, w = g.shape
    pts = src[ok]
    if ok.sum() < 18 or cv.contourArea(cv.convexHull(pts)) < 0.19 * w * h:
        return
    r = cv.warpAffine(
        z, mat, (w, h), flags=cv.INTER_LINEAR | cv.WARP_INVERSE_MAP, borderValue=255
    )

    def edge(u):
        return cv.GaussianBlur(u, (5, 5), 1.0).astype("float32") - cv.GaussianBlur(
            u, (17, 17), 4.0
        )

    a, b = edge(g), edge(r)

    def corr(u, v):
        return float((u * v).sum() / max(1.0, np.linalg.norm(u) * np.linalg.norm(v)))

    tiles = [
        corr(c, d)
        for u, v in zip(np.array_split(a, 3), np.array_split(b, 3))
        for c, d in zip(np.array_split(u, 3, 1), np.array_split(v, 3, 1))
    ]
    score = corr(a, b)
    if score > 0.55 and sum(x > 0.45 for x in tiles) >= 5:
        return dict(
            anchors=int(ok.sum()),
            edge=round(score, 3),
            tiles=[round(x, 2) for x in tiles],
            matrix=mat.tolist(),
        )


def supplements(root, names, pages_to_check):
    import pypdfium2 as pdf

    out = []
    gaps = []
    pages = 0
    pics = {}
    for n in names:
        from PIL import Image
        from multipanel import rgb

        with Image.open(root / n) as im:
            pics[n] = describe(cv.cvtColor(rgb(im), cv.COLOR_RGB2GRAY))
    for n in pages_to_check:
        try:
            doc = pdf.PdfDocument(str(root / n))
        except Exception as exc:
            gaps.append([n, str(exc)])
            continue
        try:
            for i in range(len(doc)):
                try:
                    page = doc[i]
                    try:
                        g = np.asarray(
                            page.render(scale=1050 / max(page.get_size()))
                            .to_pil()
                            .convert("L")
                        )
                        feat = describe(g)
                        pages += 1
                        for name, val in pics.items():
                            h = align(val, feat)
                            # Rendering a small full-page raster at 1050 pixels
                            # can erase fine landmarks. Retry at the source size.
                            if not h and val is not None:
                                height, width = val[2].shape
                                pw, ph = page.get_size()
                                if (
                                    max(height, width) < 700
                                    and abs((pw / ph) / (width / height) - 1) < 0.02
                                ):
                                    native = np.asarray(
                                        page.render(scale=width / pw)
                                        .to_pil()
                                        .convert("L")
                                    )
                                    h = align(val, describe(native))
                                    if h:
                                        h["render_width"] = native.shape[1]
                            if h:
                                out.append(["figure in supplement", name, n, i + 1, h])
                    finally:
                        page.close()
                except Exception as exc:
                    gaps.append([n, i + 1, str(exc)])
        finally:
            doc.close()
    return dict(extra=out, gaps=gaps, pages=pages)
