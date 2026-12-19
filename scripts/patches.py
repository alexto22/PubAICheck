"""Pixel checks for cases where too few stable keypoints support a comparison."""

from itertools import combinations
import cv2 as cv
import numpy as np
from scipy.optimize import linear_sum_assignment


def corr(a, b):
    x = a.reshape(-1).astype(np.float64)
    y = b.reshape(-1).astype(np.float64)
    x -= x.mean()
    y -= y.mean()
    d = np.sqrt((x @ x) * (y @ y))
    return float((x @ y) / d) if d > 1e-9 else 0.0


def detail(a):
    x = a.astype(np.float32)
    return x - cv.GaussianBlur(x, (0, 0), 1.7)


def confirm(a, b):
    """Require pixel agreement across separated regions and deterioration on a shift."""
    if a.shape != b.shape or min(a.shape) < 36 or np.ptp(a) < 5 or np.ptp(b) < 5:
        return
    if corr(a, b) < 0.955:
        return
    x, y = detail(a)[3:-3, 3:-3], detail(b)[3:-3, 3:-3]
    if min(x.std(), y.std()) < 0.38:
        return
    hp = corr(x, y)
    if hp < 0.89:
        return
    shifts = []
    for axis in (0, 1):
        u, v = (x, y) if axis == 0 else (x.T, y.T)
        shifts.extend([corr(u[6:], v[:-6]), corr(u[:-6], v[6:])])
    if max(map(abs, shifts)) > hp - 0.18:
        return
    # A single shared marker, text border or scale bar cannot support a crop.
    cells = []
    for i, (a1, b1) in enumerate(zip(np.array_split(x, 3), np.array_split(y, 3))):
        for j, (a2, b2) in enumerate(
            zip(np.array_split(a1, 3, 1), np.array_split(b1, 3, 1))
        ):
            if min(a2.std(), b2.std()) > 0.36 and corr(a2, b2) > 0.82:
                cells.append([i, j])
    if len(cells) < 3 or any(len(set(r[k] for r in cells)) < 2 for k in (0, 1)):
        return
    return dict(
        detail_r=hp,
        shifted_detail_r=shifts,
        matched_tiles=cells,
        support="3 by 3 grid within overlap, 3-pixel edges removed",
    )


def orientations(x):
    h, w = x.shape
    for m in [False, True]:
        y = x[:, ::-1] if m else x
        transform = (
            np.array([[-1.0, 0, w - 1], [0, 1, 0], [0, 0, 1]]) if m else np.eye(3)
        )
        for k in range(4):
            yield np.ascontiguousarray(y), transform, k, m
            transform = (
                np.array([[0, 1, 0], [-1, 0, y.shape[1] - 1], [0, 0, 1]]) @ transform
            )
            y = np.rot90(y)


