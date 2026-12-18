"""Fixed tests for exploratory series relationships. No search over seeds in this file."""

import numpy as np
from scipy.stats import rankdata
from scipy.optimize import least_squares
from scipy.special import ndtri
from long_search import rounded, longest
from read_series import require
from replay_fit import error_limit, step


def agreement(a, b):
    a, b = a - a.mean(), b - b.mean()
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if not na or not nb:
        return 0.0
    return float(np.clip((a / na) @ (b / nb), -1, 1))


def ranks(y, z):
    def rho(a, b):
        return agreement(rankdata(a), rankdata(b))

    mid = len(y) // 2
    return [rho(y, z), rho(y[:mid], z[:mid]), rho(y[mid:], z[mid:])]


def consistent(rs):
    return (
        abs(rs[0]) >= 0.97
        and min(np.sign(rs[0]) * rs[1], np.sign(rs[0]) * rs[2]) >= 0.94
    )


def quantile_fit(y, u):
    # Four parameters describe one monotone inverse CDF. Fit the first portion only.
    # All bounds are on probabilities and on the standardized response scale.
    center = float(y.mean())
    sd = float(y.std())
    if not sd:
        return
    t = (y - center) / sd

    def objective(b):
        return b[0] + b[1] * ndtri(b[2] + (b[3] - b[2]) * u) - t

    if np.min(u) <= 0 or np.max(u) >= 1:
        return
    p = least_squares(
        objective,
        [0, 1, 0.025, 0.975],
        bounds=([-50, 0.05, 1e-12, 0.500001], [50, 100, 0.499999, 1 - 1e-12]),
        max_nfev=300,
        xtol=1e-13,
        gtol=1e-13,
        ftol=1e-13,
    )
    if not p.success or max(abs(p.fun)) > 0.0001:
        return
    return [
        float(center + sd * p.x[0]),
        float(sd * p.x[1]),
        float(p.x[2]),
        float(p.x[3]),
    ]


