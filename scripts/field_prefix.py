"""Screen short numerical spans with unused check positions and disjoint support.

Search only declared statistical reference streams. Lookup and parameter
selection never use the last check positions. Each run is a screening exercise,
not a prospective test or a conclusion about the origin of a measurement.
"""
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.spatial import cKDTree

import java_reference
from field_index import COMMON, R_MODELS, get_bank
from field_quantize import feasible
from field_series import corr, disjoint, ols, simple
from replay_fit import step
from seed_index import expanded

SPANS = 12000
PROPOSALS = 12000
RECORDS = 300
MAX_WIDTH = 96
NEIGHBORS = 8
PARTNERS = 256
# Retrieval distances on unit vectors. Exact source-unit checks follow lookup.
DISTANCES = {4: .002, 5: .012, 6: .018}


@dataclass(frozen=True)
class Block:
    model: str
    seeds: tuple
    values: np.ndarray
    depth: int


@lru_cache(maxsize=1)
def blocks():
    """Reuse the existing seed schedule and reference values without extending
    any of the older search grids. Only the two Java streams are new.
    """
    bank = get_bank()
    result = []
    for item in bank.refs:
        if item["tier"] == "deep" or item["model"] not in (
                *R_MODELS, "numpy.RandomState.normal", "numpy.RandomState.uniform"):
            continue
        n, start, keys = item["length"], item["start"], tuple(item["keys"])
        matrix = bank.values[start:start + len(keys)*n].reshape(len(keys), n)
        result.append(Block(item["model"], keys, matrix, 256 if item["tier"] == "core" else 1))
    calendar = tuple(sorted(set(expanded()) - set(COMMON)))
    for keys, n, depth in [(COMMON, 256 + MAX_WIDTH, 256), (calendar, 64, 1)]:
        uniform, normal = java_reference.draw(keys, n)
        result.extend((Block(java_reference.UNIFORM, keys, uniform, depth),
                       Block(java_reference.NORMAL, keys, normal, depth)))
    return tuple(result)


def unit(rows):
    centered = rows - rows.mean(axis=1, keepdims=True)
    return centered / np.maximum(1e-100, np.linalg.norm(centered, axis=1, keepdims=True))


@lru_cache(maxsize=3)
def lookup(width):
    positions = []
    vectors = []
    for group, block in enumerate(blocks()):
        # Four values leave very little shape information. Limit the 6-cell
        # search to the first 64 reference positions of common initializers.
        if width == 4 and block.depth == 1:
            continue
        if width == 4:
            anchors = np.arange(64)
        elif block.depth == 1:
            anchors = np.array([0, width])
        else:
            anchors = np.arange(block.depth + width)
        rows = np.repeat(np.arange(len(block.seeds)), len(anchors))
        offsets = np.tile(anchors, len(block.seeds))
        view = np.lib.stride_tricks.sliding_window_view(block.values, width, axis=1)
        vectors.append(unit(view[rows, offsets]))
        positions.append(np.column_stack((np.full_like(rows, group), rows, offsets)).astype("<i4"))
    return cKDTree(np.vstack(vectors), leafsize=32), np.vstack(positions)


def fit(x, y):
    """Choose a positive affine map from training cells alone."""
    span = float(np.ptp(y))
    if span < 1e-24 or len(np.unique(y)) < min(5, len(y)):
        return
    places = step(y)
    radius = max(float(np.max(np.abs(np.spacing(y)))) * 16, 1e-11 * span)
    if places is not None:
        radius = max(radius, .500001 * 10.**-places)
    if radius > (.001 if len(y) == 4 else .005) * span:
        return
    a, b = ols(x, y)
    if b <= 0 or not np.isfinite([a, b]).all():
        return
    choices = []
    for i, offset in enumerate(simple(a)):
        for j, scale in enumerate(simple(b)):
            if scale <= 0:
                continue
            error = float(np.max(abs(y - (offset + scale*x))))
            if error <= radius:
                choices.append((i+j, error, offset, scale))
    if choices:
        _, _, a, b = min(choices)
    else:
        pair = feasible(x, y, radius)
        if pair is None:
            return
        a, b = pair
    return float(a), float(b), radius, places


