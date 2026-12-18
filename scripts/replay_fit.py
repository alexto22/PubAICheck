"""Candidate verification in original units. No use of a digit test as proof of origin."""

from math import log2
import numpy as np


def step(y):
    """Smallest decimal count representing all values, irrespective of display formatting."""
    if not np.isfinite(y).all() or np.max(np.abs(y)) > 1e100:
        return None
    slack = np.abs(np.spacing(np.abs(y))) * 8
    for digits in range(13):
        if np.all(np.abs(y - np.round(y, digits)) <= slack):
            return digits
    return None


def design(z, degree=0, covariate=None):
    """The final term is always the generator. Covariates are ordered observations."""
    t = (
        np.arange(len(z), dtype=float)
        if covariate is None
        else np.asarray(covariate, float)
    )
    if degree:
        span = np.ptp(t)
        if not np.isfinite(span) or not span:
            return None
        t = (t - t[0]) / span
    return np.column_stack([*(t**d for d in range(degree + 1)), z])


def error_limit(y):
    return max(8.0 * float(abs(np.spacing(np.max(abs(y))))), 2e-12 * float(np.ptp(y)))


def solve(z, y, degree=0, covariate=None, pixel=None, unordered=False):
    """Fit within all rounding bins. Prefer a simple recipe only if every point agrees."""
    n = len(y)
    spread = float(np.ptp(y))
    if (
        n < 6
        or spread <= 0
        or max(abs(y)) > 1e100
        or not np.isfinite(y).all()
        or len(np.unique(y)) < min(6, n)
    ):
        return None
    x = design(z, degree, covariate)
    if x is None or not np.isfinite(x).all():
        return None
    beta, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    if rank < len(beta) or not beta[-1]:
        return None
    digits = None if pixel else step(y)
    numerical = error_limit(y)
    radius = float(
        pixel or (0.5 * 10 ** (-digits) if digits is not None else numerical)
    )
    # Rank against the variation left after removing a trend, never the height of the trend.
    sigma = float(np.std(y - x[:, :-1] @ np.linalg.lstsq(x[:, :-1], y, rcond=None)[0]))
    if not sigma or radius / sigma > 0.13 or abs(beta[-1]) * np.std(z) < sigma * 0.93:
        return None
    # Conservative resolution gate for short sequences. A descriptive filter, not a P value.
    # Charge for searching both orderings, all fitted parameters, and rank sorting.
    grain = max(radius, numerical) / sigma
    resolution = (n - len(beta)) * min(32.0, max(0.0, -log2(4 * grain)))
    if unordered:
        resolution -= sum(log2(i) for i in range(2, n + 1))
    if resolution < 52 or (n < 8 and grain > 1e-5):
        return None
    raw = x @ beta
    if max(abs(y - raw)) > radius * np.sqrt(n) + numerical:
        return None

    def attempt(b):
        if not b[-1]:
            return None
        v = x @ b
        expected = np.round(v, digits) if digits is not None else v
        if np.any(abs(y - expected) > (radius if pixel else numerical)):
            return None
        return (b, v, expected)

    found = None
    if digits is not None:
        # Prefer fewer decimals when rounding makes several affine recipes possible.
        for k in range(13):
            found = attempt(np.round(beta, k))
            if found:
                break
    if not found:
        found = attempt(beta)
    if not found and digits is not None and radius > numerical and n <= 4096:
        # Solve for small changes to the least-squares coefficients in rounding units.
        from scipy.optimize import linprog

        u = (y - raw) / radius
        A = np.concatenate([x, -x])
        lp = linprog(
            [0.0] * len(beta) + [1.0],
            A_ub=np.column_stack([A, -np.ones(2 * n)]),
            b_ub=np.r_[u, -u],
            bounds=[(None, None)] * len(beta) + [(0.0, None)],
            method="highs",
        )
        if lp.success and lp.x[-1] <= 1.000001:
            found = attempt(beta + radius * lp.x[:-1])
    if not found:
        return None
    b, v, pred = found
    return dict(
        n=n,
        scale=float(b[-1]),
        intercept=float(b[0]),
        trend=b[1:-1].tolist(),
        decimals=digits,
        plot_tolerance=pixel,
        tolerance=radius if pixel else numerical,
        max_error=float(np.max(abs(y - pred))),
        raw_max_error=float(np.max(abs(y - v))),
        resolution_index=round(resolution, 2),
        fit_n=n,
        matched=n,
        coefficients=b.tolist(),
        predicted=pred,
    )