def fitted_orders(y, z, is_uniform, orientation):
    # The seed and orientation were selected in discovery. This checks transfer
    # of the fitted scale and transformation to the rest of the same series.
    n = min(len(y) - 20, max(24, len(y) // 2))
    a = y[:n]
    x = z[:n]
    if is_uniform:
        if orientation < 0:
            x = 1 - x
        b = quantile_fit(a, x)
        if b:
            yield dict(
                transform="truncated normal quantile",
                parameters=b,
                sign=orientation,
                fit_count=n,
            )
    elif min(a) > 0 and np.sum(a == a.min()) >= 3:
        mask = a > a.min()
        if mask.sum() < 16 or np.unique(a[mask]).size < 12:
            return
        # Exclude the floor only while estimating log parameters. Score all cells.
        slope, intercept = np.polyfit(x[mask], np.log(a[mask]), 1)
        if not np.isfinite([slope, intercept]).all():
            return
        # A robust fit accommodates a lower recording limit. Every fitted point
        # remains in evaluation, including the floor, extreme values and outliers.
        shift = float(np.min(a))
        scale = max(float(np.median(a)), float(np.ptp(a)) / 100)
        if not np.isfinite(scale) or scale <= 0:
            return
        r = a / scale
        floor = shift / scale

        def residual(t):
            val = t[2] + np.exp(np.clip(t[0] + t[1] * x, -70, 70))
            return np.maximum(floor, val) - r

        start = [intercept - np.log(scale), slope, 0.0]
        for loss_width in (0.001, 0.00001):
            p = least_squares(
                residual,
                start,
                loss="soft_l1",
                f_scale=loss_width,
                max_nfev=250,
                xtol=1.0e-12,
                gtol=1.0e-12,
                ftol=1.0e-12,
            )
            start = p.x
        if p.success and np.isfinite(p.x).all() and abs(p.x[2]) <= 1:
            intercept, slope, delta = (
                float(p.x[0] + np.log(scale)),
                float(p.x[1]),
                float(p.x[2] * scale),
            )
        else:
            delta = 0.0
        if abs(slope) < 1.0e-12:
            return
        yield dict(
            transform="exponential with floor",
            parameters=[float(intercept), float(slope), shift, delta],
            fit_count=n,
        )


def predict(model, z):
    p = model["parameters"]
    require(len(p) <= 4 and np.isfinite(p).all(), "Invalid numerical parameters")
    if model["transform"] == "truncated normal quantile":
        require(
            len(p) == 4
            and p[1] > 0
            and 0 < p[2] < p[3] < 1
            and model["sign"] in [-1, 1],
            "Invalid quantile model",
        )
        u = z if model["sign"] > 0 else 1 - z
        return p[0] + p[1] * ndtri(p[2] + (p[3] - p[2]) * u)
    if model["transform"] == "exponential with floor":
        require(len(p) == 4 and p[2] > 0 and p[1] != 0, "Invalid exponential model")
        return np.maximum(p[2], p[3] + np.exp(np.clip(p[0] + p[1] * z, -690, 690)))
    if model["transform"] == "uniform grid":
        require(
            len(p) == 3 and type(p[2]) is int and 8 <= p[2] <= 20000 and p[1] != 0,
            "Invalid grid",
        )
        return np.rint((p[0] + p[1] * z) * p[2]) / p[2]
    raise ValueError("Unexpected model")


def export_rules(y):
    tol = error_limit(y)
    if tol >= 1e-5 * np.std(y):
        return
    digits = step(y)
    if digits is not None and 0 <= digits <= 10:
        yield "places", digits
    for i in range(4, 11):
        if max(abs(rounded(y, "significant", i) - y)) <= tol:
            yield "significant", i
            break


def predict_mask(y, z, model):
    rule, d = model["rule"], model["digits"]
    require(
        type(d) is int
        and (
            (rule == "places" and 0 <= d <= 10)
            or (rule == "significant" and 4 <= d <= 10)
        ),
        "Invalid rounding",
    )
    pred = rounded(predict(model, z), rule, d)
    require(
        np.isfinite(pred).all() and error_limit(y) < 1e-5 * np.std(y),
        "Insufficient resolution",
    )
    return np.abs(pred - y) <= error_limit(y), pred


def best_model(y, z, is_uniform, sign):
    best = None
    for p in fitted_orders(y, z, is_uniform, sign):
        n = p["fit_count"]
        for mode, digits in export_rules(y[:n]):
            rule = dict(**p, rule=mode, digits=digits)
            ok, _ = predict_mask(y, z, rule)
            if usable(y, ok, n) and (not best or int(ok.sum()) > best[0]):
                best = (int(ok.sum()), rule)
    return best[1] if best else None


def usable(y, ok, n):
    # A floor alone can never supply the support.
    informative = (y > np.min(y)) & (y < np.max(y))
    return (
        ok.mean() >= 0.45
        and ok[n:].mean() >= 0.35
        and sum(ok[n:] & informative[n:]) >= 10
        and np.unique(y[ok]).size >= 20
        and np.unique(y[n:][ok[n:]]).size >= 10
    )


def alignment(y, z, order):
    a, b = np.diff(y, n=order), np.diff(z, n=order)
    if not np.std(a) or not np.std(b):
        return (0.0, 0.0)
    return agreement(a, b), float(
        ((a - a.mean()) @ (b - b.mean())) / ((b - b.mean()) @ (b - b.mean()))
    )


def segments(y, z, order):
    require(order in (1, 3), "Unknown difference order")
    return [
        [i, *alignment(y[i : i + 64], z[i : i + 64], order)]
        for i in range(0, len(y) - 63, 64)
    ]


def concurrent(records):
    # Count non-overlapping sections with consistent sign and scale only.
    eligible = [(i, r, s) for i, r, s in records if abs(r) >= 0.9995 and s]
    if len(eligible) < 2:
        return []
    return max(
        ([i for i, r, u in eligible if abs(u / s - 1) < 0.1] for _, _, s in eligible),
        key=len,
    )


def support_for_grid(y, mask):
    return (
        int(mask.sum()) >= 16 and longest(mask) >= 14 and np.unique(y[mask]).size >= 12
    )


def line(y, z):
    # Fit the first and last. The intervening entries must follow without fitting.
    if np.ptp(y) == 0 or np.ptp(z) == 0 or abs(z[-1] - z[0]) < 1.0e-5:
        return
    b = (y[-1] - y[0]) / (z[-1] - z[0])
    a = y[0] - b * z[0]
    if abs(b) * np.ptp(z) < 0.999999 * np.ptp(y):
        return
    tol = 1.0e-10 * np.ptp(y)
    if error_limit(y) > tol or max(abs(y - a - b * z)) > tol:
        return
    return [float(a), float(b)]


def family_fit(y, z, start, size):
    fits = []
    for i in range(len(y) // size):
        j = i * size
        if j + start < 0 or j + start + size > len(z):
            continue
        model = line(y[j : j + size], z[j + start : j + start + size])
        if model is not None:
            fits.append([i, model])
    return fits


def family_support(fits):
    subset = set(i for i, _ in fits)
    # At least four distinct groups. At most one interruption in the shortest supporting run.
    return (
        len(fits) >= 4
        and len(set(tuple(p) for _, p in fits)) >= 3
        and any(len(subset.intersection(range(i, i + 5))) >= 4 for i in subset)
    )
