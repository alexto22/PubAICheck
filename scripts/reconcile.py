"""Audit a stated risk set or rate under explicit assumptions. No inferred subject identity."""

import argparse
import json
import math
import os
from fractions import Fraction
from itertools import permutations
from pathlib import Path

from reader_access import require_source

from read_series import require, sha


def number(x, lo=0):
    require(
        type(x) in (int, float) and math.isfinite(x) and x >= lo,
        "Invalid quantity or time",
    )
    return x


def text(row, name):
    require(isinstance(row[name], str) and row[name].strip(), "Missing " + name)
    return row[name]


def ratecheck(plan):
    rows = plan["rates"]
    g = list(dict.fromkeys(text(r, "group") for r in rows))
    periods = list(dict.fromkeys(text(r, "period") for r in rows))
    grid = {(r["period"], r["group"]): r for r in rows}
    require(
        1 <= len(g) <= 4
        and len(grid) == len(rows) == len(g) * len(periods)
        and len(rows) <= 1000,
        "Need the same 1 to 4 groups per period with unique records",
    )
    scales = plan["scales"]
    require(
        1 <= len(scales) <= 10 and len(set(scales)) == len(scales),
        "Choose 1 to 10 unique scales",
    )
    for s in scales:
        number(s, 1)
    for r in rows:
        for k in ("count_ref", "denominator_ref", "display_ref"):
            text(r, k)
        for key in (
            "count",
            "denominator",
            "denominator_abs_error",
            "displayed",
            "display_abs_error",
        ):
            number(r[key])
        require(
            type(r["count"]) is int and r["denominator"] > r["denominator_abs_error"],
            "Require exact counts and positive denominator interval",
        )
    detail = []
    summary = []
    for ordering in permutations(g):
        mapping = dict(zip(g, ordering))
        for scale in scales:
            checks = []
            for r in rows:
                alternate = grid[r["period"], mapping[r["group"]]]
                n = r["count"]
                den = alternate["denominator"]
                u = alternate["denominator_abs_error"]
                obs = r["displayed"]
                dy = r["display_abs_error"]
                estimate = n * scale / den
                lower = n * scale / (den + u)
                upper = n * scale / (den - u)
                record = dict(
                    period=r["period"],
                    group=r["group"],
                    denominator_group=alternate["group"],
                    scale=scale,
                    count=n,
                    denominator=den,
                    displayed=obs,
                    expected=estimate,
                    minimum=lower,
                    maximum=upper,
                    observed_min=max(0, obs - dy),
                    observed_max=obs + dy,
                    absolute_gap=abs(estimate - obs),
                    compatible=lower <= obs + dy and upper >= obs - dy,
                    count_ref=r["count_ref"],
                    display_ref=r["display_ref"],
                    denominator_ref=alternate["denominator_ref"],
                )
                checks.append(record)
            detail.extend(checks)
            summary.append(
                dict(
                    denominator_mapping=mapping,
                    scale=scale,
                    compatible=sum(t["compatible"] for t in checks),
                    total=len(checks),
                    largest_gap=max(t["absolute_gap"] for t in checks),
                    mean_absolute_gap=sum(t["absolute_gap"] for t in checks)
                    / len(checks),
                )
            )
    return dict(
        scenarios=summary,
        rows=detail,
        assumption="Counts and displayed groups fixed. Pairings and units tested across all periods. Intervals are extraction bounds, not confidence intervals. A fit cannot establish which label is wrong.",
    )