def predict(z, result, covariate=None):
    x = design(z, len(result["trend"]), covariate)
    v = x @ result["coefficients"]
    if result.get("transformation"):
        v = inverse_link(v, result["transformation"])
    if result.get("clipping"):
        v = np.clip(v, *result["clipping"])
    if result.get("scientific_below"):
        return fixed_scientific(v, result["decimals"], result["significant"])
    return np.round(v, result["decimals"]) if result["decimals"] is not None else v


def extend(z, y, width, pixel=None):
    """Find the longest verified prefix from a nominated location. Never drop an internal point."""
    initial = solve(z[:width], y[:width], pixel=pixel)
    if not initial and width >= 8 and len(y) > width:
        # Coarser measurements can need more than eight independent values
        # before they pass the resolution gate. Never relax the acceptance rule.
        for length in (12, 16, 24, 32, 48, 64, 96, 128):
            m = min(len(y), length)
            if m <= width:
                continue
            initial = solve(z[:m], y[:m], pixel=pixel)
            if initial:
                width = m
                break
            if m == len(y):
                break
    if not initial:
        return None
    if len(y) == width:
        return initial
    # Use a wider *proposal* interval for fits to short prefixes. Acceptance always uses solve().
    de = initial["decimals"]
    rad = pixel or (0.5 * 10**-de if de is not None else initial["tolerance"])
    est = initial["scale"] * z + initial["intercept"]
    bad = np.flatnonzero(abs(y - est) > (8 + np.abs(z)) * rad)
    upper = max(width, int(bad[0])) if bad.size else len(y)
    if upper == width:
        return initial
    check = solve(z[:upper], y[:upper], pixel=pixel)
    if check:
        return check
    # With fixed precision, feasibility is monotone. Mixed precision can only reduce recall here.
    lo = width
    while upper > lo + 1:
        mid = (lo + upper) // 2
        attempt = solve(z[:mid], y[:mid], pixel=pixel)
        if attempt:
            lo, initial = mid, attempt
        else:
            upper = mid
    return initial


def inverse_link(values, link):
    if link == "lognormal":
        return np.exp(values)
    if link == "logit":
        from scipy.special import expit

        return expit(values)
    raise ValueError("unsupported transformation")


def transform(y, link):
    if link == "lognormal":
        return np.log(y)
    if link == "logit":
        from scipy.special import logit

        return logit(y)
    raise ValueError("unsupported transformation")


def nonlinear(z, y, link, covariate=None):
    """Only accept a complete forward replay, in the original observation units."""
    if (
        len(y) < 12
        or len(set(y)) < 10
        or min(y) <= 0
        or (link == "logit" and max(y) >= 1)
    ):
        return
    vals = transform(y, link)
    if not np.isfinite(vals).all() or np.ptp(vals) > 120:
        return
    n = len(y)
    digits = step(y)
    tol = error_limit(y)
    radius = max(tol, 0.5 * 10 ** (-digits)) if digits is not None else tol
    if min(y) <= radius or (link == "logit" and max(y) >= 1 - radius):
        return
    a, b = transform(y - radius, link), transform(y + radius, link)
    degree = 0 if covariate is None else 1
    X = design(z, degree, covariate)
    if X is None:
        return
    cov = X[:, :-1]
    sigma = float(np.std(vals - cov @ np.linalg.lstsq(cov, vals, rcond=None)[0]))
    if not sigma or not np.isfinite(a + b).all():
        return
    res = (n - 2 - degree) * min(
        32.0, -log2(max(1e-20, float(np.max(b - a)) * 2 / sigma))
    )
    if res < 66:
        return
    beta, _, rank, _ = np.linalg.lstsq(X, vals, rcond=None)
    if rank < len(beta) or abs(beta[-1]) * np.std(z) < 0.94 * sigma:
        return

    def okay(coef):
        if not coef[-1]:
            return
        with np.errstate(over="ignore", invalid="ignore"):
            raw = inverse_link(X @ coef, link)
            pred = raw if digits is None else np.round(raw, digits)
        if np.isfinite(pred).all() and np.max(abs(y - pred)) <= tol:
            return dict(
                n=n,
                scale=float(coef[-1]),
                intercept=float(coef[0]),
                trend=coef[1:-1].tolist(),
                transformation=link,
                decimals=digits,
                plot_tolerance=None,
                tolerance=tol,
                max_error=float(np.max(abs(y - pred))),
                raw_max_error=float(np.max(abs(y - raw))),
                resolution_index=round(res, 2),
                fit_n=n,
                matched=n,
                coefficients=coef.tolist(),
                predicted=pred,
            )

    for k in range(13):
        hit = okay(beta.round(k))
        if hit:
            return hit
    hit = okay(beta)
    if hit:
        return hit
    if digits is None:
        return
    from scipy.optimize import linprog

    width = (b - a) / 2
    if min(width) <= 0:
        return
    m = (a + b) / 2
    scale = np.median(width)
    x = X * (scale / width)[:, None]
    u = (m - X @ beta) / width
    sol = linprog(
        [0.0] * len(beta) + [1.0],
        A_ub=np.column_stack([np.vstack((x, -x)), -np.ones(n * 2)]),
        b_ub=np.r_[u, -u],
        bounds=[(None, None)] * len(beta) + [(0.0, None)],
        method="highs",
    )
    if sol.success and sol.x[-1] <= 1.00001:
        return okay(beta + scale * sol.x[:-1])


