"""Recheck selected rows against a fixed relation or an ordered generator. Local only."""

import argparse
import csv
import json
import math
import os
import random
import subprocess
import sys
from pathlib import Path

from reader_access import require_source

import numpy as np
from fingerprints import generators
from itertools import combinations
from read_series import address, read, require, sha
from scipy.optimize import linprog


def references(engine, seeds, n):
    if engine in ("R.rnorm", "R.runif", "R.rnorm_after_runif"):
        require(all(s <= 2147483647 for s in seeds), "Use R-compatible seeds")
        step = max(1, 500000 // n)
        for j in range(0, len(seeds), step):
            sub = seeds[j : j + step]
            rows = subprocess.run(
                [
                    "Rscript",
                    "--vanilla",
                    str(Path(__file__).with_name("r_focus.R")),
                    str(n),
                    engine,
                    *map(str, sub),
                ],
                check=True,
                timeout=50,
                text=True,
                capture_output=True,
            ).stdout.splitlines()
            require(len(rows) == 1 + len(sub), "Incomplete R response")
            for seed, row in zip(sub, rows[1:]):
                z = np.fromstring(row, sep=" ")
                require(len(z) == n, "Incomplete numeric reference")
                yield seed, z, rows[0]
    else:
        for seed in seeds:
            z, v = native(engine, seed, n)
            yield seed, z, v


def native(engine, seed, n):
    if engine == "MT19937.ziggurat256":
        from normal_reference import draw, VERSION

        return draw(seed, n), VERSION
    if "@word" in engine:
        base, words = engine.rsplit("@word", 1)
        require(
            (base == "numpy.RandomState.normal" and words in {"1", "2", "3"})
            or (base == "numpy.RandomState.uniform" and words == "1"),
            "Invalid alignment",
        )
        rng = np.random.RandomState(seed)
        # One-at-a-time draws keep the verification path separate from the batched index.
        for _ in range(int(words)):
            rng.randint(0, 2**32, dtype=np.uint32)
        return getattr(rng, base.split(".")[-1])(size=n), "numpy " + np.__version__
    require(engine in dict(generators(1, 2)), "Unknown engine")
    if engine.startswith("numpy."):
        rng, method = engine.split(".")[1:]
        z = getattr(getattr(np.random, rng)(seed), method)(size=n)
        return z, "numpy " + np.__version__
    r = random.Random(seed)
    method = engine.split(".")[-1]
    z = np.array(
        [
            getattr(r, method)() if method == "random" else getattr(r, method)(0.0, 1.0)
            for _ in range(n)
        ]
    )
    return z, sys.version.split()[0]


def numeric(obj):
    return np.asarray([c["value"] for c in obj["cells"]], float)


def fit(x, y, dec, cap):
    """Minimax affine fit in original units. For rounded values use measurement bins."""
    require(len(set(x)) >= 3 and len(set(y)) >= 3, "Insufficient variation in fit")
    if dec is None:
        b = (x - x.mean()) @ (y - y.mean()) / sum((x - x.mean()) ** 2)
        return float(y.mean() - b * x.mean()), float(b)
    # centre y and rescale to quantization steps for numerical conditioning
    unit = 10.0**-dec
    a = np.c_[np.ones_like(x), x]
    cy = y.mean()
    u = (y - cy) / unit
    include = (y < cap) if cap is not None else np.ones(len(y), bool)
    res = linprog(
        [0, 0, 1],
        A_ub=np.vstack(
            [np.c_[a[include], -np.ones(sum(include))], np.c_[-a, -np.ones(len(y))]]
        ),
        b_ub=np.r_[u[include], -u],
        bounds=[(None, None), (None, None), (0, None)],
        method="highs",
    )
    require(res.success, "Rounding interval fit failed")
    return float(cy + unit * res.x[0]), float(unit * res.x[1])


def compare(x, y, model, cfg):
    require(
        len(x) == len(y) and len(y) > 1,
        "Provide exact paired ranges of equal length. Declare any excluded tail.",
    )
    dec = cfg.get("decimals")
    cap = cfg.get("ceiling")
    require(
        dec is None or type(dec) == int and 0 <= dec <= 12,
        "Specify decimal places from 0 to 12",
    )
    require(cap is None or (math.isfinite(cap) and np.max(y) <= cap), "Invalid cap")
    if dec is not None:
        require(
            np.all(np.abs(y - np.round(y, dec)) <= (np.spacing(np.abs(y)) * 8)),
            "Data have finer precision than the specified rounding",
        )
    if model == "identical":
        require(dec is None and cap is None, "Do not round or cap an identity check")
        a, b, n = 0.0, 1.0, 0
    elif model == "fixed":
        a, b, n = float(cfg.get("intercept", 0)), float(cfg["scale"]), 0
    elif model == "ratio":
        require(
            dec is None and cap is None, "Use fixed scale or affine for rounded data"
        )
        n = cfg.get("fit_n", 1)
        require(
            type(n) == int and 1 <= n < len(y) and any(x[:n] != 0),
            "Specify a nonzero fit prefix and leave validation rows",
        )
        p = np.argmax(abs(x[:n]))
        a, b = 0.0, float(y[p] / x[p])
    elif model == "affine":
        n = cfg.get("fit_n", max(3, min(50, len(y) // 2)))
        if n == "all":
            n = len(y)
        require(
            type(n) == int and 3 <= n <= len(y), "Give 3 or more fit values per group"
        )
        a, b = fit(x[:n], y[:n], dec, cap)
    else:
        raise ValueError("Unknown relation model")
    require(np.isfinite(a) and np.isfinite(b) and b != 0, "Invalid scale or intercept")
    raw = a + b * x
    predicted = np.round(raw, dec) if dec is not None else raw.copy()
    if cap is not None:
        predicted = np.minimum(predicted, cap)
    require(np.isfinite(predicted).all(), "Non-finite prediction")
    tol = (
        0.0
        if model == "identical"
        else float(
            cfg.get("atol", max(1e-12 * np.ptp(y), 8 * abs(np.spacing(np.max(abs(y))))))
        )
    )
    require(
        math.isfinite(tol) and tol >= 0 and (tol == 0 or tol <= 0.001 * np.ptp(y)),
        "Excessive tolerance relative to range",
    )
    err = abs(predicted - y)
    good = err <= tol
    return (
        dict(
            model=model,
            scale=b,
            intercept=a,
            fit_n=n,
            n=len(y),
            matched=int(sum(good)),
            check_n=len(y) - n,
            check_matches=int(sum(good[n:])),
            max_error=float(err.max()),
            decimals=dec,
            ceiling=cap,
            atol=tol,
            distinct_y=len(set(y)),
            excluded=cfg.get("exclusions", "none declared"),
        ),
        predicted,
        good,
    )


def search(groups, job):
    # Nominate one stream by normalized shape. All inspected groups are discovery data.
    seeds = job["seeds"]
    engines = job["engines"]
    limit = job["max_offset"]
    require(
        len(seeds) > 0
        and len(engines) > 0
        and type(limit) == int
        and 0 <= limit <= 200000,
        "Invalid search grid",
    )
    require(
        len(set(seeds)) == len(seeds) and len(set(engines)) == len(engines),
        "Repeated engine or seed",
    )
    require(all(type(s) == int and 0 <= s < 2**32 for s in seeds), "Invalid seeds")
    starts = np.cumsum([0] + [len(group) for group in groups[:-1]])
    require(min(map(len, groups)) >= 5, "Five values per search group required")
    require(
        sum(map(len, groups)) >= 6,
        "Provide at least 6 values in total for exploratory search",
    )
    # Limit both generation and correlated shape search, including overlap.
    used = groups[:3]
    n = int(starts[len(used) - 1]) + min(48, len(used[-1])) + limit
    size = len(seeds) * len(engines)
    require(
        size <= 1024
        and size * (n + (limit + 1) * sum(min(len(g), 48) for g in used)) <= 80000000,
        "Search budget exceeded",
    )
    best = []
    for e in engines:
        for seed, z, _ in references(e, seeds, n):
            scores = np.zeros(limit + 1)
            for start, g in zip(starts, used):
                y = g[:48]
                yc = y - y.mean()
                require(len(set(y)) >= 4, "Too few distinct observations")
                win = np.lib.stride_tricks.sliding_window_view(
                    z[start : start + limit + len(y)], len(y)
                )
                for i in range(0, len(win), 4096):
                    u = win[i : i + 4096]
                    u = u - u.mean(1, keepdims=True)
                    scores[i : i + len(u)] += abs(u @ yc) / np.maximum(
                        1e-30, np.linalg.norm(u, axis=1) * np.linalg.norm(yc)
                    )
            for k in np.argpartition(-scores, min(1, limit))[:2]:
                best.append((float(scores[k] / len(used)), e, seed, int(k)))
    best.sort(reverse=True)
    sc, e, seed, off = best[0]
    return dict(
        engine=e,
        seed=seed,
        offset=off,
        shapes_examined=size * (limit + 1),
        selection_score=sc,
        next_best=best[1] if len(best) > 1 else None,
        discovery_prefixes=[min(len(g), 48) for g in used],
        warning="Exploratory best fit. All search and tuning count. No independent validation, probability or misconduct inference.",
    )


def curves(raw, job):
    """Keep the single-grid contract. Explicit axes opt into overlap alignment."""
    from curve_screen import align, sibling_summary, uniform

    ids = job["ids"]
    require(len(set(ids)) == len(ids), "Use distinct curve IDs")
    interpolate = "axes" in job
    if interpolate:
        require(
            set(job) == {"kind", "id", "axes", "ids", "unit"},
            "Supply axes, ids and the common physical unit",
        )
        require(
            isinstance(job["unit"], str) and job["unit"].strip(),
            "Verify the common axis unit",
        )
        axes = job["axes"]
        require(isinstance(axes, list) and len(axes) == len(ids), "One axis per curve")
    else:
        require(set(job) == {"kind", "id", "axis", "ids"}, "Unexpected curve options")
        axes = [job["axis"]] * len(ids)
    require(not set(axes).intersection(ids), "An axis cannot be a response")
    used = set()
    vectors = {}
    cells = {}
    for name in dict.fromkeys(axes + ids):
        spec = raw[name]["spec"]
        sheet = (spec["file"], spec.get("sheet", ""))
        coords = address(spec)
        dim = int(coords[0][0] == coords[-1][0])
        keyset = {(sheet, p) for p in coords}
        require(not used.intersection(keyset), "Overlapping curve or axis cells")
        used.update(keyset)
        cells[name] = (sheet, dim, [p[dim] for p in coords])
        vectors[name] = numeric(raw[name])
    for x, y in zip(axes, ids):
        require(
            cells[x] == cells[y] and len(vectors[x]) >= 12,
            "Each axis and response must be aligned on one sheet with at least 12 points",
        )
        if not interpolate:
            require(uniform(vectors[x]), "An equally spaced monotonic axis is required")
    pairs = []
    for i, j in combinations(range(len(ids)), 2):
        a, b = ids[i], ids[j]
        vals = align(vectors[axes[i]], vectors[a], vectors[axes[j]], vectors[b])
        pairs.append(dict(a=a, b=b, axis_a=axes[i], axis_b=axes[j], **vals))
    sibling_summary(pairs)
    out = dict(
        id=job["id"],
        kind="curves",
        pairs=pairs,
        interpretation="Descriptive only. Shared peaks, references, resampling or processing can correlate differences. Null means insufficient variation.",
    )
    if interpolate:
        out.update(
            unit=job["unit"],
            alignment="Common support only. Inspect the grid for each pair.",
        )
    else:
        out["n"] = len(vectors[job["axis"]])
    return out


def trace(plan, files):
    require(set(plan) <= {"series", "checks", "notes"}, "Unexpected plan keys")
    require(
        len({sha(f) for f in files.values()}) == len(files),
        "Use a single alias for byte-identical files",
    )
    raw = read(files, plan["series"])
    results = []
    comparisons = []
    work = 0
    ids = set()
    for job in plan["checks"]:
        key = job["id"]
        require(key and key not in ids, "Unique check ID required")
        ids.add(key)
        mode = job["kind"]
        if mode == "curves":
            require(isinstance(job["ids"], list), "Supply a list of curves")
            count = len(job["ids"])
            require(2 <= count <= 32, "Select 2–32 curves")
            work += (
                max(len(raw[v]["cells"]) for v in job["ids"]) * count * (count - 1) // 2
            )
            require(work <= 750000, "Comparison output budget exceeded")
            results.append(curves(raw, job))
            continue
        allowed = {"id", "kind", "model", "exclusions", "atol", "decimals", "ceiling"}
        if job["model"] in ("affine", "ratio"):
            allowed.add("fit_n")
        if job["model"] == "fixed":
            allowed.update(("intercept", "scale"))
        allowed.update(
            ("a", "b", "order")
            if mode == "pair"
            else ("ids", "search")
            if "search" in job
            else ("ids", "engine", "seed", "offset")
        )
        require(
            set(job) <= allowed,
            "Unknown or irrelevant option in " + key + " " + str(set(job) - allowed),
        )
        if "search" in job:
            require(
                set(job["search"]) == {"engines", "seeds", "max_offset"},
                "Invalid search keys",
            )
        if job["model"] == "identical":
            require("atol" not in job, "An identity check always uses zero tolerance")
        if mode == "pair":
            left = raw[job["a"]]
            right = raw[job["b"]]
            a, b = left["spec"], right["spec"]
            if a.get("sheet", "") == b.get("sheet", "") and (
                files[a["file"]] == files[b["file"]]
                or sha(files[a["file"]]) == sha(files[b["file"]])
            ):
                require(
                    not (
                        {v["address"] for v in left["cells"]}
                        & {v["address"] for v in right["cells"]}
                    ),
                    "Comparisons require nonoverlapping source cells",
                )
            x = numeric(left)
            y = numeric(right)
            order = job.get("order", "forward")
            require(order in ("forward", "reverse", "sorted"), "Unsupported ordering")
            i = np.arange(len(x))
            j = np.arange(len(y))
            if order == "reverse":
                i = i[::-1]
            if order == "sorted":
                i = np.argsort(x, kind="stable")
                j = np.argsort(y, kind="stable")
            runs = [(job["b"], [left["cells"][p]["address"] for p in i], x[i], y[j], j)]
            details = dict(a=job["a"], order=order)
        elif mode == "rng":
            require(
                len(set(job["ids"])) == len(job["ids"]) > 0, "Invalid stream groups"
            )
            unique = set()
            for name in job["ids"]:
                spec = raw[name]["spec"]
                tag = (spec["file"], spec.get("sheet", ""))
                for cell in raw[name]["cells"]:
                    pos = tag + (cell["address"],)
                    require(pos not in unique, "Overlapping generator ranges")
                    unique.add(pos)
            groups = [numeric(raw[g]) for g in job["ids"]]
            source = search(groups, job["search"]) if "search" in job else job
            e, seed, off = source["engine"], source["seed"], source["offset"]
            require(
                type(off) == int
                and type(seed) == int
                and 0 <= off <= 2000000
                and 0 <= seed < 2**32,
                "Invalid draw offset or seed",
            )
            _, seq, version = next(references(e, [seed], off + sum(map(len, groups))))
            details = dict(
                engine=e,
                seed=seed,
                draw_offset=off,
                version=version,
                discovery=source if "search" in job else None,
            )
            runs = []
            for name, y in zip(job["ids"], groups):
                r = range(off, off + len(y))
                runs.append((name, r, seq[off : off + len(y)], y, np.arange(len(y))))
                off += len(y)
        else:
            raise ValueError("Use pair or rng")
        out = []
        for name, addresses, x, y, perm in runs:
            work += len(y)
            require(work <= 750000, "Comparison output budget exceeded")
            result, predicted, good = compare(x, y, job["model"], job)
            result["target"] = name
            if mode == "rng":
                result["draw_offset"] = addresses.start
            out.append(result)
            for j, (cell, src, obs, expected, ok) in enumerate(
                zip(addresses, x, y, predicted, good, strict=True)
            ):
                target = raw[name]["cells"][perm[j]]
                comparisons.append(
                    [
                        key,
                        name,
                        cell,
                        target["address"],
                        float(src),
                        float(obs),
                        float(expected),
                        float(obs - expected),
                        int(ok),
                        "fit" if j < result["fit_n"] else "check",
                    ]
                )
        results.append(
            dict(
                id=key,
                kind=mode,
                details=details,
                groups=out,
                **{
                    k: sum(g[k] for g in out)
                    for k in ("matched", "n", "fit_n", "check_matches", "check_n")
                },
            )
        )
    require(results, "No checks selected")
    return raw, results, comparisons


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", type=Path)
    p.add_argument("--file", action="append", required=True, metavar="ALIAS=FILE")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    os.umask(0o077)
    files = {}
    try:
        require(
            not a.out.exists() and not a.out.is_symlink(),
            "Choose a new output directory",
        )
        for pair in a.file:
            alias, path = pair.split("=", 1)
            require(
                alias
                and alias not in files
                and Path(path).is_file()
                and not Path(path).is_symlink(),
                "Invalid, duplicate or linked input",
            )
            require_source(path)
            files[alias] = Path(path).resolve()
        plan = json.loads(a.plan.read_text())
        digests = {k: sha(v) for k, v in files.items()}
        raw, results, values = trace(plan, files)
        require(digests == {k: sha(v) for k, v in files.items()}, "Source changed")
        require(
            all(
                isinstance(x, str)
                and x.isascii()
                and x.replace("_", "").replace("-", "").isalnum()
                and x[0].isalpha()
                for x in [*raw, *[r["id"] for r in results]]
            ),
            "Use simple identifiers starting with a letter",
        )
        d = dict(
            inputs=digests,
            plan=plan,
            series=raw,
            results=results,
            numpy=np.__version__,
            code={
                s: sha(Path(__file__).with_name(s))
                for s in (
                    "read_series.py",
                    "trace.py",
                    "curve_screen.py",
                    "fingerprints.py",
                    "r_focus.R",
                )
            },
            interpretation="Arithmetic only. Verify role, precision, formulas, disclosures, records and impact separately.",
        )
        content = json.dumps(d, indent=2, allow_nan=False)
        a.out.mkdir(parents=True)
        (a.out / "trace.json").write_text(content + "\n")
        with (a.out / "rows.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(
                [
                    "check",
                    "group",
                    "cell_or_draw_0based",
                    "target_cell",
                    "input",
                    "observed",
                    "predicted",
                    "residual",
                    "matches",
                    "stage",
                ]
            )
            w.writerows(values)
        (a.out / "checksums.json").write_text(
            json.dumps({q.name: sha(q) for q in a.out.iterdir()}, indent=2)
        )
        for r in results:
            if r["kind"] == "curves":
                print(
                    f"{r['id']}  {len(r['pairs'])} descriptive curve pairs. See trace.json."
                )
                continue
            extra = (
                f"Outside coefficient fit {r['check_matches']}/{r['check_n']}."
                if r["check_n"]
                else "No values outside coefficient fit."
            )
            print(f"{r['id']}  {r['matched']}/{r['n']} within tolerance. {extra}")
        print(
            "See trace.json for search, tuning and limitations. No automatic conclusion."
        )
    except (
        OSError,
        KeyError,
        ValueError,
        TypeError,
        IndexError,
        subprocess.SubprocessError,
    ) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
