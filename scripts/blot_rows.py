"""Bounded second pass on short Western blot rows, in original figure coordinates.

These are review leads. A repeated loading control can be legitimate. Shape
alone, especially a single dark band, is insufficient to establish reuse.
"""
import cv2 as cv
import numpy as np

MAX_ROWS = 200
MAX_PAIRS = 240
MAX_RESULTS = 5
SIZE = (96, 24)


def empty():
    return dict(boxes={}, omitted=0, candidates=0, tested=0, qualified=0, added=0)


def overlap(a, b):
    x, y, r, t = a
    u, v, s, w = b
    common = max(0, min(r, s)-max(x, u))*max(0, min(t, w)-max(y, v))
    return common / max(1, min((r-x)*(t-y), (s-u)*(w-v)))


def trim(z):
    # Ignore narrow printed frames and margins when comparing the actual bands.
    n = min(4, len(z)//5)
    for i in range(n):
        if (z[i] < 80).mean() < .86 and (z[i] > 248).mean() < .93:
            return i
    return n


def rectangles(contours, gray):
    for c in contours:
        x, y, w, h = cv.boundingRect(c)
        if not 32 <= w <= 1600 or not 9 <= h <= 260 or w < h:
            continue
        if cv.contourArea(c) < .78*(w-1)*(h-1):
            continue
        yield x, y, w, h
        # Adjacent rows may share a single frame. Split at a bright valley
        # between two dark profiles with adequate support on either side.
        if h < 23 or w/h > 4:
            continue
        profile = gray[y+2:y+h-2, x+3:x+w-3].mean(axis=1)
        n = len(profile)
        split = n//3 + int(np.argmax(profile[n//3:2*n//3]))
        if min(profile[split]-profile[:split].min(), profile[split]-profile[split:].min()) >= 12:
            yield x, y, w, split+2
            yield x, y+split+2, w, h-split-2


def collect(rgb, name, scope, remaining):
    gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
    found = []
    boxes = scope['boxes'][name] = []
    if not remaining or gray.size > 12_000_000:
        scope['omitted'] += 1
        return found
    for threshold in (245, 235, 225, 250, 190, 145, 105, 75):
        contours = cv.findContours(cv.threshold(gray, threshold, 255, cv.THRESH_BINARY_INV)[1],
                                   cv.RETR_LIST, cv.CHAIN_APPROX_SIMPLE)[0]
        for x, y, w, h in rectangles(contours, gray):
            if not (32 <= w <= 1600 and 9 <= h <= 175 and 1.65 <= w/h <= 22):
                continue

            patch = gray[y:y+h, x:x+w]
            b = [x+trim(patch.T), y+trim(patch), x+w-trim(patch.T[::-1]), y+h-trim(patch[::-1])]
            x, y, r, t = b
            if t-y < 7 or r-x < 28 or any(overlap(b, q) > .88 and
                    .76 < (r-x)*(t-y)/((q[2]-q[0])*(q[3]-q[1])) < 1.31 for q in boxes):
                continue
            patch = gray[y:t, x:r]
            if (patch > 248).mean() > .54 or (patch < 4).mean() > .35:
                continue
            if (np.ptp(rgb[y:t, x:r], axis=2) > 28).mean() > .06:
                continue
            view = cv.resize(patch.astype(np.float32), SIZE)
            middle = view[2:-2, 4:-4]
            profile = middle.mean(1)
            peak = int(profile.argmin())
            if not 1 <= peak < len(profile)-1 or middle.std() < 6:
                continue
            if profile.mean()-profile[peak] < .28*middle.std():
                continue
            if middle.mean(0).std() < .14*middle.std():
                continue
            # A border can dominate both edge and residual scores.
            if any(np.mean(edge < 90) > .83 for edge in (patch[0], patch[-1], middle[0], middle[-1])):
                continue
            boxes.append(b)
            found.append((name, b, view))
            if len(found) >= min(80, remaining):
                scope['omitted'] += 1
                return found
    return found


def detail(z):
    return z - cv.GaussianBlur(z, (7, 7), 1.4)


def corr(a, b):
    if min(a.std(), b.std()) < .01:
        return 0.
    return float(cv.matchTemplate(a, b, cv.TM_CCOEFF_NORMED)[0, 0])


def align(a, b):
    # Small changes in aspect ratio and position arise from figure layout.
    # Fit on the interior. Check detail in both halves and against shifted crops.
    p = a[4:-4, 6:-6]
    hp = detail(p)
    best = None
    for width in (96, 90, 102):
        for height in (24, 19, 29):
            z = cv.copyMakeBorder(cv.resize(b, (width, height)), 4, 4, 5, 5, cv.BORDER_REPLICATE)
            _, value, _, (x, y) = cv.minMaxLoc(cv.matchTemplate(z, p, cv.TM_CCOEFF_NORMED))
            if value < .86 or x < 2 or y < 1 or x+84 > z.shape[1]-2 or y+16 >= z.shape[0]:
                continue
            q = z[y:y+16, x:x+84]
            hq = detail(q)
            fine = corr(hp, hq)
            # Compare changes along the lane axis. High contrast between
            # bands and background alone makes unrelated rows look similar.
            slope = corr(cv.Sobel(p, cv.CV_32F, 1, 0), cv.Sobel(q, cv.CV_32F, 1, 0))
            rank = .40*value + .32*fine + .28*slope
            if best is not None and best['rank'] >= rank:
                continue
            shift = max(corr(hp, detail(np.roll(q, delta, axis=1))) for delta in (-4, 4))
            halves = [corr(hp[:, k:k+42], hq[:, k:k+42]) for k in (0, 42)]
            best = dict(rank=rank, slope=slope, signal=value, detail=fine, halves=halves,
                        shifted_detail=shift, resized=[width, height], offset=[x-5, y-4])
    return best


def search(rows, scope, previous):
    if len(rows) < 2:
        return []
    # Rank cheaply before affine refinement. Limit both rows and comparisons per paper.
    stack = np.stack([a for _, _, a in rows])
    features = cv_features(stack)
    candidates = []
    for orientation, view in enumerate((stack, stack[:, :, ::-1], stack[:, ::-1], stack[:, ::-1, ::-1])):
        sim = features @ cv_features(view).T
        for i, j in zip(*np.where(np.triu(sim >= .67, 1))):
            left, a, _ = rows[i]
            right, b, _ = rows[j]
            if left == right and overlap(a, b) > .05:
                continue
            if not (.48 < (a[2]-a[0])/(b[2]-b[0]) < 2.1 and .4 < (a[3]-a[1])/(b[3]-b[1]) < 2.5):
                continue
            candidates.append((float(sim[i,j]), int(i), int(j), orientation))
    scope['candidates'] = len(candidates)
    scope['omitted'] += max(0, len(candidates)-MAX_PAIRS)
    hits = []
    for _, i, j, mode in sorted(candidates, reverse=True)[:MAX_PAIRS]:
        left, a, u = rows[i]
        right, b, v = rows[j]
        scope['tested'] += 1
        h = align(u, (v, v[:, ::-1], v[::-1], v[::-1, ::-1])[mode])
        if not h or h['signal'] < .965 or h['detail'] < .80 or h['slope'] < .78:
            continue
        if h['detail'] - h['shifted_detail'] < .14:
            continue
        if min(h['halves']) < .45 and h['signal'] < .985:
            continue
        h.update(labels=[left, right], regions=[a, b], method='blot row detail',
                 orientation=['direct', 'horizontal', 'vertical', '180'][mode])
        hits.append(h)
    # Two distinct, consistently spaced bands can support the same row
    # even if a contrast change weakens whole-row intensity correlation.
    # Return only the supported span, never extrapolate to other lanes.
    hits.sort(key=lambda h: -h['rank'])
    groups = linked_bands(hits[:MAX_PAIRS])
    hits = groups + [h for h in hits if h['signal'] >= .98 and
                     h['detail'] >= .88 and h['slope'] >= .84
                     and (h['detail']-h['shifted_detail'] >= .20 or h['detail'] >= .95)]
    scope['qualified'] = len(hits)
    picked = []
    for h in sorted(hits, key=lambda x: -sum((b[2]-b[0])*(b[3]-b[1]) for b in x['regions'])):
        # A partial patch from the original pass must not suppress evidence
        # spanning the entire strip. Keep grouping nested NEW leads together.
        if any(same_pair(h, x, comparable=True) for x in previous):
            continue
        if any(same_pair(h, x) for x in picked):
            continue
        picked.append(h)
    picked.sort(key=lambda h: -h['rank'])
    picked = picked[:MAX_RESULTS]
    scope['added'] = len(picked)
    return picked


def linked_bands(hits):
    links = []
    for i, h in enumerate(hits):
        if h['orientation'] != 'direct':
            continue
        for q in hits[i+1:]:
            if q['orientation'] != 'direct':
                continue
            if max(m['detail']-m['shifted_detail'] for m in (h,q)) < .20:
                continue
            a, b = h['regions']
            c, d = q['regions']
            if h['labels'] == q['labels'][::-1] and h['labels'] != q['labels']:
                c, d = d, c
            elif h['labels'] != q['labels']:
                continue
            if not neighbors(a, c) or not neighbors(b, d):
                continue
            # Preserve order and require the two translations to agree.
            dx, dy = c[0]-a[0], d[0]-b[0]
            if dx*dy <= 0 or abs(dx-dy) > .18*max(abs(dx),abs(dy)):
                continue
            if abs((c[1]-a[1])-(d[1]-b[1])) > .2*max(a[3]-a[1], b[3]-b[1]):
                continue
            regions = [union(a,c), union(b,d)]
            if h['labels'][0] == h['labels'][1] and overlap(*regions) > 0:
                continue
            links.append(dict(labels=h['labels'], regions=regions, method='paired lane detail',
                              rank=min(h['rank'],q['rank']), support=[h,q]))
    return sorted(links,key=lambda x:-x['rank'])


def neighbors(a, b):
    w = max(a[2]-a[0], b[2]-b[0])
    delta = abs(a[0]-b[0])
    return (overlap(a,b) < .05 and .65*w < delta < 1.65*w
            and abs(a[1]-b[1]) < .23*max(a[3]-a[1],b[3]-b[1])
            and .6 < (a[3]-a[1])/(b[3]-b[1]) < 1.67)


def union(a, b):
    return [min(a[0],b[0]), min(a[1],b[1]), max(a[2],b[2]), max(a[3],b[3])]


def cv_features(stack):
    v = np.stack([cv.resize(z[3:-3, 5:-5], (32, 10), interpolation=cv.INTER_AREA) for z in stack])
    v = v.reshape(len(stack), -1)
    v -= v.mean(axis=1, keepdims=True)
    return v / np.maximum(1e-6, np.linalg.norm(v, axis=1, keepdims=True))


def comparable_area(a, b):
    area = lambda z: (z[2]-z[0])*(z[3]-z[1])
    return min(area(a), area(b)) >= .75*max(area(a), area(b))


def same_pair(a, b, comparable=False):
    if len(b.get('regions', [])) != 2 or len(b.get('labels', [])) != 2:
        return False
    return any(all(a['labels'][j] == b['labels'][j ^ rev] and
                   (not comparable or comparable_area(a['regions'][j], b['regions'][j ^ rev])) and
                   overlap(a['regions'][j], b['regions'][j ^ rev]) > .75
                   for j in (0, 1)) for rev in (0, 1))