def bounds_for(y):
    lo, hi = float(min(y)), float(max(y))
    bounds = [lo if sum(y == lo) >= 2 else None, hi if sum(y == hi) >= 2 else None]
    if bounds == [None, None]:
        return None, None
    keep = np.ones(len(y), bool)
    if bounds[0] is not None:
        keep &= y > lo
    if bounds[1] is not None:
        keep &= y < hi
    if keep.sum() < max(12, len(y) * 0.4) or len(set(y[keep])) < 10:
        return None, None
    return bounds, keep


def censored(z, y):
    bounds, keep = bounds_for(y)
    if bounds is None:
        return
    fit = solve(z[keep], y[keep])
    if not fit or fit["resolution_index"] < 66:
        return
    raw = fit["intercept"] + fit["scale"] * z
    raw = np.clip(raw, *bounds)
    digits = fit["decimals"]
    pred = raw if digits is None else np.round(raw, digits)
    if np.max(abs(y - pred)) > error_limit(y):
        return
    fit.update(
        n=len(y),
        matched=len(y),
        predicted=pred,
        clipping=bounds,
        tolerance=error_limit(y),
        unclipped=np.flatnonzero(keep).tolist(),
        max_error=float(np.max(abs(y - pred))),
        raw_max_error=float(np.max(abs(y - raw))),
    )
    return fit


def fixed_scientific(v, digits, sig):
    """One deterministic export convention across a complete span. Never fit precision per cell."""
    result = np.round(v, digits)
    small = (np.abs(v) < 0.001) & (v != 0)
    result[small] = [float(format(x, f".{sig}g")) for x in v[small]]
    return result


def exported_prefix(z, y):
    """Check simple unit conversions with fixed / scientific precision at 0.001.

    Both regimes need support. Every retained cell must reproduce the deterministic
    forward rounding and the generator's positions remain consecutive.
    """
    if len(y) < 12:
        return
    y0 = y[:12]
    small = np.abs(y0) < 0.001
    if min(small.sum(), 12 - small.sum()) < 2 or len(np.unique(y0)) < 9:
        return
    if np.ptp(y0) > 0.25 or np.ptp(y0) < 1.0e-5:
        return
    m = step(y0[~small])
    if m is None or not 3 <= m <= 8:
        return
    slope = np.linalg.lstsq(design(z[:12]), y0, rcond=None)[0]
    if abs(slope[1]) < 1.0e-15:
        return
    sd = float(np.std(y0))
    grain = 0.5 * 10**-m / sd
    if grain > 0.025 or max(abs(y0 - (slope[0] + slope[1] * z[:12]))) > 10**-m * 3:
        return
    recipes = 0
    best = None
    for decimals in range(1, 10):
        a, b = np.round(slope, decimals)
        if b == 0 or np.max(abs(a + b * z[:12] - y0)) > 10**-m * 0.501:
            continue
        for sig in range(4, 10):
            recipes += 1
            trial = fixed_scientific(a + b * z[:12], m, sig)
            if not np.all(abs(y0 - trial) <= error_limit(y0)):
                continue
            v = a + b * z
            pred = fixed_scientific(v, m, sig)
            mismatch = np.flatnonzero(abs(y - pred) > error_limit(y0))
            n = int(mismatch[0]) if len(mismatch) else len(y)
            if n < 12 or (best and best["n"] >= n):
                continue
            precision = (n - 2) * min(32.0, -log2(4 * grain)) - log2(54)
            if precision < 52:
                continue
            best = dict(
                n=n,
                scale=float(b),
                intercept=float(a),
                trend=[],
                decimals=m,
                scientific_below=0.001,
                significant=sig,
                tolerance=error_limit(y[:n]),
                max_error=float(max(abs(y[:n] - pred[:n]))),
                raw_max_error=float(max(abs(y[:n] - v[:n]))),
                resolution_index=round(precision, 2),
                fit_n=n,
                matched=n,
                coefficients=[float(a), float(b)],
                predicted=pred[:n],
                plot_tolerance=None,
            )
    if best:
        best["format_recipes"] = recipes
    return best
