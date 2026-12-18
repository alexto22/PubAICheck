"""Extended discovery on full blocks and predetermined numerical filters. No fitted claims or study keys."""

from itertools import groupby
import shutil
import numpy as np
from discovery import project, proposals, round_robin
from trace import references
from normal_reference import NAME
from replay_fit import solve

DEFAULT = [
    0,
    1,
    2,
    3,
    7,
    10,
    11,
    12,
    21,
    42,
    99,
    100,
    123,
    321,
    777,
    1000,
    1234,
    2020,
    2021,
    2022,
    2023,
    2024,
    2025,
    2026,
    12345,
    123456,
    123456789,
]
REFERENCE = [(NAME, 5489), ("numpy.RandomState.uniform", 5489)]


def schedule():
    for engine, seed in REFERENCE:
        yield engine, [seed], 131072
    keys = list(dict.fromkeys([*DEFAULT, *range(101)]))
    for stream in ["normal", "uniform"]:
        yield "numpy.RandomState." + stream, keys, 4096
        yield "numpy.default_rng." + stream, DEFAULT, 4096
    yield "python.Random.random", DEFAULT, 4096
    for engine in ("R.runif", "R.rnorm", "R.rnorm_after_runif"):
        if shutil.which("Rscript"):
            yield engine, DEFAULT, 16384


def anchors(b):
    n = len(b.values)
    if n < 10:
        return
    yield 0
    if n >= 20:
        yield n - 10
    for i in range(8, n - 10, 8):
        yield i


def longest(mask):
    return max((len(list(g)) for val, g in groupby(mask) if val), default=0)


def rounded(v, kind, digits):
    if kind.startswith("absolute "):
        v = abs(v)
        kind = kind.removeprefix("absolute ")
    if kind == "unrounded":
        return v
    if kind == "places":
        return np.round(v, digits)
    if kind != "significant":
        raise ValueError("Unknown output convention")
    return np.array([float(format(t, f".{digits}g")) for t in v])


def signed_length(x):
    nonzero = abs(x[x != 0])
    if not len(nonzero):
        return 0
    return int(np.floor(np.log10(nonzero.max())) - np.floor(np.log10(nonzero.min())))


def recipes(x, z):
    """Cheap nomination, then forward prediction with one recipe per range."""
    if len(np.unique(x)) < 7 or np.std(x) < 1.0e-15 or np.std(z) < 1.0e-12:
        return
    m = np.column_stack([np.ones(len(x)), z])
    beta = np.linalg.lstsq(m, x, rcond=None)[0]
    noise = float(np.std(x))
    if abs(beta[1]) * np.std(z) < 0.97 * noise:
        return
    tolerance = max(10 * float(abs(np.spacing(abs(x).max()))), noise * 1.0e-11)
    if tolerance > 1e-5 * noise:
        return
    if np.max(abs(m @ beta - x)) > noise * 0.15:
        return
    if np.max(abs(m @ beta - x)) <= tolerance:
        yield *map(float, beta), "unrounded", None, tolerance
        return
    seen = set()
    for dp in range(10):
        a, b = np.round(beta, dp)
        if not b or (a, b) in seen:
            continue
        seen.add((a, b))
        pred = a + b * z
        if max(abs(pred - x)) > 0.15 * noise:
            continue
        for digits in range(0, 11):
            if 0.5 * 10**-digits > 0.08 * noise:
                continue
            if max(abs(np.round(pred, digits) - x)) <= tolerance:
                yield float(a), float(b), "places", digits, tolerance
                break
        for digits in range(4, 11):
            if max(abs(rounded(pred, "significant", digits) - x)) <= tolerance:
                yield float(a), float(b), "significant", digits, tolerance
                break
    # A maximally precise bin fit is helpful for rounded matrix entries.
    obj = solve(z, x)
    if obj and obj["decimals"] is not None:
        yield obj["intercept"], obj["scale"], "places", obj["decimals"], tolerance


def distinct_match(x, mask):
    count = int(mask.sum())
    return count >= 12 and longest(mask) >= 10 and len(np.unique(x[mask])) >= 8