def contained(x, y, wide=False):
    """Propose a whole-panel containment and verify it in native preview pixels."""
    if min(*x.shape, *y.shape) < 36 or min(x.size, y.size) < 2800:
        return
    reverse = x.size < y.size
    large, small = (y, x) if reverse else (x, y)
    if min(large.std(), small.std()) < 0.6:
        return
    factors = [1.0, 0.8, 1.25, 0.5, 2.0, 1.5, 2 / 3, 0.75, 4 / 3] if wide else [1.0]
    for factor in factors:
        for tile, T, k, mirrored in orientations(small):
            h, w = tile.shape
            a, b = round(h * factor), round(w * factor)
            if min(a, b) < 36 or a > large.shape[0] or b > large.shape[1]:
                continue
            img = (
                cv.resize(tile, (b, a), interpolation=cv.INTER_LINEAR)
                if factor != 1.0
                else tile
            )
            scores = cv.matchTemplate(large, img, cv.TM_CCOEFF_NORMED)
            low, high, pt_low, pt_high = cv.minMaxLoc(scores)
            if max(abs(low), high) < (0.974 if factor == 1 else 0.955):
                continue
            negative = -low > high
            j, i = pt_low if negative else pt_high
            target = large[i : i + a, j : j + b]
            probe = 255 - img if negative else img
            check = confirm(probe, target)
            # Compression can erase high-frequency support. Keep the original
            # intensity gate, shift controls and spatial tests at a second scale.
            if check is None and factor == 1 and corr(probe, target) >= 0.974:
                check = confirm(cv.GaussianBlur(probe, (5, 5), 1),
                                cv.GaussianBlur(target, (5, 5), 1))
                if check:
                    valid = np.ones_like(target, dtype=bool)
                    if check_surroundings(probe, target, valid, valid)["shared_layout_risk"]:
                        continue
                    check["detail_filter"] = "Gaussian 5x5 sigma 1; inspect native pixels"
            if check is None:
                continue
            # Map centres exactly, including OpenCV's half-pixel resizing convention.
            M = (
                np.array(
                    [
                        [b / w, 0, j + (b / w - 1) / 2],
                        [0, a / h, i + (a / h - 1) / 2],
                        [0, 0, 1],
                    ]
                )
                @ T
            )
            corners = np.array(
                [
                    [0.0, 0.0],
                    [small.shape[1] - 1.0, 0.0],
                    [small.shape[1] - 1.0, small.shape[0] - 1.0],
                    [0.0, small.shape[0] - 1.0],
                ]
            )
            mapped = corners @ M[:2, :2].T + M[:2, 2]
            if not reverse:
                M = np.linalg.inv(M)
                corners, mapped = mapped, corners
            check.update(
                method="verified template containment",
                scale_small_to_large=factor,
                quarter_turns=k,
                mirrored_search=mirrored,
                template_score=float(low if negative else high),
                warning="Check labels, field identity, insets, shared controls and acquisition texture.",
            )
            return M[:2], corners.astype(np.float32), mapped.astype(np.float32), check


def translation_clone(x):
    """Vote on exact local displacements, then verify the original pixel overlap."""
    h, w = x.shape
    if min(w, h) < 80 or x.size > 1800000:
        return
    # Good corners supply coordinates rather than descriptors. Restrict to
    # high-variation patches and avoid ambiguous repetitive grid locations.
    points = cv.goodFeaturesToTrack(x, 4500, 0.001, 2, blockSize=5)
    if points is None:
        return
    groups = {}
    for u, v in points.reshape(-1, 2).astype(int):
        if min(u, v, w - 1 - u, h - 1 - v) < 6:
            continue
        patch = x[v - 5 : v + 6, u - 5 : u + 6]
        if np.ptp(patch) < 9 or len(np.unique(patch)) < 10:
            continue
        groups.setdefault(patch.tobytes(), []).append((int(u), int(v)))
    votes = {}
    for group in groups.values():
        if len(group) != 2:
            continue
        (j, i), (v, u) = sorted(group)
        if max(abs(j - v), abs(i - u)) < 38:
            continue
        votes.setdefault((v - j, u - i), []).append((j, i))
    for (dx, dy), pts in sorted(votes.items(), key=lambda z: -len(z[1]))[:5]:
        if len(pts) < 4:
            break
        # Connected equal patch, excluding uniform regions and any overlap.
        l, t = max(0, -dx), max(0, -dy)
        r, b = min(w, w - dx), min(h, h - dy)
        a = x[t:b, l:r]
        v = x[t + dy : b + dy, l + dx : r + dx]
        ker = np.ones((7, 7), np.uint8)
        mask = cv.erode(
            (a == v).astype("uint8"), ker, borderType=cv.BORDER_CONSTANT, borderValue=0
        )
        mask[cv.dilate(a, ker) - cv.erode(a, ker) < 4] = 0
        n, lab, stats, _ = cv.connectedComponentsWithStats(mask, 8)
        if n < 2:
            continue
        for label in np.argsort(stats[1:, 4])[::-1][:3] + 1:
            u, vv, ww, hh, size = map(int, stats[label])
            if min(ww, hh) < 36 or size < 0.65 * ww * hh or size < 2000:
                continue
            if ww > abs(dx) and hh > abs(dy):
                continue
            i = t + vv
            j = l + u
            if sum(j <= p < j + ww and i <= q < i + hh for p, q in pts) < 4:
                continue
            check = confirm(
                x[i : i + hh, j : j + ww], x[i + dy : i + hh + dy, j + dx : j + ww + dx]
            )
            if not check:
                continue
            p = np.array(
                [[j, i], [j + ww - 1, i], [j + ww - 1, i + hh - 1], [j, i + hh - 1]],
                np.float32,
            )
            check.update(
                method="local translation", corner_votes=len(pts), component_pixels=size
            )
            return (
                np.array([[1.0, 0.0, dx], [0.0, 1.0, dy]]),
                p,
                p + np.float32([dx, dy]),
                check,
            )


