"""Demote small corner-only matches. Preserve alternate transforms and raw evidence."""
from collections import defaultdict


def corner(box, w, h):
    x, y, r, b = box
    if not 0 <= x < r <= w or not 0 <= y < b <= h:
        return False
    return (
        (x >= 0.52 * w or r <= 0.48 * w)
        and (y >= 0.62 * h or b <= 0.38 * h)
        and (r - x) * (b - y) <= 0.14 * w * h
        and (r >= 0.88 * w or x <= 0.12 * w)
        and (b >= 0.85 * h or y <= 0.15 * h)
    )


def screen(images, hits):
    bypair = defaultdict(list)
    for k, h in enumerate(hits):
        bypair[tuple(sorted(h["labels"]))].append(k)
    retained = []
    deferred = []
    for pair, indices in bypair.items():

        def confined(k):
            h = hits[k]
            if len(h["regions"]) != 2:
                return False
            for name, reg in zip(h["labels"], h["regions"]):
                fn, lab, kind, x, y, r, b = images[int(name)]
                if kind != "field" or not corner(reg, r - x, b - y):
                    return False
            return True

        # A separate alignment outside the corner always preserves the pair.
        (deferred if all(map(confined, indices)) else retained).append(indices)
    return retained, deferred
