"""Bounded nominations for transformed, grouped and filtered relationships."""

import numpy as np
from scipy.stats import rankdata
from discovery import project, proposals, round_robin
from normal_reference import NAME
from long_search import DEFAULT
from trace import references
from replay_fit import step
from pattern_models import (
    ranks,
    consistent,
    best_model,
    line,
    family_fit,
    family_support,
    predict_mask,
    support_for_grid,
    concurrent,
    segments,
)

UNIFORM = "numpy.RandomState.uniform"
NORMAL = "numpy.RandomState.normal"
SMALL = list(dict.fromkeys([*DEFAULT, *range(1024)]))
WAVES = [(NAME, 5489), (UNIFORM, 5489), (NORMAL, 42), ("numpy.default_rng.normal", 42)]
FAMILIES = [
    (NAME, 5489),
    (UNIFORM, 5489),
    *[(typ, k) for typ in (NORMAL, UNIFORM) for k in DEFAULT],
]
MAX_START = 196608


def metadata(b, what, eng, seed, start):
    return dict(
        **b.reference(),
        n=len(b.values),
        kind=what,
        generator=eng,
        seed=int(seed),
        start=int(start),
        review_only=True,
    )


def restrict(items, cap, label, scope):
    from itertools import islice

    vals = list(islice(items, cap + 1))
    if len(vals) > cap:
        scope["gaps"].append(
            [label, "selection", f"Used the first {cap} candidates. Split sources."]
        )
    scope["patterns"][label] = len(vals[:cap])
    return vals[:cap]


def is_series(b):
    t, l, bt, r = b.bounds
    return t == bt or l == r