def lane_vectors(x, n):
    if x.shape[0] < 28 or x.shape[1] < n * 12:
        return []
    blocks = np.array_split(x, n, axis=1)
    return [
        cv.resize(v[:, 1:-1], (40, 88), interpolation=cv.INTER_AREA) for v in blocks
    ]


def lane_links(a):
    """Match multiple distinct lanes across explicitly supplied blot strips."""
    n = a.args.lanes
    if not n or len(a.args.blot) < 2:
        return
    data = a.blot_previews
    stats = a.cover["lane comparisons"] = dict(pairs=0, orientations=0, lanes=n)
    for (la, x), (lb, y) in combinations(data.items(), 2):
        if stats["pairs"] >= 256:
            a.skip("blot", "pairs", "256 strip pairs reached.")
            return
        A = lane_vectors(x, n)
        B = lane_vectors(y, n)
        if not A or not B:
            a.skip(
                "blot", [la, lb], "Insufficient resolution to compare lane textures."
            )
            continue
        stats["pairs"] += 1
        best = []
        for flip in [False, True]:
            stats["orientations"] += 1
            V = [np.ascontiguousarray(b[:, ::-1]) if flip else b for b in B]
            L = [detail(b)[3:-3, 2:-2] for b in A]
            R = [detail(b)[3:-3, 2:-2] for b in V]

            def unit(z):
                k = np.stack(z).reshape(len(z), -1).astype(float)
                k -= k.mean(1, keepdims=True)
                return k / np.maximum(np.linalg.norm(k, axis=1, keepdims=True), 1.0e-8)

            score = unit(L) @ unit(R).T
            rows, cols = linear_sum_assignment(-score)
            matches = []
            for i, j in zip(rows, cols):
                if (
                    score[i, j] < 0.94
                    or min(np.std(L[i]), np.std(R[j])) < 1.2
                    or corr(A[i], V[j]) < 0.96
                ):
                    continue
                if np.sum(score[i] > 0.93) != 1 or np.sum(score[:, j] > 0.93) != 1:
                    continue
                shifts = [corr(L[i][6:], R[j][:-6]), corr(L[i][:-6], R[j][6:])]
                if max(shifts) > score[i, j] - 0.18:
                    continue
                matches.append(
                    dict(
                        lane_A=int(i) + 1,
                        lane_B=int(j) + 1,
                        detail_r=float(score[i, j]),
                        shifted=shifts,
                        mirrored=flip,
                    )
                )
            if len(matches) > len(best):
                best = matches
        if len(best) >= 2:
            a.hit(
                "blot / distinct lane matches",
                [la, lb],
                dict(
                    n=len(best),
                    lanes=n,
                    matches=best,
                    condition="Verify the same lane count, cut boundaries, protein identity, loading controls and disclosure on the uncropped strips.",
                ),
            )


def check_surroundings(aligned, target, valid, inliers):
    """Describe support outside sharp outlines. This diagnostic changes review order only.

    Text, axes, a mask and a common design can align over unrelated observations.
    In large flat areas, test whether fine local intensity variation also agrees.
    Lossy compression, background removal and resampling can destroy this support.
    """
    overlap = cv.erode(valid.astype("uint8"), np.ones((9, 9), "uint8")).astype(bool)
    area = int(overlap.sum())
    report = dict(
        overlap_pixels=area, flat_pixels=0, flat_detail_r=None, shared_layout_risk=False
    )
    if area < 700:
        return report

    def flat(x):
        kernel = np.ones((7, 7), "uint8")
        return cv.morphologyEx(x, cv.MORPH_GRADIENT, kernel) <= 15

    quiet = overlap & flat(aligned) & flat(target)
    support = int(quiet.sum())
    report["flat_pixels"] = support
    q = float((inliers & overlap).sum() / area)
    report["aligned_hull_share"] = q
    if support < max(400, 0.45 * area):
        return report
    # Keep the residual filter entirely inside the seven-pixel mask. Wider
    # smoothing kernels let the common edges bleed into nominal background.
    def local_noise(x):
        return cv.Laplacian(x, cv.CV_32F, ksize=1)[quiet]
    a, b = local_noise(aligned), local_noise(target)
    if min(a.std(), b.std()) > 0.18:
        report["flat_detail_r"] = r = corr(a, b)
        risk = abs(r) < 0.12
    else:
        # Constant backgrounds contain no independent detail. A very local
        # feature match is worth reviewing as a potential legend or inset.
        risk = q < 0.15
    if risk:
        report.update(
            shared_layout_risk=True,
            context_warning=(
                "The alignment has little support in flat regions. Check common labels, axes, scale bars, processing and acquisition noise before inferring field reuse."
            ),
        )
    return report