def riskcheck(plan):
    shifts = plan["visit_shifts"]
    require(
        len(set(shifts)) == len(shifts) <= 20 and 0 in shifts,
        "Include an unshifted comparison and unique shifts",
    )
    for x in shifts:
        number(x, -1e8)
    names = set()
    groups = []
    for g in plan["groups"]:
        name = text(g, "group")
        require(name not in names, "Repeated group")
        names.add(name)
        text(g, "cohort_assumption")
        events = g["events"]
        visits = g["visits"]
        require(
            0 < len(events) <= 10000 and len(visits) <= 1000,
            "Invalid number of exits or visits",
        )
        bytime = {}
        subjects = {}
        refs = set()
        for v in events:
            label = text(v, "ref")
            require(label not in refs, "Repeated event locator")
            refs.add(label)
            time = number(v["time"])
            event = v["event"]
            require(
                type(event) is int and event in (0, 1),
                "Only 1 event or 0 right censor supported",
            )
            bytime.setdefault(time, [0, 0])[event] += 1
            if "subject" in v:
                sid = text(v, "subject")
                require(sid not in subjects, "Repeated subject exit")
                subjects[sid] = time
        require(
            len(subjects) in (0, len(events)), "Use subject keys throughout or nowhere"
        )
        risk = len(events)
        km = Fraction(1, 1)
        curve = []
        for t, (c, e) in sorted(bytime.items()):
            km *= Fraction(risk - e, risk)
            curve.append(
                dict(
                    time=t,
                    at_risk=risk,
                    events=e,
                    censored=c,
                    remaining=risk - e - c,
                    survival_percent=float(100 * km),
                )
            )
            risk -= e + c
        require(risk == 0, "Incomplete follow-up")
        seen = set()
        checks = []
        for x in visits:
            t = number(x["time"])
            n = x["count"]
            require(t not in seen, "Duplicate visit time")
            seen.add(t)
            loc = text(x, "ref")
            require(type(n) is int and n >= 0, "Need a nonnegative observation count")
            keys = x.get("subjects")
            if keys is not None:
                require(
                    subjects
                    and len(set(keys)) == len(keys) == n
                    and set(keys) <= set(subjects),
                    "Visit needs unique known subject keys",
                )
            for shift in shifts:
                at = t + shift
                if at < 0:
                    checks.append(
                        dict(time=t, shift=shift, ref=loc, status="before time origin")
                    )
                    continue
                capacity = sum(v["time"] >= at for v in events)
                after = sum(v["time"] > at for v in events)
                alive = sum(v["event"] == 0 or v["time"] >= at for v in events)
                checks.append(
                    dict(
                        time=t,
                        shift=shift,
                        tested_time=at,
                        ref=loc,
                        observations=n,
                        maximum_same_day_allowed=capacity,
                        maximum_strictly_later=after,
                        maximum_ignoring_earlier_censoring=alive,
                        excess_over_followup=max(0, n - capacity),
                        excess_even_if_censored_retained=max(0, n - alive),
                        known_subject_conflicts=None
                        if keys is None
                        else [k for k in keys if subjects[k] < at],
                    )
                )
        plots = []
        for v in g.get("curve_checks", []):
            ref = text(v, "ref")
            day = number(v["time"])
            obs = number(v["observed_percent"])
            bound = number(v["tolerance_pp"])
            require(obs <= 100 and bound <= 100, "Percent out of range")
            expected = next(
                (a["survival_percent"] for a in reversed(curve) if a["time"] <= day),
                100.0,
            )
            extrapolated = day > curve[-1]["time"] and expected > 0
            plots.append(
                dict(
                    time=day,
                    ref=ref,
                    displayed_percent=obs,
                    expected_percent=None if extrapolated else expected,
                    compatible=None if extrapolated else abs(obs - expected) <= bound,
                    tolerance_pp=bound,
                )
            )
        groups.append(
            dict(
                group=name,
                n=len(events),
                events=sum(v["event"] for v in events),
                subjects_known=bool(subjects),
                life_table=curve,
                visits=checks,
                curve_checks=plots,
            )
        )
    require(groups, "No groups")
    return dict(
        groups=groups,
        assumption="One row per subject. All enter together. No delayed entry, weights, competing risks or replacement. Events precede same-time censoring. Positive excess is conditional on shared subjects, observation clock and follow-up. A censor is not a death. Counts alone cannot establish identity.",
    )