def order_search(bank, scope):
    selected = restrict(
        (
            b
            for b in bank
            if is_series(b) and len(b.values) >= 48 and len(np.unique(b.values)) >= 20
        ),
        2500,
        "ordered runs",
        scope,
    )
    if not selected:
        return
    y = project(rankdata(np.stack([b.values[:32] for b in selected]), axis=1))
    used = set()
    tests = 0
    for engine in [
        UNIFORM,
        NORMAL,
        "numpy.default_rng.normal",
        "numpy.default_rng.uniform",
    ]:
        for keys, lim in ((SMALL, 0), (DEFAULT, 512)):
            sources = list(references(engine, keys, lim + 32))
            matrix = np.stack([t[1] for t in sources])
            grid = np.lib.stride_tricks.sliding_window_view(matrix, 32, axis=1).reshape(
                -1, 32
            )
            ref = project(rankdata(grid, axis=1))
            scope["patterns"]["order comparisons"] += len(grid) * len(y)
            for i, k in proposals(y, ref, 0.32):
                seed = keys[k // (lim + 1)]
                off = k % (lim + 1)
                if (i, engine, seed, off) in used:
                    continue
                used.add((i, engine, seed, off))
                tests += 1
                if tests > 256:
                    scope["gaps"].append(
                        ["order", "models", "Reached 256 order trials."]
                    )
                    return
                b = selected[i]
                u = b.values
                zz = next(references(engine, [seed], len(u) + off))[1][off:]
                rr = ranks(u, zz)
                if not consistent(rr):
                    continue
                if abs(float(project(u) @ project(zz))) > 1 - 1.0e-12:
                    continue
                model = None
                try:
                    model = best_model(
                        u, zz, engine.endswith("uniform"), 1 if rr[0] > 0 else -1
                    )
                except (
                    ValueError,
                    ArithmeticError,
                    RuntimeError,
                    np.linalg.LinAlgError,
                ):
                    scope["gaps"].append(
                        [b.sheet, b.address, "Unable to fit the link. Rank only."]
                    )
                yield dict(
                    **metadata(b, "monotone order", engine, seed, off), model=model
                )


def denom(values, digits):
    # The displayed precision must resolve adjacent lattice levels.
    upper = min(20000, int(0.25 * 10**digits))
    if upper < 8:
        return []
    a = np.arange(8, upper + 1, dtype=float)
    for x in values:
        a = a[np.abs(x * a - np.rint(x * a)) <= (0.5000001 * 10 ** (-digits)) * a]
        if not len(a):
            return []
    return a[:4].astype(int).tolist()


def windows(items, step, size):
    for i in range(0, len(items.values) - size + 1, step):
        yield items, i


def lattice_search(bank, scope):
    active = (
        b
        for b in bank
        if is_series(b)
        and 16 <= len(b.values) <= 2048
        and b.values.min() >= 0
        and b.values.max() <= 1
        and np.ptp(b.values) > 0.00001
    )
    pairs = restrict(
        round_robin(windows(b, 4, 12) for b in active),
        24000,
        "unit interval windows",
        scope,
    )
    if not pairs:
        return
    series = project(np.stack([b.values[i : i + 12] for b, i in pairs]))
    tries = 0
    best = {}
    for engine in (UNIFORM, "numpy.default_rng.uniform"):
        keys = DEFAULT
        grid = np.stack([z for _, z, _ in references(engine, keys, 268)])
        ref = np.lib.stride_tricks.sliding_window_view(grid, 12, axis=1).reshape(-1, 12)
        scope["patterns"]["grid comparisons"] += len(ref) * len(series)
        for idx, q in proposals(series, project(ref), 0.03):
            b, i = pairs[idx]
            x = b.values[i : i + 12]
            if len(np.unique(x)) < 10:
                continue
            d = step(x)
            if d is None or d < 3 or d > 9:
                continue
            tries += 1
            if tries > 384:
                scope["gaps"].append(
                    ["grid", "trials", "Reached 384 alignment trials."]
                )
                break
            seed = keys[q // 257]
            start = q % 257 - i
            z = next(references(engine, [seed], max(268, len(b.values) + start)))[1]
            u = ref[q]
            slope, intercept = np.polyfit(u, x, 1)
            valid = np.arange(len(b.values)) + start >= 0
            offset = (np.arange(len(b.values)) + start).clip(0, len(z) - 1)
            for period in denom(x, d):
                for places in range(0, 7):
                    a = float(np.round(intercept, places))
                    s = float(np.round(slope, places))
                    if (
                        not s
                        or abs(s) * period < 32
                        or min(a, a + s) < -1e-8
                        or max(a, a + s) > 1.00000001
                    ):
                        continue
                    model = dict(
                        transform="uniform grid",
                        parameters=[a, s, period],
                        rule="places",
                        digits=d,
                    )
                    if not np.all(predict_mask(x, u, model)[0]):
                        continue
                    ok = valid & predict_mask(b.values, z[offset], model)[0]
                    if not support_for_grid(b.values, ok):
                        continue
                    key = (id(b), engine, seed, start)
                    if key not in best or ok.sum() > best[key][0]:
                        best[key] = (
                            int(ok.sum()),
                            dict(
                                **metadata(
                                    b, "unit interval grid", engine, seed, start
                                ),
                                model=model,
                                anchor=i,
                            ),
                        )
    for count, entry in best.values():
        yield entry


def profiles(bank, scope):
    series = [b for b in bank if is_series(b) and len(b.values) >= 128]
    active = restrict(
        round_robin(windows(b, 64, 64) for b in series),
        16000,
        "64 point sections",
        scope,
    )
    if not active:
        return
    seen = set()
    nchecks = 0
    for engine, seed in WAVES:
        z = next(references(engine, [seed], MAX_START + 10000))[1]
        for order in [1, 3]:
            bas = np.stack([b.values[k : k + 21 + order] for b, k in active])
            features = project(np.diff(bas, n=order, axis=1))
            ref = np.lib.stride_tricks.sliding_window_view(
                np.diff(z[: MAX_START + 21 + order], n=order), 21
            )
            scope["patterns"]["section comparisons"] += len(ref) * len(features)
            for q, k in proposals(features, project(ref), 0.045):
                b, i = active[q]
                start = k - i
                key = (id(b), engine, seed, start)
                if start < 0 or key in seen:
                    continue
                nchecks += 1
                if nchecks > 500:
                    scope["gaps"].append(
                        ["filtered sections", "checks", "Reached 500 trials."]
                    )
                    return
                x = z[start : start + len(b.values)]
                # Directly proportional full series already have a dedicated review.
                if abs(float(project(b.values) @ project(x))) > 1 - 1.0e-12:
                    continue
                good = concurrent(segments(b.values, x, order))
                if len(good) < 2 or i not in good:
                    continue
                seen.add(key)
                yield dict(
                    **metadata(b, "filtered sections", engine, seed, start),
                    difference=order,
                    anchor=i,
                )


def grouped(bank, scope):
    def scales():
        for b in bank:
            t, l, bt, r = b.bounds
            if t == bt or l == r:
                continue
            width = r - l + 1 if b.order == "row-major" else bt - t + 1
            if 3 <= width <= 6 and len(b.values) >= 4 * width:
                yield b, width

    active = restrict(scales(), 2000, "small group rectangles", scope)
    if not active:
        return
    # Three-point projective invariant, followed by all remaining entries.
    for size in range(3, 7):
        blocks = [b for b, w in active if w == size]
        if not blocks:
            continue
        samples = [(b, i) for b in blocks for i in range(0, len(b.values), size)]
        y = project(np.stack([b.values[i : i + size] for b, i in samples]))
        starts = 1024
        sources = [next(references(e, [s], starts + 512))[1] for e, s in FAMILIES]
        ref = np.lib.stride_tricks.sliding_window_view(
            np.stack([z[: starts + size] for z in sources]), size, axis=1
        ).reshape(-1, size)
        seen = set()
        scope["patterns"]["small group comparisons"] += len(ref) * len(samples)
        for q, k in proposals(y, project(ref), 1e-8):
            b, j = samples[q]
            if not line(b.values[j : j + size], ref[k]):
                continue
            pos, shift = divmod(k, starts + 1)
            engine, seed = FAMILIES[pos]
            off = shift - j
            sig = (id(b), engine, seed, off)
            if sig in seen:
                continue
            seen.add(sig)
            matches = family_fit(b.values, sources[pos], off, size)
            if family_support(matches):
                yield dict(
                    **metadata(b, "linked short groups", engine, seed, off),
                    width=size,
                    group_models=matches,
                )


def run(bank, scope):
    scope["patterns"] = {
        "order comparisons": 0,
        "section comparisons": 0,
        "grid comparisons": 0,
        "small group comparisons": 0,
        "rules": "The reference counts describe dependent search opportunities. Use the individual controls. No score is a P value.",
        "seed_grid": DEFAULT,
        "additional_start_only": "0 through 1023 inclusive for order checks",
        "long_references": WAVES,
        "last_offset": MAX_START,
        "group_references": FAMILIES,
    }
    outputs = []
    for procedure in [lattice_search, grouped, order_search, profiles]:
        for r in procedure(bank, scope):
            if len(outputs) >= 150 or sum(q["n"] for q in outputs) + r["n"] > 180000:
                scope["gaps"].append(
                    [
                        "report",
                        "capacity",
                        "Only the first 150 records or 180000 positions were retained. Split inputs.",
                    ]
                )
                return outputs
            outputs.append(r)
    return outputs