def forward(y, z, start, fit):
    a, b, kind, digits, tol = fit
    offset = np.arange(len(y), dtype=int) + start
    valid = (offset >= 0) & (offset < len(z))
    r = rounded(a + b * z[offset.clip(0, len(z) - 1)], kind, digits)
    ok = valid & (abs(y - r) <= tol)
    return ok, r, offset


def trial(block, position, key, offset, z):
    y = block.values
    first = offset - position
    x = y[position : position + 10]
    u = z[offset : offset + 10]
    best = None
    fits = list(dict.fromkeys(recipes(x, u)))
    # A single absolute-value transformation must apply to every cell,
    # with every sign change retained. No per-cell sign fitting.
    if y.min() >= 0:
        fits += [
            (a, b, "absolute " + kind, digits, tol) for a, b, kind, digits, tol in fits
        ]
    for fit in fits:
        ok, p, t = forward(y, z, first, fit)
        if not distinct_match(y, ok):
            continue
        n = int(ok.sum())
        if fit[2].startswith("absolute "):
            if sum((fit[0] + fit[1] * z[t[ok]]) < 0) < 2:
                continue
        # Most of a matrix must match, across multiple rows and columns.
        # Otherwise use the ordinary one-dimensional range only.
        a1, b1, a2, b2 = block.bounds
        if a1 != a2 and b1 != b2:
            if n < 0.8 * len(y):
                continue
            mat = ok.reshape(
                a2 - a1 + 1,
                b2 - b1 + 1,
                order="C" if block.order == "row-major" else "F",
            )
            if np.any(mat.sum(0) == 0) or np.any(mat.sum(1) == 0):
                continue
        if best and best["matched"] >= n:
            continue
        # Check one skipped reference draw immediately before an observed run.
        # Source positions never change. This is a separate conditional lead.
        gaps = []
        left = position
        while left and ok[left - 1]:
            left -= 1
        if left >= 4 and t[left] >= 5:
            i = left - 1
            while i >= 0 and t[i] >= 1:
                a, b, kind, digits, tol = fit
                pred = rounded(a + b * z[t[i] - 1 : t[i]], kind, digits)[0]
                if abs(pred - y[i]) > tol:
                    break
                i -= 1
            if (
                left - i - 1 >= 4
                and not np.any(ok[i + 1 : left])
                and (
                    block.bounds[0] == block.bounds[2]
                    or block.bounds[1] == block.bounds[3]
                )
            ):
                gaps.append(
                    dict(
                        first_index=i + 1, end_index=left, omitted_draw=int(t[left] - 1)
                    )
                )
        best = dict(
            **block.reference(),
            kind="fixed replay",
            generator=key[0],
            seed=key[1],
            n=len(y),
            anchor_index=position,
            anchor_length=10,
            draw_offset=offset,
            model=list(fit),
            matched=n,
            longest=longest(ok),
            prefix_check=gaps,
            review_only=True,
            interpretation="Full visible block. Check every nonmatch. A possible skipped draw is additional exploratory evidence only and does not identify the reason for a gap.",
        )
    return best


def detrended(y, z, offset):
    """Compare the third differences in two nonoverlapping ends. Never call these raw data matches."""
    source = z[offset : offset + len(y)]
    if len(source) != len(y):
        return

    def stats(a, b):
        xa = np.diff(a, n=3)
        xb = np.diff(b, n=3)
        if min(xa.std(), xb.std()) <= 1.0e-14:
            return
        r = float(np.corrcoef(xa, xb)[0, 1])
        s = float((xa @ xb) / (xb @ xb))
        if not np.isfinite([r, s]).all():
            return
        return dict(r=r, slope=s)

    left = stats(y[:48], source[:48])
    right = stats(y[-48:], source[-48:])
    full = stats(y, source)
    if left is None or right is None or full is None:
        return
    return dict(first=left, last=right, whole=full)


def texture_supported(x):
    return bool(
        x
        and abs(x["first"]["r"]) > 0.99999
        and abs(x["last"]["r"]) > 0.99999
        and abs(x["whole"]["r"]) > 0.8
        and abs(x["first"]["slope"] - x["last"]["slope"])
        < 0.001 * abs(x["first"]["slope"])
    )