def artwork_check(a, b, valid):
    """Test for independent content away from matched high-contrast outlines.

    Only used after a flat-noise warning. An uncertain result keeps the alert.
    Thresholds concern 8-bit display planes, never original intensities.
    """
    valid = cv.erode(valid.astype('uint8'),np.ones((9,9),'uint8')).astype(bool)
    def edge(x):
        return cv.morphologyEx(x,cv.MORPH_GRADIENT,np.ones((3,3),'uint8'))
    # Interpolation attenuates the warped edge. Require half-scale contrast
    # in one plane, a quarter-scale at the same position in both.
    ga,gb=edge(a),edge(b)
    ink = (np.maximum(ga,gb)>=128) & (np.minimum(ga,gb)>=64) & valid
    area = int(valid.sum())
    result = dict(reject=False,sharp_pixels=int(ink.sum()))
    if area < 4096 or result['sharp_pixels']<64:
        return result
    keep=valid & (cv.dilate(ink.astype('uint8'),np.ones((11,11),'uint8'))==0)
    count=int(keep.sum())
    result.update(retained_pixels=count,overlap_pixels=area)
    if count < area*.5:
        return result
    # A genuine small patch outside the common ink vetoes suppression.
    x,y=detail(a),detail(b)
    def support(mask):
        p,q=a[mask],b[mask]
        return abs(corr(p,q)),abs(corr(x[mask],y[mask]))
    if min(a[keep].std(),b[keep].std())<2:
        return result
    r,h=support(keep)
    result.update(outside_r=r,outside_detail_r=h)
    if max(r,h)>=.30:
        return result
    for iy in np.array_split(np.arange(a.shape[0]),4):
        for ix in np.array_split(np.arange(a.shape[1]),4):
            sl=np.s_[iy[0]:iy[-1]+1,ix[0]:ix[-1]+1]
            mask=keep[sl]
            if mask.sum()<256: continue
            if max(abs(corr(v[sl][mask],w[sl][mask])) for v,w in ((a,b),(x,y)))>=.68:
                result['local_support']=True
                return result
    # A small shared region can straddle all four tiles. Look for fine
    # texture in overlapping windows away from sharp edges before rejecting.
    quiet=keep & (ga<=15) & (gb<=15)
    def window(z):
        return cv.boxFilter(z,cv.CV_64F,(32,32),normalize=False,
                            borderType=cv.BORDER_CONSTANT)[::16,::16]
    n=window(quiet.astype('uint8'))
    if np.any(n>=256):
        u,v=[cv.Laplacian(im,cv.CV_32F,ksize=1)*quiet for im in (a,b)]
        su,sv=window(u),window(v)
        safe=np.maximum(n,1)
        vu=window(u*u)-su*su/safe
        vv=window(v*v)-sv*sv/safe
        ok=(n>=256)&(vu>n*.18**2)&(vv>n*.18**2)
        if np.any(ok):
            scores=(window(u*v)-su*sv/safe)[ok]/np.sqrt(vu[ok]*vv[ok])
            peak=float(np.max(np.abs(scores)))
            result["peak_texture_r"]=peak
            if peak>=.68:
                result["local_support"]=True
                return result
    result.update(reject=True,reason="No supporting field match outside common sharp outlines. Review independently if a localized reuse is suspected.")
    return result
