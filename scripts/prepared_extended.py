"""Extra candidate checks on validated prepared inputs only."""
import cv2 as cv, numpy as np, pypdfium2 as pdf, itertools
import round_fields as rf

cv.setNumThreads(1)


def well(z):
    a = cv.resize(z, (88, 88), interpolation=cv.INTER_AREA)
    h = cv.GaussianBlur(a, (3, 3), 0.55) - cv.GaussianBlur(a, (0, 0), 2.4)
    h[(rf.xx - rf.cen) ** 2 + (rf.yy - rf.cen) ** 2 > (88 * 0.437) ** 2] = 0
    s = h[rf.disc].std()
    if s >= 1:
        return np.clip(h, -6 * s, 6 * s)


def infer_period(z, span, rate):
    # Each series has a horizontal baseline. Combine across series to recover weak bars.
    ink = z < 120
    ink[ink.mean(1) > 0.55] = False
    profile = ink.sum(0)
    edge = np.diff(np.r_[0, (profile >= 3).astype(int), 0])
    centers = [
        (a + b - 1) / 2
        for a, b in zip(np.flatnonzero(edge == 1), np.flatnonzero(edge == -1))
        if b - a >= 2
    ]
    if len(centers) < 6:
        return None
    delta = np.diff(centers)
    step = float(np.median(delta))
    supported = int(np.sum(abs(delta - step) < max(1.5, step * 0.16)))
    if step <= 2 or supported < 0.6 * len(delta):
        return None
    observed = span * step / z.shape[1]
    expected = 1000 / rate
    return dict(
        centers=centers,
        spacing=step,
        ns=observed,
        period=expected,
        flag=bool(abs(observed / expected - 1) > 0.12),
    )


def bridges(edges):
    adj = {}
    for i, j, deg in edges:
        adj.setdefault(i, {})[j] = deg
        adj.setdefault(j, {})[i] = -deg
    for i in adj:
        for k in adj[i]:
            for j in adj[k]:
                if i < j and j not in adj[i]:
                    yield i, j, (adj[i][k] + adj[k][j]) % 360, k


def verify(a, b, angle):
    h = rf.align(a, b)
    if h:
        h["pass"] = (
            h["orientation"] == "direct"
            and abs((h["angle_ccw"] - angle + 180) % 360 - 180) < 10
            and h["fine"] > 0.48
            and sorted(h["sectors"])[1] > 0.28
            and h["fine"] - h["displaced"] > 0.32
        )
    return h


import re, functools
from scipy.signal import find_peaks


def corr(a, b):
    a = a - a.mean()
    b = b - b.mean()
    return float((a * b).sum() / max(0.0001, np.linalg.norm(a) * np.linalg.norm(b)))


def hp(x):
    return x - cv.GaussianBlur(x, (0, 0), 2.2)