def run(bank, scope):
    """Only the closest projected window per source anchor and reference shard is followed up."""
    q = scope["search"] = dict(
        anchors=0,
        comparisons=0,
        proposals=0,
        shards=[],
        long_profiles=0,
        filtered_comparisons=0,
        cap=36000,
        rule="Ten consecutive values, nearest signed shape per shard. First, last and every eighth starting position. Full replay requires at least 12 distinct positions. Filtered leads are separate.",
    )
    pairs = []
    if not shutil.which("Rscript"):
        scope["gaps"].append(["R", "runtime", "No R stream search."])
    total = sum(sum(1 for i in anchors(b)) for b in bank)

    def items(b):
        for i in anchors(b):
            yield b, i

    for pair in round_robin(items(b) for b in bank):
        if len(pairs) >= q["cap"]:
            break
        pairs.append(pair)
    q["anchors"] = len(pairs)
    q["eligible"] = total
    if total > len(pairs):
        scope["gaps"].append(
            ["anchors", "grid", "Anchor budget reached. Split the input."]
        )
    if not pairs:
        return []
    y = project(np.stack([b.values[i : i + 10] for b, i in pairs]))
    waves = [
        b
        for b in bank
        if len(b.values) >= 128
        and (b.bounds[0] == b.bounds[2] or b.bounds[1] == b.bounds[3])
    ]
    q["long_profiles"] = len(waves)
    texture = (
        project(np.stack([np.diff(b.values[:18], n=3) for b in waves]))
        if waves
        else None
    )
    saved = {}
    seen = set()
    checks = 0
    max_n = max(len(b.values) for b in bank)
    for eng, keys, limit in schedule():
        # The count is a conceptual search size. No independence is assumed.
        width = limit + 1
        step = max(1, 180000 // width)
        for it in range(0, len(keys), step):
            part = keys[it : it + step]
            try:
                group = list(references(eng, part, limit + max_n + 2))
            except Exception as exc:
                scope["gaps"].append(
                    [eng, str(part), type(exc).__name__ + " " + str(exc)[:120]]
                )
                continue
            q["shards"].append(
                dict(
                    engine=eng,
                    seeds=part,
                    last_offset=limit,
                    reference_length=limit + max_n + 2,
                )
            )
            grid = np.stack([z[: limit + 10] for _, z, _ in group])
            template = np.lib.stride_tricks.sliding_window_view(
                grid, 10, axis=1
            ).reshape(-1, 10)
            q["comparisons"] += len(template) * len(pairs)
            for j, k in proposals(y, project(template), 0.026):
                q["proposals"] += 1
                b, i = pairs[j]
                seq, off = divmod(k, width)
                seed, z, _ = group[seq]
                groupkey = (id(b), eng, seed, off - i)
                # Independent anchors may recover a longer span. Avoid repeated fitting of the same alignment.
                if groupkey in seen:
                    continue
                if checks >= 1000:
                    scope["gaps"].append(
                        [eng, "all", "Verification cap reached. Split sources."]
                    )
                    return list(saved.values())
                checks += 1
                m = trial(b, i, (eng, seed), off, z)
                if not m:
                    continue
                seen.add(groupkey)
                saved[groupkey] = m
            if waves and (eng, part[0]) in REFERENCE:
                z = group[0][1]
                refs = np.lib.stride_tricks.sliding_window_view(
                    np.diff(z[: limit + 18], n=3), 15
                )
                q["filtered_comparisons"] += len(waves) * len(refs)
                for i, offset in proposals(texture, project(refs), 0.002):
                    b = waves[i]
                    obs = detrended(b.values, z, offset)
                    if (
                        not texture_supported(obs)
                        or (id(b), eng, part[0], offset) in saved
                    ):
                        continue
                    saved[id(b), eng, part[0], offset] = dict(
                        **b.reference(),
                        kind="filtered profile",
                        generator=eng,
                        seed=part[0],
                        draw_offset=offset,
                        n=len(b.values),
                        support=obs,
                        review_only=True,
                        interpretation="Third differences. First 18 positions used for discovery, last 48 for a disjoint end check. The unfiltered signal is not reproduced. Inspect the acquisition and processing model.",
                    )
    q["model_trials"] = checks
    return list(saved.values())
