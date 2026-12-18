"""Check linked small groups, target resolution, nonlinear order and intermittent fluctuations."""

from datetime import datetime, timezone
from functools import lru_cache
import argparse, html, json
from pathlib import Path
from openpyxl.utils import range_boundaries
import numpy as np
from pattern_models import (
    ranks,
    consistent,
    predict_mask,
    usable,
    segments,
    concurrent,
    family_fit,
    family_support,
    support_for_grid,
)
from pattern_search import (
    run,
    DEFAULT,
    SMALL,
    WAVES,
    FAMILIES,
    MAX_START,
    UNIFORM,
    NORMAL,
)
from trace import references
from read_series import require, sha
from sweep import pinned, load_values
from sweep_inputs import gather
from verify import seal


@lru_cache(maxsize=6)
def paired(engine, seed, last):
    return list(references(engine, [seed, seed + 1], last))


def forecasts(r, y, z, start, test):
    offset = start + np.arange(len(y))
    valid = offset >= 0
    fit = r["model"]
    matched, estimates = predict_mask(y, z[offset.clip(0, len(z) - 1)], fit)
    matched &= valid
    loc = np.flatnonzero(matched)
    if test:
        return (
            int(sum(matched[r["verification_mask"]]))
            if "verification_mask" in r
            else int(sum(matched))
        )
    n = fit.get("fit_count", 0)
    if n:
        require(
            n == min(len(y) - 20, max(24, len(y) // 2)) and usable(y, matched, n),
            "Insufficient fitted-model support",
        )
    else:
        i = r["anchor"]
        a, b, d = fit["parameters"]
        require(
            16 <= len(y) <= 2048
            and min(y) >= 0
            and max(y) <= 1
            and 0 <= i <= len(y) - 12
            and i % 4 == 0
            and 0 <= i + start <= 256
            and fit["rule"] == "places"
            and 3 <= fit["digits"] <= 9
            and type(d) is int
            and d <= 0.25 * 10 ** fit["digits"]
            and abs(b) * d >= 32
            and min(a, a + b) >= -1e-8
            and max(a, a + b) <= 1.00000001
            and matched[i : i + 12].all()
            and support_for_grid(y, matched),
            "Insufficient discrete grid support",
        )
    return dict(
        matched=int(len(loc)),
        matched_indices=loc.tolist(),
        nonmatching_indices=np.flatnonzero(~matched).tolist(),
        fitted_region=n,
        later_matches=int(sum(matched[n:])) if n else None,
        predictions=[float(v) if on else None for v, on in zip(estimates, valid)],
    )


def support(r, cells):
    y = np.asarray([q["value"] for q in cells], float)
    n = len(y)
    eng, seed, k, kind = r["generator"], r["seed"], r["start"], r["kind"]
    require(
        n == r["n"]
        and 12 <= n <= 10000
        and np.isfinite(y).all()
        and np.ptp(y) > 0
        and type(seed) is int
        and type(k) is int
        and r["review_only"] is True,
        "Invalid source or descriptor",
    )
    left, top, right, bt = range_boundaries(r["range"])
    is_vector = left == right or top == bt
    if kind == "monotone order":
        require(
            is_vector
            and eng
            in (
                NORMAL,
                UNIFORM,
                "numpy.default_rng.normal",
                "numpy.default_rng.uniform",
            )
            and ((k == 0 and seed in SMALL) or (0 <= k <= 512 and seed in DEFAULT))
            and n >= 48
            and len(np.unique(y)) >= 20,
            "Invalid order check",
        )
    elif kind == "unit interval grid":
        require(
            is_vector
            and eng in (UNIFORM, "numpy.default_rng.uniform")
            and seed in DEFAULT
            and -n < k <= 256
            and r["model"]["transform"] == "uniform grid"
            and "fit_count" not in r["model"],
            "Invalid grid check",
        )
    elif kind == "filtered sections":
        require(
            is_vector
            and (eng, seed) in WAVES
            and 0 <= k <= MAX_START
            and n >= 128
            and r["anchor"] % 64 == 0
            and 0 <= r["anchor"] + k <= MAX_START
            and 0 <= r["anchor"] <= n - 64,
            "Invalid profile alignment",
        )
    elif kind == "linked short groups":
        w = r["width"]
        require(
            not is_vector
            and (eng, seed) in FAMILIES
            and w == (right - left + 1 if r["order"] == "row-major" else bt - top + 1)
            and type(w) is int
            and 3 <= w <= 6
            and 4 * w <= n <= 64 * w
            and -n < k <= 1024,
            "Invalid group structure",
        )
    else:
        raise ValueError("Unknown pattern type")
    stop = max(10000, ((max(k, 0) + n + 2 + 9999) // 10000) * 10000)
    (_, x, version), (alt, c, _) = paired(eng, seed, stop)
    notes = dict(
        software=version,
        alternate_seed=alt,
        formula_cells=sum(m["formula"] is not None for m in cells),
        addresses=[m["address"] for m in cells],
        observations=y.tolist(),
    )
    controls = [(x, k + 1), (c, k)]
    if kind == "filtered sections":

        def assess(z, j):
            scores = segments(y, z[j : j + n], r["difference"])
            return dict(aligned=concurrent(scores), section_statistics=scores)

        a = assess(x, k)
        require(
            r["anchor"] in a["aligned"] and len(a["aligned"]) >= 2,
            "Filtered checks failed",
        )
        tests = [assess(q, o)["aligned"] for q, o in controls]
        return dict(
            **notes,
            **a,
            status="fluctuations only",
            shifted=tests[0],
            alternate=tests[1],
            control_warning=any(len(t) >= 2 for t in tests),
        )
    if kind == "linked short groups":
        fits = family_fit(y, x, k, w)
        require(
            fits == r["group_models"]
            and family_support(fits)
            and any(0 <= k + m[0] * w <= 1024 for m in fits),
            "Unconfirmed group pattern",
        )
        # Calculate the control using each independently fitted line. Never label
        # the two fitted endpoint observations per group as predicted.
        extras = [family_fit(y, t, j, w) for t, j in controls]
        return dict(
            **notes,
            status="linked groups only",
            groups=[i for i, _ in fits],
            endpoints_fitted=len(fits) * 2,
            interior_confirmations=len(fits) * (w - 2),
            unmatched_groups=sorted(set(range(n // w)) - {i for i, _ in fits}),
            shifted=[i for i, _ in extras[0]],
            alternate=[i for i, _ in extras[1]],
            control_warning=any(family_support(t) for t in extras),
        )
    if kind == "monotone order":
        rs = ranks(y, x[k : k + n])
        require(consistent(rs), "Rank correlation failed")
        checks = [ranks(y, t[j : j + n]) for t, j in controls]
        notes.update(rank=rs, shifted_rank=checks[0], alternate_rank=checks[1])
        rejected = any(consistent(u) for u in checks)
        if r["model"] is None:
            return dict(**notes, status="order only", control_warning=rejected)
        model = r["model"]
        require(
            model.get("fit_count")
            and model["transform"]
            == (
                "truncated normal quantile"
                if eng.endswith("uniform")
                else "exponential with floor"
            ),
            "Incorrect rank model",
        )
        if eng.endswith("uniform"):
            require(model["sign"] == np.sign(rs[0]), "Orientation changed")
    else:
        rejected = False
    full = forecasts(r, y, x, k, False)
    loc = full["matched_indices"]
    tests = [
        forecasts(dict(r, verification_mask=loc), y, t, j, True) for t, j in controls
    ]
    return dict(
        **notes,
        **full,
        status="fitted values",
        shifted=tests[0],
        alternate=tests[1],
        control_warning=bool(rejected or any(t == len(loc) for t in tests)),
    )


def validate(rows, meta, write):
    require(
        len(rows) <= 150 and sum(r["n"] for r in rows) <= 180000,
        "Oversize pattern evidence",
    )
    for i, (r, vals) in enumerate(
        zip(rows, load_values(rows, meta["inputs"]), strict=True), 1
    ):
        expected = support(r, vals)
        if write:
            r.update(id=f"P{i:03d}", verification=expected)
        else:
            require(
                r["id"] == f"P{i:03d}" and r["verification"] == expected,
                "Pattern support changed",
            )
    for name, h in meta["inputs"].items():
        require(sha(Path(name)) == h, "Input changed")


def check(doc, out):
    _, meta = pinned(Path(doc["scan"]))
    require(
        doc["kind"] == "exploratory patterns"
        and all(doc[k] == meta[k] for k in ("scan", "audit", "checksums", "inputs")),
        "Source linkage changed",
    )
    validate(doc["records"], meta, False)
    require(
        (Path(out) / "summary.md").read_text() == summary(doc),
        "Pattern summary changed",
    )
    return dict(
        errors=[],
        warnings=meta["source_warnings"]
        + [
            f"{len(doc['scope']['gaps'])} additional coverage notes. Check patterns.json."
        ],
        originals_checked=len(meta["inputs"]),
    )


def summary(doc):
    rows = doc["records"]
    result = [
        "# Check the measurement before interpreting any pattern",
        "",
        f"{len(rows)} exploratory relationships in {doc['scope']['blocks']} ranges. Read the {len(doc['scope']['gaps'])} coverage notes, manual files and omissions in patterns.json.",
        "",
        "Each method searches many dependent alternatives. Rank, fitted values, grouped replicates and filtered fluctuations are different evidence. Inspect ordinary simulation, measurement, rounding and plotting explanations before relying on a match.",
        "",
    ]
    for r in rows:
        v = r["verification"]
        k = r["start"]
        if "matched" in v:
            heading = f"{v['matched']} of {r['n']} values agree under a fitted rule"
            if v["fitted_region"]:
                n = v["fitted_region"]
                details = f"The first {n} observations set the coefficients. {v['later_matches']} of the remaining {r['n'] - n} agree. The full series informed selection. Roundoff and other conventions could produce different counts."
            else:
                details = f"One quantization grid. The 12-position identification interval starts at position {r['anchor'] + 1}."
            details += f" The shifted and alternate controls matched {v['shifted']} and {v['alternate']} of the agreeing positions. Inspect the model and each exception."
        elif "groups" in v:
            heading = f"{len(v['groups'])} short groups share one alignment"
            details = f"Two endpoints set each scale and intercept. {v['interior_confirmations']} interior positions support the alignment. Examine all unmatched groups. No single group is evidence on its own."
        elif "aligned" in v:
            heading = f"Fluctuations align in {len(v['aligned'])} of {len(v['section_statistics'])} complete sections"
            details = f"Each section spans 64 observations. Difference order {r['difference']}. The original levels have not been reproduced. Check the filter and all unmatched sections."
        else:
            heading = "Only the order of values aligns"
            details = (
                "Spearman correlations for all observations, the first half and the rest were "
                + ", ".join(f"{x:.5f}" for x in v["rank"])
                + ". No value-level prediction is established."
            )
        src = (
            html.escape(
                " · ".join([Path(r["source"]).name, r["sheet"], r["range"], r["order"]])
            )
            .replace(chr(96), "&#96;")
            .replace("[", "&#91;")
            .replace("\n", " ")
            .replace("\r", " ")
        )
        result += [
            f"## {r['id']} · {heading}",
            "",
            src,
            "",
            f"{r['generator']} · seed {r['seed']} · draw index equals zero-based source position plus ({k}). Negative indices have no reference value.",
            "",
            details,
            "",
        ]
        if v["control_warning"]:
            result += [
                "**A control also matched. Do not rely on this observation.**",
                "",
            ]
    return "\n".join(result)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scan", type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    try:
        require(
            not a.out.exists()
            and not a.out.is_symlink()
            and a.scan.resolve() not in a.out.resolve().parents,
            "Choose a new directory outside the scan",
        )
        audit, info = pinned(a.scan)
        require(
            all(Path(f).parent not in a.out.resolve().parents for f in info["inputs"]),
            "Keep the output outside the reader folder",
        )
        bank, scope = gather(audit)
        hits = run(bank, scope)
        validate(hits, info, True)
        doc = dict(
            **info,
            kind="exploratory patterns",
            utc=datetime.now(timezone.utc).isoformat(),
            scope=scope,
            records=hits,
        )
        text = json.dumps(doc, indent=2, allow_nan=False, ensure_ascii=False)
        a.out.mkdir(parents=True)
        (a.out / "patterns.json").write_text(text + "\n")
        (a.out / "summary.md").write_text(summary(doc))
        seal(a.out)
        print(
            len(hits),
            "exploratory records.",
            len(scope["gaps"]),
            "coverage notes. See patterns.json.",
        )
    except (OSError, TypeError, ValueError, KeyError, ArithmeticError, IndexError) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