def strip(x):
    y, xw = x.shape
    z = cv.resize(
        x[max(1, y // 9) : y - max(1, y // 9), 2:-2],
        (90, 32),
        interpolation=cv.INTER_CUBIC,
    )
    return z


def scorestrip(a, b):
    out = []
    p = a[5:-5, 10:-10]
    for rot in [0, 2]:
        z = np.rot90(b, rot)
        best = (-2, None)
        for w in (76, 82, 86, 90, 94, 100, 106):
            for h in (29, 33, 37):
                y = cv.resize(z, (w, h), interpolation=cv.INTER_CUBIC)
                _, s, _, (u, v) = cv.minMaxLoc(
                    cv.matchTemplate(y, p, cv.TM_CCOEFF_NORMED)
                )
                if s > best[0]:
                    best = (s, (y[v : v + 22, u : u + 70], w, h, u, v))
        s, (t, w, h, u, v) = best
        hp1, hp2 = hp(p), hp(t)
        detail = corr(hp1, hp2)
        slopes = corr(np.diff(p, axis=1), np.diff(t, axis=1))
        cross = corr(p - p.mean(1, keepdims=True), t - t.mean(1, keepdims=True))
        halves = min(corr(hp1[:, j : j + 35], hp2[:, j : j + 35]) for j in [0, 35])
        out.append(
            [
                round(0.25 * s + 0.25 * detail + 0.2 * slopes + 0.3 * cross, 4),
                rot * 90,
                *[round(x, 3) for x in (s, detail, slopes, cross, halves)],
                w,
                h,
                u,
                v,
            ]
        )
    return sorted(out, reverse=True)


def wellscore(a, b):
    def part(z):
        return hp(cv.resize(z, (72, 72), interpolation=cv.INTER_CUBIC))

    x = part(a)
    y = part(b)
    p = x[17:-17, 17:-17]
    best = [-2]
    for k in range(4):
        for size in (66, 69, 72, 75, 78):
            z = cv.resize(np.rot90(y, k), (size, size))
            _, m, _, (u, v) = cv.minMaxLoc(
                cv.matchTemplate(z[7:-7, 7:-7], p, cv.TM_CCOEFF_NORMED)
            )
            if m > best[0]:
                dx = u + 7
                dy = v + 7
                t = z[dy : dy + 38, dx : dx + 38]
                subs = sorted(
                    corr(p[r : r + 19, s : s + 19], t[r : r + 19, s : s + 19])
                    for r in [0, 19]
                    for s in [0, 19]
                )
                best = [m, k * 90, size, dx, dy, subs]
    return best


def fieldscore(a, b):
    def feat(z):
        y, x = z.shape
        z = z[2 : y - max(4, y // 5), 2 : x - 2]
        return hp(cv.resize(z, (76, 52), interpolation=cv.INTER_CUBIC))

    x, y = feat(a), feat(b)
    best = [-2]
    for p, q in [(x, y), (y, x)]:
        for k in (0, 1):
            j = 2 + 40 * k
            patch = p[6:-6, j : j + 32]
            for w in (72, 76, 80):
                z = cv.resize(q, (w, 52))
                _, m, _, (u, v) = cv.minMaxLoc(
                    cv.matchTemplate(z, patch, cv.TM_CCOEFF_NORMED)
                )
                if m > best[0]:
                    t = z[v : v + 40, u : u + 32]
                    best = [
                        m,
                        int(p is y),
                        j,
                        u,
                        v,
                        w,
                        sorted(
                            corr(
                                patch[r : r + 20, s : s + 16], t[r : r + 20, s : s + 16]
                            )
                            for r in (0, 20)
                            for s in (0, 16)
                        ),
                    ]
    return best


def bars(im):
    # Group filled colored bars sharing a baseline. Retain visible cap extents.
    rgb = im.astype("int16")
    mask = np.uint8((rgb.max(2) - rgb.min(2) > 65) & (rgb.min(2) < 150))
    candidates = []
    for x, y, w, h, area in cv.connectedComponentsWithStats(mask)[2][1:]:
        if 7 <= w <= im.shape[1] / 6 and h >= 9 and area > 0.90 * w * h:
            u = im[y : y + h, x : x + w]
            color = u[h // 2, w // 2].tolist()
            candidates.append((int(x), int(y), int(w), int(h), color))
    groups = []
    for a in sorted(candidates):
        x, y, w, h, color = a
        peers = [
            z
            for z in candidates
            if abs(z[1] + z[3] - y - h) <= 2
            and abs(z[2] - w) <= 2
            and x <= z[0] < x + 6 * w
        ]
        if len(peers) < 2:
            continue
        peers.sort()
        if any(b[0] - a[0] > 2 * w for a, b in zip(peers, peers[1:])):
            continue
        if max(z[3] for z in peers) < w:
            continue
        groups.append(peers)
    return groups


def chartmatches(im):
    groups = bars(im)
    out = []
    for a, b in itertools.combinations(groups, 2):
        if len(a) != len(b) or abs(a[0][1] - b[0][1]) < 20:
            continue
        if any(
            abs(u[2] - v[2]) > 2
            or abs(u[3] - v[3]) > 2
            or max(abs(x - y) for x, y in zip(u[4], v[4])) > 32
            for u, v in zip(a, b)
        ):
            continue
        if len(set(tuple(z[-1]) for z in a)) < 2:
            continue
        if abs(a[-1][0] - a[0][0] - b[-1][0] + b[0][0]) > 6:
            continue
        out.append([[z[:4] for z in g] for g in (a, b)])
    return out


def groups(mask):
    d = np.diff(np.r_[0, mask.astype(int), 0])
    return [
        (int(a), int(b))
        for a, b in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1))
    ]


def frames(g):
    h, w = g.shape
    lines = groups((g < 120).sum(0) > h * 0.6)
    return [(l[1], r[0]) for l, r in zip(lines, lines[1:]) if r[0] - l[1] > w * 0.12]


def figid(n):
    m = re.search(r"(?:^Fig|_Fig|-f|-)(\d+)(?:_HTML)?\.(?:jpe?g|png|tiff?)$", n, re.I)
    return m[1] if m else ""


def numbers(m, article, files, leads):
    amounts = [r for r in m["rows"] if r[1] == "massdose"]
    for a, b in itertools.combinations(amounts, 2):
        if (
            a[3][2] == b[3][2]
            and {a[3][3], b[3][3]} == {"kg", "g"}
            and re.search(r"\b(mice|mouse)\b", article, re.I)
        ):
            leads.append(
                [
                    "body mass denominator differs by 1000 in mouse article; check species and intended per-weight unit",
                    a,
                    b,
                ]
            )
    # A repeated percentage alone is never confirmation.
    last = {}
    for h in re.finditer(
        r"R/R\s+([A-Za-z0-9 /-]{2,28}?)\s+(\S+)\s+I\s+ORR\s*\((\d+)%\)\s*\[\s*(\d+)\s*\]",
        article,
    ):
        key = h[2], h[3], h[4]
        if key in last and last[key] != h[1]:
            leads.append(
                [
                    "check identical response rate across distinct cohorts against original reference; equality may be valid",
                    last[key],
                    h[1],
                    key,
                ]
            )
        last[key] = h[1]
    for n, g in files.items():
        f = figid(n)
        if not f:
            continue
        rates = [
            r
            for r in m["rows"]
            if r[1] == "repeat"
            and r[3][-1] == "MHz"
            and re.search(r"\bF" + f + r"\b", r[0], re.I)
        ]
        axes = [
            r
            for r in m["nums"]
            if r[1] == "axis" and re.fullmatch(f + r"[a-z] ns", r[0], re.I)
        ]
        if rates and axes:
            boxes = frames(g)
            for r in axes:
                k = ord(r[0][len(f)].lower()) - 97
                if k >= len(boxes):
                    continue
                x, y = boxes[k]
                v = infer_period(
                    g[int(0.08 * len(g)) : int(0.86 * len(g)), x + 2 : y - 2],
                    max(r[3]) - min(r[3]),
                    rates[0][3][0],
                )
                if v and v["flag"]:
                    leads.append(
                        [
                            "bar pitch vs pulse period; verify one bin per pulse",
                            n,
                            r[0],
                            x,
                            y,
                            r[3],
                            rates[0],
                            v,
                        ]
                    )
    for a, b in itertools.combinations(
        [x for x in m["nums"] if x[1] == "dimension" and x[3][0] == "current"], 2
    ):
        if a[0][:-1] == b[0][:-1] and a[3][1] != b[3][1] and a[0] != b[0]:
            aa = [
                x for x in m["nums"] if x[0].startswith(a[0] + " y") and x[1] == "axis"
            ]
            if aa:
                leads.append(
                    [
                        "current axis prefix cross-check; read adjacent logarithmic scale and confirm same device geometry and bias before interpreting",
                        a,
                        b,
                        aa,
                    ]
                )


def lanecheck(m, i, z):
    label = str(m["images"][i][1])
    matches = []
    if not label.strip():
        return matches
    for r in m["rows"]:
        if r[1] != "lanes" or label.split()[0].lower() != r[0].split()[0].lower():
            continue
        labels, prior = r[3]
        n = len(labels)
        if not n:
            continue
        p = z[len(z) // 4 : -len(z) // 4].mean(0)
        p = cv.GaussianBlur(p.reshape(1, -1), (5, 1), 1.0).ravel()
        peaks, _ = find_peaks(
            -p, prominence=max(5, np.ptp(p) * 0.2), distance=max(2, len(p) / n * 0.56)
        )
        spacing = np.diff(peaks)
        if (
            len(peaks) >= 5
            and len(peaks) != n
            and spacing.std() < spacing.mean() * 0.18
        ):
            matches.append([r[0], labels, peaks.tolist()])
    return matches


def extended(d, paths, previous, linked_gaps):
    leads = []
    gaps = []

    def valid(rows, errors):
        skip = {int(a[0]) for a in errors}
        return [
            r
            for i, r in enumerate(rows)
            if i not in skip
            and len(r) == 4
            and isinstance(r[0], str)
            and r[0].strip()
            and r[3]
        ]

    m = dict(
        images=d["images"],
        rows=valid(d.get("linked", []), linked_gaps),
        # Two valid endpoints still support a span, even without a tick-spacing test.
        nums=valid(d["numbers"], [g for g in previous["numberGaps"]
                   if not (g[1].startswith("Need at least three ticks")
                           and len(d["numbers"][g[0]][3]) == 2)]),
    )
    files = {}
    for n in sorted(
        set(d.get("charts", []) + d.get("figures", []) + [r[0] for r in m["images"]])
    ):
        im = cv.imread(str(paths[n]), cv.IMREAD_COLOR | cv.IMREAD_IGNORE_ORIENTATION)
        if im is None:
            gaps.append([n, "Chart image unreadable"])
            continue
        if figid(n):
            files[n] = cv.cvtColor(im, cv.COLOR_BGR2GRAY)
        for a, b in chartmatches(im):
            leads.append(
                [
                    "matching colored bar heights and widths; compare labels and uncertainties",
                    n,
                    a,
                    b,
                ]
            )
    article = ""
    if "article" in d:
        try:
            raw = paths[d["article"]].read_bytes()
            encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
            text = raw.decode(encoding)
            if "\x00" in text or not text.strip():
                raise ValueError("Empty or ambiguous article text")
            article = text
        except (ValueError, OSError) as exc:
            gaps.append(["article", "Text checks skipped. Use UTF-8 or BOM-marked UTF-16. " + str(exc)])
    try:
        numbers(m, article, files, leads)
    except (TypeError, ValueError, IndexError, ZeroDivisionError, cv.error) as e:
        gaps.append(["extended numbers", str(e)])
    blobs = {}
    items = {"field": {}, "band": {}, "well": {}}
    for i, (n, l, t, x, y, r, b) in enumerate(m["images"]):
        if t not in items:
            continue
        if n not in blobs:
            blobs[n] = cv.imread(
                str(paths[n]), cv.IMREAD_GRAYSCALE | cv.IMREAD_IGNORE_ORIENTATION
            )
        if (
            blobs[n] is None
            or not 0 <= x < r <= blobs[n].shape[1]
            or not 0 <= y < b <= blobs[n].shape[0]
        ):
            gaps.append([i, "Unreadable panel or invalid bounds"])
            continue
        z = np.float32(blobs[n][y:b, x:r])
        if min(z.shape) < 10:
            continue
        if t == "band":
            lane = lanecheck(m, i, z)
            if lane:
                leads.append(
                    [
                        "lane count vs printed labels; order of groups must be checked",
                        i,
                        lane,
                    ]
                )
            items[t][i] = strip(z)
        elif t == "well":
            items[t][i] = z
        elif (
            min(z.shape) >= 32
            and max(z.shape) <= 160
            and z.mean() > 135
            and z.std() > 4
        ):
            items[t][i] = z
    counts = {}
    logs = []
    for kind, bank in items.items():
        counts[kind] = 0
        for i, j in itertools.combinations(bank, 2):
            n, l, t, x, y, r, b = m["images"][i]
            f, ll, _, u, v, s, w = m["images"][j]
            if (
                not 0.66 < (r - x) / (s - u) < 1.5
                or not 0.65 < (b - y) / (w - v) < 1.54
            ):
                continue
            if n == f and min(r, s) > max(x, u) and min(b, w) > max(y, v):
                continue
            if kind == "field" and (
                f != n or abs(bank[i].mean() - bank[j].mean()) > 22
            ):
                continue
            counts[kind] += 1
            if kind == "band":
                a, c = scorestrip(bank[i], bank[j])
                sc, ang, signal, detail, slope, cross, halves = a[:7]
                if (
                    sc >= 0.87
                    and signal >= 0.935
                    and slope >= 0.54
                    and halves >= 0.53
                    and cross >= 0.89
                    and detail >= 0.82
                ):
                    leads.append(
                        [
                            "strip alignment; angle applied to second, score and component correlations",
                            i,
                            j,
                            a,
                        ]
                    )
            elif kind == "field":
                a = fieldscore(bank[i], bank[j])
                if a[0] > 0.47 and a[-1][0] > 0.28 and a[-1][1] > 0.37:
                    leads.append(
                        [
                            "interior field shift excluding footer; score, reverse, source x, target x/y, width, local support",
                            i,
                            j,
                            a,
                        ]
                    )
            else:
                a = wellscore(bank[i], bank[j])
                if a[0] > 0.42 and a[-1][1] > 0.23 and a[-1][2] > 0.4:
                    leads.append(
                        [
                            "well interior, angle applied to second, verify spot pattern",
                            i,
                            j,
                            a,
                        ]
                    )
    edges = [
        (*map(int, h["labels"]), h["angle_ccw"])
        for h in previous["hits"]
        if h.get("method") == "round field interior" and h["orientation"] == "direct"
    ]
    docs = [paths[n] for n in d.get("supplements", [])]

    @functools.lru_cache(None)
    def plate(i):
        n, l, t, x, y, r, b = m["images"][i]
        a = blobs[n]
        if n.startswith("derived/"):
            idx = re.search(r"-(\d+)\.png$", n)
            if not idx or len(docs) != 1:
                return
            with pdf.PdfDocument(str(docs[0])) as doc:
                page = doc[int(idx[1]) - 1]
                h = np.asarray(page.render(scale=3).to_pil().convert("L"))
                x, r = [round(k * h.shape[1] / a.shape[1]) for k in (x, r)]
                y, b = [round(k * h.shape[0] / a.shape[0]) for k in (y, b)]
                a = h
        z = well(np.float32(a[y:b, x:r]))
        if z is not None:
            return str(i), [x, y, r, b], z

    for i, j, theta, k in bridges(edges):
        try:
            a, b = plate(i), plate(j)
        except Exception as e:
            gaps.append([[i, j], str(e)])
            continue
        if not a or not b:
            gaps.append([[i, j], "No unique readable well source"])
            continue
        if a and b:
            h = verify(a, b, theta)
            if h and h["pass"]:
                leads.append(
                    ["verified missing well link, angle first to second", i, j, k, h]
                )
    return dict(leads=leads, counts=counts, gaps=gaps)