def reporting(plan):
    """Compare transcribed unadjusted P values with explicitly specified tests."""
    import re
    from decimal import Decimal
    import scipy
    from scipy import stats

    def printed(s):
        require(
            isinstance(s, str)
            and re.fullmatch(
                r"[+-]?(?:[0-9]{1,10}(?:\.[0-9]{1,14})?|\.[0-9]{1,14})(?:[eE][+-]?[0-9]{1,2})?",
                s,
            ),
            "Use quoted numbers preserving printed precision",
        )
        n = Decimal(s)
        half = Decimal("0.5").scaleb(n.as_tuple().exponent)
        return float(n), float(n - half), float(n + half)

    def one(row):
        ref = text(row, "ref")
        if row.get("adjustment") != "none":
            return dict(ref=ref, status="unchecked", reason="Adjusted or unknown P")
        test = text(row, "test")
        tail = text(row, "tail")
        supplied = row["df"]
        require(test in ("t", "z", "pearson", "F", "chi2"), "Unsupported test")
        require(
            isinstance(supplied, list)
            and len(supplied) == {"F": 2, "z": 0}.get(test, 1),
            "Check the number of degrees of freedom",
        )
        dfs, bounds = [], []
        for token in supplied:
            if type(token) is int and 1 <= token <= 100000000:
                dfs.append(token)
                bounds.append((token, token))
            elif (
                test in ("t", "F")
                and isinstance(token, str)
                and re.fullmatch(r"\d{1,8}\.\d{1,8}", token)
            ):
                mid, left_df, right_df = printed(token)
                require(
                    left_df > 0 and right_df <= 100000000,
                    "Invalid printed degrees of freedom",
                )
                dfs.append(mid)
                bounds.append((left_df, right_df))
            else:
                raise ValueError(
                    "Use exact positive integer df or quote rounded decimal df for t and F"
                )
        value, lo, hi = printed(row["stat"])
        require(abs(value) <= 1e8, "Statistic outside supported range")
        if test in ("F", "chi2"):
            require(tail == "upper" and value >= 0, "Need nonnegative upper-tail test")
            lo = max(0, lo)
            sf = (stats.f if test == "F" else stats.chi2)(*dfs).sf
        else:
            require(tail in ("two", "upper", "lower"), "Unknown tail")
            if test == "pearson":
                require(abs(value) <= 1, "Invalid Pearson correlation")
                lo, hi = max(-1, lo), min(1, hi)
                # Under zero correlation, (r+1)/2 follows Beta(df/2, df/2).
                beta = stats.beta(dfs[0] / 2, dfs[0] / 2)

                def sf(x):
                    return beta.cdf((1 - x) / 2)
            else:
                sf = stats.norm.sf if test == "z" else stats.t(*dfs).sf

        def probability(x):
            if tail == "two":
                return min(1.0, 2 * float(sf(abs(x))))
            return float(sf(-x if tail == "lower" else x))

        ps = [probability(x) for x in (lo, value, hi)]
        if lo <= 0 <= hi:
            ps.append(probability(0))
        if any(a != b for a, b in bounds):
            # A chi-square variate grows stochastically with its df. Bound the
            # variate and its divisor separately. For F this avoids assuming
            # that the tail is monotonic in either normalized degree of freedom.
            if test == "F":
                (al, ah), (bl, bh) = bounds
                ps.extend(
                    (
                        float(stats.f.sf(hi * (ah / al) * (bh / bl), al, bh)),
                        float(stats.f.sf(lo * (al / ah) * (bl / bh), ah, bl)),
                    )
                )
            else:
                # T = Z / sqrt(V/df). Evaluate both extreme scale ratios.
                a, b = bounds[0]
                for v, divisor in ((a, b), (b, a)):
                    for x in (lo, hi):
                        u = x * math.sqrt(v / divisor)
                        if tail == "two":
                            ps.append(min(1.0, 2 * float(stats.t.sf(abs(u), v))))
                        else:
                            ps.append(
                                float(stats.t.sf(-u if tail == "lower" else u, v))
                            )
        require(
            all(math.isfinite(p) and p > 0 for p in ps),
            "Boundary or numerical underflow, check independently",
        )
        low, high = min(ps), max(ps)
        p, left, right = printed(row["p"])
        op = row["op"]
        require(0 <= p <= 1 and op in ("=", "<", "<=", ">", ">="), "Invalid P claim")
        require(not (p == 0 and op == "<" or p == 1 and op == ">"), "Impossible bound")
        if op != "=":
            left, right = (0, p) if op.startswith("<") else (p, 1)
        left, right = max(0.0, left), min(1.0, right)

        # Treat ties at rounding boundaries conservatively.
        def below(a, b):
            return a < b and not math.isclose(a, b, rel_tol=1e-12)

        mismatch = below(high, left) or below(right, low)
        alpha = number(plan["alpha"])
        require(0 < alpha < 1, "Invalid alpha")
        reported_below = below(right, alpha) or (op == "<" and p == alpha)
        flip = mismatch and (
            (reported_below and low >= alpha) or (left >= alpha and below(high, alpha))
        )
        return dict(
            ref=ref,
            status="mismatch" if mismatch else "compatible",
            p_at_printed_stat=ps[1],
            possible_p=[low, high],
            reported_interval=[left, right],
            decision_reversal=flip,
            df_intervals=bounds,
        )

    rows = plan["rows"]
    require(isinstance(rows, list) and 1 <= len(rows) <= 1000, "Supply 1–1000 results")
    require(0 < number(plan["alpha"]) < 1, "Invalid alpha")
    results = []
    for row in rows:
        ref = text(row, "ref")
        try:
            results.append(one(row))
        except (KeyError, ValueError, TypeError, OverflowError) as e:
            results.append(dict(ref=ref, status="unchecked", reason=str(e)))
    return dict(
        rows=results,
        scipy=scipy.__version__,
        interpretation="Reporting only. Verify transcription, null distribution, tails and adjustment. A discrepancy does not establish fabrication.",
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    os.umask(0o077)
    try:
        require(
            not a.out.exists() and not a.out.is_symlink(),
            "Choose a new output directory",
        )
        require(a.plan.stat().st_size < 10000000, "Split large plans")
        plan = json.loads(a.plan.read_text())
        require_source(plan.get("source", ""), plan.get("access", ""))
        text(plan, "source")
        text(plan, "assumptions")
        kind = plan["kind"]
        checks = {"followup": riskcheck, "rates": ratecheck, "reporting": reporting}
        require(kind in checks, "Select rates, followup or reporting")
        result = checks[kind](plan)
        doc = json.dumps(
            dict(
                plan=plan,
                plan_sha256=sha(a.plan),
                code_sha256=sha(Path(__file__)),
                result=result,
            ),
            allow_nan=False,
            indent=2,
        )
        a.out.mkdir(parents=True)
        (a.out / "reconciliation.json").write_text(doc + "\n")
        (a.out / "checksums.json").write_text(
            json.dumps(
                {"reconciliation.json": sha(a.out / "reconciliation.json")}, indent=2
            )
        )
        print(
            "Recomputed conditional comparisons. Verify the source and assumptions before interpreting."
        )
    except (TypeError, IndexError, KeyError, ValueError, OverflowError, OSError) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
