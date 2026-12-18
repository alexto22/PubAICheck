"""Candidate discovery only. Targeted trace and claim verification are separate."""

import shutil
from collections import defaultdict
from trace import references

import numpy as np
from fingerprints import generators
from linkage import location
from scipy.spatial import cKDTree


def normalized(x):
    v = x - x.mean(axis=-1, keepdims=True)
    return v / np.maximum(1e-290, np.linalg.norm(v, axis=-1, keepdims=True))


def filekey(d):
    return d[0].split("::", 1)[0], d[1]


def banks(seeds, n, info):
    for seed in seeds:
        for e, z in generators(seed, n):
            yield e, seed, z
    signed = [s for s in seeds if s < 2147483648]
    if signed and shutil.which("Rscript"):
        for e in ["R.rnorm", "R.rnorm_after_runif", "R.runif"]:
            for seed, z, version in references(e, signed, n):
                info["R"] = version
                yield e, seed, z


def scout(a):
    # Keep this bounded pass distinct from the precise contiguous detector.
    offset = a.args.explore_offset
    info = a.cover["shape discovery"] = dict(
        max_offset=offset,
        mode="candidate only",
        compared_prefixes=0,
        stream_windows=0,
        scanned_prefixes=0,
        fitted_prefixes=0,
        chains=0,
        rounded_leads=0,
        rounded_positions=0,
        stream_count=0,
        exclusions="Eligible nonregular numeric runs from series comparison only. Absolute correlation is a screen.",
    )
    if offset < 0 or a.args.mode == "quick":
        info["disabled"] = True
        return
    vectors = list(a.links.short.values())
    if not vectors:
        return
    if len(a.args.seeds) * 10 * (offset + 64) > 5500000:
        a.skip(
            "shape discovery",
            "all",
            "Large grid. Reduce seeds or explore-offset. Other checks still run.",
        )
        return
    # Full or near-exact vector prefixes. A short run counts only with context.
    samples = [d for d in vectors if len(set(d[-1][:5])) >= 4]
    samples.sort(key=lambda d: d[1])  # stable worksheet order within axis
    info["scanned_prefixes"] = len(samples)
    if not samples:
        return
    bank = cKDTree(normalized(np.stack([d[-1][:5] for d in samples])))
    long = [d for d in samples if len(d[-1]) >= 32]
    # A second screen checks arbitrary starting positions for a 32-value match
    # with the first draws of each stream. Keep a separate comparison universe.
    templates = []
    templ_keys = []
    paths = defaultdict(list)
    max_n = min(1024, max(len(d[-1]) for d in samples))
    max_hits = 1500
    for engine, seed, z in banks(a.args.seeds, offset + max(max_n, 32), info):
        info["stream_count"] += 1
        if long:
            templates.append(normalized(z[:32]))
            templ_keys.append((engine, seed))
        Z = normalized(np.lib.stride_tricks.sliding_window_view(z[: offset + 5], 5))
        info["stream_windows"] += len(Z)
        info["compared_prefixes"] += len(samples) * len(Z)
        # A fixed-radius lookup can return many aliases. Vectors are deduplicated
        # by value before indexing. Preserve sign of the later regression.
        for sign in (1, -1):
            near = bank.query_ball_point(Z * sign, 5e-6)
            for off, items in enumerate(near):
                for i in items:
                    info["fitted_prefixes"] += 1
                    if info["fitted_prefixes"] > max_hits:
                        a.skip(
                            "shape discovery",
                            "all",
                            "Prefix candidate cap. Split tables and rerun.",
                        )
                        return
                    d = samples[i]
                    y = d[-1][:max_n]
                    x = z[off : off + len(y)]
                    # Locate the first break from a five-value affine prefix.
                    # Keep the full available size for tail checks (e.g. mean/SD rows).
                    z5 = x[:5] - x[:5].mean()
                    b5 = z5 @ (y[:5] - y[:5].mean()) / (z5 @ z5)
                    a5 = y[:5].mean() - b5 * x[:5].mean()
                    bad = np.flatnonzero(abs(y - (a5 + b5 * x)) > 2e-6 * np.ptp(y[:5]))
                    if len(bad):
                        stop = max(5, int(bad[0]))
                        y, x = y[:stop], x[:stop]
                    u = x - x.mean()
                    b = float(u @ (y - y.mean()) / (u @ u))
                    intercept = float(y.mean() - b * x.mean())
                    err = float(np.max(abs(y - (intercept + b * x))))
                    if err <= 2e-6 * np.ptp(y):
                        paths[engine, seed, filekey(d)].append(
                            (i, off, len(y), b, intercept, err)
                        )
    for (engine, seed, source), group in paths.items():
        # Only chain vectors if offsets meet exactly, in natural input order.
        segments = []
        for m in sorted(group):
            if (
                not segments
                or segments[-1][-1][1] + segments[-1][-1][2] != m[1]
                or segments[-1][-1][0] >= m[0]
                # Never bridge a blank or text interruption within a row/column.
                or samples[segments[-1][-1][0]][:3] == samples[m[0]][:3]
            ):
                segments.append([])
            segments[-1].append(m)
        for seg in segments:
            n = sum(m[2] for m in seg)
            if n < 12:
                # Preserve the old near-fit for inspection even if the independent
                # rounding-aware screen cannot verify it. This is not a replay.
                short=getattr(a,'short_prefixes',[])
                if len(short)<500:
                    short.append(dict(generator=engine,seed=seed,n=n,
                        pieces=[dict(location=location(samples[i],m),n=m,draw_offset=o,scale=b,intercept=c,max_abs_error=e)
                                for i,o,m,b,c,e in seg],status="unverified prefix"))
                    a.short_prefixes=short
                elif not info.get("short_prefix_cap"):
                    a.skip("shape discovery","all","500 short prefixes retained.")
                    info["short_prefix_cap"]=True
                info["short_prefixes"]=info.get("short_prefixes",0)+1
                continue
            if len(seg) == 1 and any(
                h["test"] == "ordered RNG match"
                and h["locations"] == [location(samples[seg[0][0]], n)]
                for h in a.hits
            ):
                continue
            info["chains"] += 1
            a.hit(
                "RNG sequence candidate",
                [location(samples[i], m) for i, o, m, b, c, e in seg],
                dict(
                    generator=engine,
                    seed=seed,
                    n=n,
                    blocks=len(seg),
                    fit="all values in each reported block",
                    pieces=[
                        dict(
                            draw_offset=o,
                            n=m,
                            scale=b,
                            intercept=c,
                            max_abs_error=e,
                            available=len(samples[i][-1]),
                            full_range=location(samples[i]),
                            trailing_unmatched_or_unchecked=len(samples[i][-1]) - m,
                        )
                        for i, o, m, b, c, e in seg
                    ],
                    note="Selected runs can be separated by other data. Verify natural order, disclosed use and all held-out values with trace.",
                ),
            )
    if not templates:
        return
    templates = np.array(templates)
    info["rounded_window"] = 32
    info["rounded_eligible"] = sum(len(d[-1]) - 31 for d in long)
    budget = min(250000, 60000000 // len(templates))
    info["rounded_budget"] = budget
    for d in long:
        x = d[-1]
        v = np.lib.stride_tricks.sliding_window_view(x, 32)
        for i in range(0, len(v), 256):
            n = min(budget, len(v) - i, 256)
            if n <= 0:
                a.skip(
                    "shape discovery",
                    "rounded series",
                    "Position budget reached. Use trace on named groups.",
                )
                return
            y = v[i : i + n]
            cor = normalized(y) @ templates.T
            j, k = np.unravel_index(np.argmax(abs(cor)), cor.shape)
            info["rounded_positions"] += n
            budget -= n
            if abs(cor[j, k]) < 0.94 or len(set(y[j])) < 6:
                continue
            info["rounded_leads"] += 1
            if info["rounded_leads"] > 100:
                a.skip(
                    "shape discovery",
                    "rounded series",
                    "100 candidate windows reached. Split inputs.",
                )
                return
            e, seed = templ_keys[k]
            a.hit(
                "rounded stream lead",
                [location(d, 32, int(i + j))],
                dict(
                    generator=e,
                    seed=seed,
                    draw_offset=0,
                    shape_correlation=float(cor[j, k]),
                    n=32,
                    screen_only=True,
                    series=location(d),
                    note="Strongest in this batch. Fit, rounding, clipping, exceptions and continuation need a separate replay.",
                ),
            )
