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
        require(kind in ("followup", "rates"), "Select rates or followup")
        result = (riskcheck if kind == "followup" else ratecheck)(plan)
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
            "Recomputed conditional comparisons. Verify the source, visit timing and group assignments before interpreting."
        )
    except (TypeError, IndexError, KeyError, ValueError, OverflowError, OSError) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