def assess(span, start, width, block, row, pos):
    """Validate every cell at the precision established by the lookup cells."""
    y = span.y
    n = len(y)
    offset = pos - start
    if offset < 0 or offset + n > block.values.shape[1]:
        return
    z = block.values[row, offset:offset+n]
    selection = slice(start, start + width)
    params = fit(z[selection], y[selection])
    if params is None:
        return
    a, b, tol, places = params
    err = np.abs(y - (a+b*z))
    ok = err <= tol
    if places is not None:
        ok &= abs(y - np.round(y, places)) <= abs(np.spacing(y))*8
    exceptions = np.flatnonzero(~ok)
    if not ok[selection].all() or len(exceptions) > int(n >= 12):
        return
    check = np.ones(n, dtype=bool)
    check[selection] = False
    correct = int(ok[check].sum())
    # The last cells participate in neither of the two possible lookups.
    # Separate these strict checks from the other cells outside the fitted map.
    split = width * (2 if n >= 12 else 1)
    withheld = int(ok[split:].sum())
    if withheld < 2:
        return
    shifted = corr(y[ok], np.roll(z, 1)[ok])
    aligned = corr(y[ok], z[ok])
    if aligned < .999 or abs(shifted) > .95:
        return
    return dict(**span.ref(), model=block.model, seed=int(block.seeds[row]),
                offset=int(offset), n=n, matched=int(ok.sum()),
                training_cells=span.ref(start, width)["cells"],
                training=width, validation=int(check.sum()), validation_matched=correct,
                withheld_cells=span.ref(split, n-split)["cells"],
                withheld=n-split, withheld_matched=withheld,
                validation_cells=[span.ref(int(i), 1)["cells"] for i in np.flatnonzero(check)],
                exception_cells=[span.ref(int(i), 1)["cells"] for i in exceptions],
                exceptions=exceptions.tolist(), decimal_places=places, tolerance=tol,
                intercept=a, scale=b, residual_max=float(err.max()),
                validation_max_error=float(err[check].max()), shifted_r=shifted,
                r=corr(y, z), inlier_r=aligned,
                grade="partial checked series" if len(exceptions) else "checked series",
                method="Positive affine map fixed on the lookup cells. Check every other cell without refitting.")


def independent(a, b, left, right):
    """Reject overlapping measurements, reused draws and rescaled copies."""
    gap = max(b["offset"] - a["offset"] - a["n"],
              a["offset"] - b["offset"] - b["n"])
    if gap < 0 or gap > 64 or b["exceptions"]:
        return False
    if a["axis"] != b["axis"] or not disjoint(a, b):
        return False
    n = min(len(left), len(right))
    return abs(corr(left[:n], right[:n])) < .9999


def search(seq):
    ranges = [s for s in seq if 6 <= len(s.y) <= MAX_WIDTH]
    scope = dict(eligible=len(ranges), spans_omitted=max(0, len(ranges)-SPANS),
                 windows=0, proposals=0, proposal_limit=False, neighbor_limits=0,
                 unsupported_short=0, records_omitted=0, models=[], widths={},
                 partner_limit=PARTNERS, limited_groups=0,
                 max_length=MAX_WIDTH, core_positions=256, calendar_positions=1,
                 six_cell_core_positions=64, span_limit=SPANS,
                 proposal_budget=PROPOSALS, record_limit=RECORDS)
    if not ranges:
        return [], scope
    refs = blocks()
    scope["models"] = sorted(set(r.model for r in refs))
    if not any(name in R_MODELS for name in scope["models"]):
        scope["omitted_R"] = "Rscript unavailable in the reference index"
    grouped = defaultdict(list)
    for i, r in enumerate(ranges[:SPANS]):
        n = len(r.y)
        width = 4 if n == 6 else 5 if n <= 8 or 12 <= n <= 14 else 6
        grouped[width].append((i, 0))
        if n >= 12:
            grouped[width].append((i, width))
    # A repeated parameterization cannot be used to seek a better validation
    # score. Use the first proposal for that alignment, even if validation fails.
    seen = set()
    candidates = defaultdict(list)
    for width in (6, 5, 4):
        if not grouped[width] or scope["proposal_limit"]:
            continue
        tree, index = lookup(width)
        scope["widths"][str(width)] = dict(references=len(index), eligible=len(grouped[width]), tested=0)
        for base in range(0, len(grouped[width]), 512):
            batch = grouped[width][base:base+512]
            query = unit(np.stack([ranges[i].y[p:p+width] for i, p in batch]))
            distances, near = tree.query(query, k=NEIGHBORS+1, distance_upper_bound=DISTANCES[width], workers=1)
            for (i, p), d, neighbors in zip(batch, distances, near):
                scope["windows"] += 1
                scope["widths"][str(width)]["tested"] += 1
                scope["neighbor_limits"] += int(np.isfinite(d[-1]))
                for j in neighbors[:NEIGHBORS]:
                    if j == len(index):
                        break
                    g, row, pos = map(int, index[j])
                    if not 0 <= pos-p < refs[g].depth:
                        continue
                    key = i, g, row, pos-p
                    if key in seen:
                        continue
                    if scope["proposals"] >= PROPOSALS:
                        scope["proposal_limit"] = True
                        break
                    seen.add(key)
                    scope["proposals"] += 1
                    item = assess(ranges[i], p, width, refs[g], row, pos)
                    if item:
                        candidates[(ranges[i].path, ranges[i].sheet, g, row)].append((i, item))
                if scope["proposal_limit"]:
                    break
            if scope["proposal_limit"]:
                break
    output = []
    for group in candidates.values():
        scope["limited_groups"] += int(len(group) > PARTNERS)
        partners = group[:PARTNERS]
        for i, item in group:
            if item["n"] < 10:
                partner = next((other for j, other in partners if i != j and
                                independent(item, other, ranges[i].y, ranges[j].y)), None)
                if partner is None:
                    scope["unsupported_short"] += 1
                    continue
                item["corroborated_by"] = {k: partner[k] for k in
                                           ("sheet", "cells", "offset", "n", "matched", "grade")}
            output.append(item)
    scope["records_omitted"] = max(0, len(output)-RECORDS)
    return output[:RECORDS], scope
