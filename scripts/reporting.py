"""Local statistical screens. Never infer that an unexplained relationship is misconduct."""

import json
import math
import re
from collections import Counter
from pathlib import Path

import claims
import numpy as np
from reconcile import reporting
from scipy.stats import t as student

# Keep the displayed decimal precision. Limit tokens so malformed, long numbers
# cannot turn into partial matches or excessive exponents.
N = r"(?:\d{1,10}(?:\.\d{1,14})?|\.\d{1,14})(?:[eE][+-]?\d{1,2})?"
END = r"(?![\w%⁻⁺]|\.\d|\s*(?:[×*x]\s*10|[⁻⁺^]|\[sup(?: |\])))"
STAT = re.compile(
    rf"(?<![\w.])(?:(?P<test>t|F|r|χ²?|χ2|chi(?:-square[d]?|2))\s*"
    rf"\(\s*(?P<df1>\d{{1,9}}(?:\.\d{{1,8}})?)(?:\s*[,;]\s*(?:(?P<sample>n\s*=\s*))?"
    rf"(?P<df2>\d{{1,9}}(?:\.\d{{1,8}})?))?\s*\)|(?P<z>z))\s*=\s*(?P<value>[+-]?{N}){END}",
    re.I,
)
PV = re.compile(
    rf"\s*[,;:]\s*(?P<adj>adjusted\s+|corrected\s+)?p(?:[- ]?value)?\s*"
    rf"(?P<op><=|>=|[=<>≤≥])\s*(?P<p>{N}){END}",
    re.I,
)
ETA = re.compile(
    rf"\s*[,;]\s*(?:partial\s+(?:η|eta)(?:\s*[- ]?\s*squared|\s*\^?[²2])|"
    rf"η\s*[_]?[pₚ]\s*\^?[²2]|η\s*\^?[²2]\s*[_]?[pₚ])\s*=\s*({N}){END}",
    re.I,
)
RATIO = re.compile(
    rf"\b(?P<kind>a?OR|a?HR|a?RR|IRR|odds ratio|hazard ratio|risk ratio)"
    rf"\s*(?:=|:|of)?\s*(?P<x>{N})\s*(?:[,;]|\[|\()\s*"
    rf"(?:95\s*%\s*(?:Wald\s+)?(?:CI|confidence interval)\s*[:=,]?\s*)?"
    rf"[\[(]?\s*(?P<lo>{N})\s*(?:to|-|,)\s*(?P<hi>{N}){END}\s*[\])]?",
    re.I,
)
METRIC = re.compile(
    rf"\b(accuracy|ACC|sensitivity|specificity|TPR|TNR|precision|recall|F[- ]?1(?:[- ]?score)?)"
    rf"\s*(?:=|:|of|was|is|were)?\s*({N})(\s*%)?{END}",
    re.I,
)
ADJUST = re.compile(
    r"\b(?:adjusted|corrected|p[ _-]?adj|Bonferroni|Holm|FDR|Tukey|Benjamini|"
    r"permut\w+|bootstrap\w*|Greenhouse|Huynh|Satterthwaite|Welch|one[- ]sample exact|"
    r"exact|Spearman|Kendall|nonparametric|Monte Carlo)\b",
    re.I,
)
CONTEXT = {
    "shared reference": r"\b(?:same|shared|common|reused|identical)\s+(?:loading\s+)?(?:control|reference|baseline|blot|image|panel|sample|trace|calibrator|spectrum|curve|GAPDH|(?:beta|β)[ -]?actin)s?\b",
    "acknowledged reuse": r"\b(?:adapted|reprinted|reproduced|re-?plotted|reused) (?:with permission )?from\b",
    "publication update": r"\b(?:corrigendum|erratum|retraction|expression of concern|author correction|publisher correction)\b",
    "weighted or matched": r"\b(?:weighted|imputed|imputation|propensity[- ]?matched|stratified|paired design|matched pairs|inverse probability weight\w*|multivariable[- ]adjusted)\b",
    "tail specified": r"\b(?:one|two|upper|lower|left|right)[- ](?:sided|tailed)\b",
    "adjustment or alternative test": ADJUST.pattern,
    "simulation or transformation": r"\b(?:simulated|simulation|synthetic|illustrative|normalized|normalised|rescaled|background[- ]subtracted|calibration|unit conversion)\b",
}
GUARDS = {k: re.compile(v, re.I) for k, v in CONTEXT.items()}
# Borrow the MIT-licensed string inventory only. A textual match may be a
# quotation, topic of study, legitimate usage or extract error. Never flag it.
_TERMS = json.loads(
    (Path(__file__).parent / "vendor/pubbug/terms.json").read_text(encoding="utf-8")
)
LANGUAGE = {
    k: re.compile(
        r"\b(?:"
        + "|".join(re.escape(t).replace(r"\ ", r"\s+") for t in terms)
        + r")\b",
        re.I,
    )
    for k, terms in _TERMS.items()
}
DASH = str.maketrans("−–—‐‑", "-----")


def interval(s, divisor=1):
    """Half of one printed unit on both sides. Endpoints included."""
    a, b = claims.bounds(s)
    return float(a / divisor), float(b / divisor)


def disjoint(a, b):
    return any(
        x < y and not math.isclose(x, y, rel_tol=1e-12)
        for x, y in ((a[1], b[0]), (b[1], a[0]))
    )


def vicinity(s, start, end):
    # A nearby cue can withhold a lead. It cannot prove the method was used.
    before = re.split(
        r"(?<=[.!?])\s+(?=[A-Z])|\n\s*\n", s[max(0, start - 185) : start]
    )[-1]
    after = re.split(r"(?<=[.!?])\s+(?=[A-Z])|\n\s*\n", s[end : end + 100])[0]
    return before + s[start:end] + after


def decide(kind, label, condition, computed, reported, *, stop=None, **more):
    state = (
        "unchecked"
        if stop
        else "review"
        if disjoint(computed, reported)
        else "compatible"
    )
    return dict(
        kind=kind,
        label=label,
        condition=condition,
        status=state,
        possible=computed,
        reported=reported,
        reason=stop,
        **more,
    )


def ptest(m, p, near, alpha):
    t = (m["test"] or "z").lower()
    kind = {"r": "pearson", "f": "F", "t": "t", "z": "z"}.get(t, "chi2")
    dfs = [
        v if "." in v else int(v)
        for v in (m["df1"], None if m["sample"] else m["df2"])
        if v
    ]
    op = {"≤": "<=", "≥": ">="}.get(p["op"], p["op"])
    args = dict(test=kind, df=dfs, stat=m["value"], op=op, p=p["p"])
    symbol = {"pearson": "Pearson r", "chi2": "χ²"}.get(kind, kind)
    if dfs:
        symbol += "(" + ", ".join(map(str, dfs)) + ")"
    out = dict(
        kind="P value",
        label=f"Check {symbol} = {m['value']} against P {op} {p['p']}",
        condition="Ordinary unadjusted test, exact df and correct transcription. Verify the direction and any correction in the source.",
        inputs=args,
        status="unchecked",
    )
    fractional = any(isinstance(v, str) for v in dfs)
    welch = fractional and kind in ("t", "F") and re.search(r"\bWelch\b", near, re.I)
    if fractional:
        out["condition"] = (
            "Confirm printed fractional degrees of freedom and the t or F distribution. Ranges allow rounding of both statistic and df."
        )
    guarded = (
        re.sub(r"\b(?:Welch|Satterthwaite)\b", "", near, flags=re.I) if welch else near
    )
    if p["adj"] or ADJUST.search(guarded) or (m["sample"] and kind != "chi2"):
        return dict(out, reason="Adjustment, alternative test or ambiguous df nearby")
    if kind in ("F", "chi2"):
        tails = ["upper"]
    else:
        cues = {
            k
            for k, w in {
                "two": "two",
                "lower": "(?:lower|left)",
                "upper": "(?:upper|right)",
                "one": "one",
            }.items()
            if re.search(rf"\b{w}[- ](?:sided|tailed)\b", near, re.I)
        }
        tails = sorted(cues - {"one"}) or (
            ["upper", "lower"] if "one" in cues else ["two", "upper", "lower"]
        )
        if len(cues) > 1 and "two" in cues:
            tails = ["two", "upper", "lower"]
    cases = [
        dict(args, adjustment="none", tail=tail, ref="conditional") for tail in tails
    ]
    checks = reporting(dict(rows=cases, alpha=alpha))["rows"]
    out["alternatives"] = {
        tail: {k: v for k, v in result.items() if k != "ref"}
        for tail, result in zip(tails, checks, strict=True)
    }
    if any(c["status"] == "unchecked" for c in checks):
        return dict(out, reason="Unsupported or unresolved value or degrees of freedom")
    if all(c["status"] == "mismatch" for c in checks):
        if fractional and not welch:
            return dict(
                out,
                status="context",
                reason="Verify the method and printed fractional df before interpreting.",
            )
        out.update(
            status="review",
            alpha_for_screen=alpha,
            reversal_for_all_tested_tails=all(c["decision_reversal"] for c in checks),
        )
    elif len(tails) > 1 and any(c["status"] == "mismatch" for c in checks):
        out.update(
            status="context",
            reason="At least one tail fits. Verify the prespecified direction.",
        )
    else:
        out["status"] = "compatible"
    return out


def statistics(s):
    for m in STAT.finditer(s):
        p = PV.match(s, m.end())
        end = p.end() if p else m.end()
        eta = ETA.match(s, end) if (m["test"] or "").lower() == "f" else None
        if not p and eta:
            p = PV.match(s, eta.end())
        if p:
            yield m.start(), p.end(), ptest(m, p, vicinity(s, m.start(), p.end()), 0.05)
        if (
            eta
            and m["df2"]
            and not m["sample"]
            and m["df1"].isdigit()
            and m["df2"].isdigit()
        ):
            a, b = int(m["df1"]), int(m["df2"])
            x, y = interval(m["value"])
            if min(a, b) < 1 or float(m["value"]) < 0:
                continue
            possible = [a * z / (a * z + b) for z in (max(0, x), y)]
            near = vicinity(s, m.start(), eta.end())
            blocked = re.search(
                r"generalized|generalised|Greenhouse|Huynh|multivariate|Welch|mixed[- ]effects",
                near,
                re.I,
            )
            yield (
                m.start(),
                eta.end(),
                decide(
                    "partial eta squared",
                    "Check partial η² against F and both degrees of freedom",
                    "Ordinary univariate ANOVA. Partial η² = F × df1 / (F × df1 + df2).",
                    possible,
                    interval(eta[1]),
                    stop="Nonstandard model or df" if blocked else None,
                    df=[a, b],
                    printed_F=m["value"],
                    printed_eta=eta[1],
                ),
            )
    for m in RATIO.finditer(s):
        near = vicinity(s, m.start(), m.end())
        if not re.search(r"\bCI\b|confidence interval", near, re.I):
            continue
        a, b = interval(m["lo"]), interval(m["hi"])
        x = interval(m["x"])
        blocked = None
        if min(a[0], b[0], x[0]) <= 0 or float(m["lo"]) >= float(m["hi"]):
            blocked = "Nonpositive, poorly resolved or unordered limits"
        elif re.search(
            r"profile|bootstrap|percentile|exact|Bayesian|credible", near, re.I
        ):
            blocked = "Alternative interval method"
        elif not re.search(r"\bWald\b", near, re.I):
            blocked = "Confirm log-Wald construction before interpreting"
        poss = [math.sqrt(max(0, u * v)) for u, v in zip(a, b, strict=True)]
        row = decide(
            "ratio interval",
            f"Check the log midpoint of the {m['kind']} interval",
            "Two-sided Wald interval symmetric on the log scale. Estimate = √(lower × upper).",
            poss,
            x,
            stop=blocked,
            limits=[m["lo"], m["hi"]],
        )
        if blocked and blocked.startswith("Confirm") and disjoint(poss, x):
            row.update(status="context")
        yield m.start(), m.end(), row


def classification(s):
    # Split before comparing: never assemble a triplet across sentences or models.
    for block in re.finditer(r"(?:[^.!?\n]|\.(?=\d))+", s):
        part = block[0]
        if len(part) > 650:
            continue
        hits = list(METRIC.finditer(part))
        keys = [("f1" if m[1].lower().startswith("f") else m[1].lower()) for m in hits]
        keys = [
            {"acc": "accuracy", "tpr": "sensitivity", "tnr": "specificity"}.get(k, k)
            for k in keys
        ]
        if "recall" in keys and "sensitivity" not in keys and "accuracy" in keys:
            hits.append(hits[keys.index("recall")])
            keys.append("sensitivity")
        items = dict(zip(keys, hits, strict=True))
        for names in (
            ("accuracy", "sensitivity", "specificity"),
            ("f1", "precision", "recall"),
        ):
            if not all(k in items for k in names):
                continue
            terms = [items[k] for k in names]
            lo = min(m.start() for m in terms)
            hi = max(m.end() for m in terms)
            if hi - lo > 240:
                continue
            start, end = block.start() + lo, block.start() + hi
            blocked = None
            if any(keys.count(k) != 1 for k in names) or re.search(
                r"\b(?:versus|vs|macro|micro|weighted|folds?|fold|averaged|validation set|training set|multiclass|multi-class|cross-validation|bootstrap|different|respectively)\b",
                part,
                re.I,
            ):
                blocked = "Verify a single population, class, weighting and denominator"
            if any(float(m[2]) > 1 and not m[3] or float(m[2]) > 100 for m in terms):
                blocked = "Unclear metric units or range. Use fractions or explicit percentages"
            ranges = [interval(m[2], 100 if m[3] else 1) for m in terms]
            v, u, w = [(max(0, a), min(1, b)) for a, b in ranges]
            if names[0] == "accuracy":
                possible = [min(u[0], w[0]), max(u[1], w[1])]
                label = "Check accuracy against sensitivity and specificity"
                condition = "Binary accuracy is a prevalence-weighted mean for one confusion matrix."
            else:

                def harmonic(a, b):
                    return 2 * a * b / (a + b) if a + b else 0.0

                # Only use the upper bound without explicit single-matrix wording.
                lower = (
                    harmonic(u[0], w[0])
                    if re.search(
                        r"\b(?:single|same|one) (?:binary )?confusion matrix",
                        part,
                        re.I,
                    )
                    else 0.0
                )
                possible = [lower, harmonic(u[1], w[1])]
                label = "Check F1 against precision and recall"
                condition = "Positive-class F1 is the harmonic mean on a single confusion matrix. Verify identical weights and averaging."
            yield (
                start,
                end,
                decide(
                    names[0],
                    label,
                    condition,
                    possible,
                    v,
                    stop=blocked,
                    inputs={
                        k: m[2] + ("%" if m[3] else "")
                        for k, m in zip(names, terms, strict=True)
                    },
                ),
            )


MEAN = re.compile(r"\b(?:M|mean)\s*=\s*([+-]?\d{1,8}\.\d{1,8})" + END, re.I)
COUNT = re.compile(r"\bn\s*=\s*(\d{1,6})\b", re.I)


def granularity(s):
    for m in MEAN.finditer(s):
        near = vicinity(s, m.start(), m.end())
        counts = COUNT.findall(near)
        if len(counts) != 1 or not 2 <= int(counts[0]) <= 100000:
            continue
        ok, limits = claims.check(
            dict(test="integer_mean", source="excerpt", parameter=counts[0], value=m[1])
        )
        status = "compatible" if ok else "review"
        if re.search(
            r"weighted|adjusted|imput|model|least[- ]squares|composite|multiple items|continuous|geometric",
            near,
            re.I,
        ):
            status = "unchecked"
        elif not ok and not re.search(
            r"\binteger|single[- ]item|\bcount data\b|whole[- ]number", near, re.I
        ):
            status = "context"
        yield (
            m.start(),
            m.end(),
            dict(
                kind="integer mean",
                label="Check whether any integer total produces this mean",
                condition="One unweighted integer per unit, no imputation or averaging across items.",
                n=int(counts[0]),
                mean=m[1],
                status=status,
                **limits,
            ),
        )


PERSON = r"(?:patients?|participants?|subjects?|children|men|women|adults?|respondents?|individuals?|people|cases|controls|volunteers|enrollees?|students?|samples?|observations?|specimens?|records?|trials?)"
FRACTION = re.compile(
    r"(?<![\w.,/\-])(\d{1,8})\s*(?:/|out of|of)\s*(\d{1,8})(?:\s+(?:eligible\s+|enrolled\s+)?"
    + PERSON
    + r")?\s*\(\s*(\d{1,3}(?:\.\d{1,8})?)\s*%\s*\)",
    re.I,
)
PRODUCT = re.compile(rf"(?<![\d.,\w\-])({N})\s*[×*]\s*({N})\s*=\s*({N}){END}")
WEIGHT = re.compile(
    r"\b(?:weighted|adjusted|imputed|approximately|nearly|pooled|meta-analysis|propensity|survey[- ]weighted|Kaplan|cumulative incidence|extrapolated|risk|survival|change|relative|dropout|planned|power|assumed|sample size)\b",
    re.I,
)


PCT = r"(\d{1,3}(?:\.\d{1,8})?)\s*%"
SIZE = r"([1-9]\d{0,6}|[1-9]\d{0,2}(?:,\d{3}){1,2})"
PEOPLE = rf"{SIZE}\s+(?:(?:enrolled|eligible|randomized|randomised|treated|surveyed)\s+)?{PERSON}\b"
DIRECT = re.compile(rf"(?<![\d.,\-]){PCT}\s+of\s+(?:the\s+)?{PEOPLE}", re.I)
INVERSE = re.compile(
    rf"\b(?:of|among)\s+(?:(?:the|all)\s+)?{PEOPLE}\s*,?\s*{PCT}(?!\s*(?:of\b|CI\b|confidence|power))",
    re.I,
)
GROUP = r"([A-Z][A-Z0-9-]{1,15}|[Gg]roup [A-Z1-9]|[Aa]rm [A-Z1-9])"
LABEL_N = re.compile(rf"\b{GROUP}\s*\([nN]\s*=\s*{SIZE}\)")
LABEL_COUNT = re.compile(rf"\b{SIZE}\s*\(\d{{1,3}}(?:\.\d+)?%\)\s*{GROUP}\b")
LABEL_PCT = re.compile(rf"\b{GROUP}\s*:\s*{PCT}")
PCT_GROUP = re.compile(rf"(?<![\d.,\-]){PCT}\s+in\s+{GROUP}\b")
VERSUS = re.compile(
    rf"\b{GROUP}\s+(?:vs\.?|versus)\s+{GROUP}\s*\({PCT}\s+(?:vs\.?|versus)\s+{PCT}\)"
)


def count_interval(pct, n):
    # Exact integer inequalities for ordinary rounding (inclusive ties) and
    # truncation (exclusive next decimal). Do not assume a respondent count.
    step = 10 ** len(pct.partition(".")[2])
    units = int(pct.replace(".", ""))
    low = max(0, ((2 * units - 1) * n + 200 * step - 1) // (200 * step))
    high = min(n, ((units + 1) * n - 1) // (100 * step))
    return low, high


def percentage(pct, n, context, group=None):
    low, high = count_interval(pct, n)
    status = "compatible" if low <= high else "review"
    reason = None
    if WEIGHT.search(context) or re.search(
        r"\b(?:reduction|increase|decrease|extrapolated|almost|roughly|sensitivity|specificity|95%\s+confidence)\b|(?:[<>~≈≤≥])\s*"
        + re.escape(pct)
        + r"\s*%",
        context,
        re.I,
    ):
        status = "unchecked"
        reason = "Potential weighting, interval, approximation or derived quantity"
    elif group and status == "review":
        if n > 5000:
            status = "unchecked"
            reason = "Inferred denominator above 5,000"
        else:
            for smaller in range(n - 1, 0, -1):
                a, b = count_interval(pct, smaller)
                if a <= b:
                    status = "context"
                    reason = f"A smaller valid denominator exists, for example {a}/{smaller}."
                    break
    return dict(
        kind="percentage granularity",
        label="Check whether a whole count can yield the displayed percentage",
        condition="Nearest rounding or truncation. Check the unweighted population and exclusions. Named groups also test smaller denominators.",
        denominator=n,
        percent=pct,
        group=group,
        min_total=low,
        max_total=high,
        status=status,
        reason=reason,
    )


def proportions(s):
    if "%" not in s:
        return
    occupied = set()
    for pat, reverse in ((DIRECT, False), (INVERSE, True)):
        for m in pat.finditer(s):
            size, pct = m.groups() if reverse else m.groups()[::-1]
            n = int(size.replace(",", ""))
            if n < 2:
                continue
            occupied.add(m.start(2 if reverse else 1))
            yield m.start(), m.end(), percentage(pct, n, vicinity(s, *m.span()))
    groups = {}
    for pattern, inverse in ((LABEL_N, False), (LABEL_COUNT, True)):
        for m in pattern.finditer(s):
            label, size = m.groups()[::-1] if inverse else m.groups()
            if label in (
                "OR",
                "CI",
                "HR",
                "SD",
                "SE",
                "RCT",
                "RR",
                "IQR",
                "FDR",
                "BMI",
            ):
                continue
            groups.setdefault(label, []).append((int(size.replace(",", "")), m[0]))
    for pattern, names in (
        (LABEL_PCT, [(1, 2)]),
        (PCT_GROUP, [(2, 1)]),
        (VERSUS, [(1, 3), (2, 4)]),
    ):
        for m in pattern.finditer(s):
            for a, b in names:
                label, pct = m[a], m[b]
                if len(groups.get(label, [])) != 1 or m.start(b) in occupied:
                    continue
                n, source = groups[label][0]
                if n < 2:
                    continue
                yield (
                    m.start(),
                    m.end(),
                    dict(
                        percentage(pct, n, vicinity(s, *m.span()), label),
                        denominator_source=source,
                    ),
                )


def arithmetic(s):
    for m in FRACTION.finditer(s):
        a, n = int(m[1]), int(m[2])
        if not n:
            continue
        x = 100 * a / n
        lower, upper = count_interval(m[3], n)
        row = decide(
            "count percentage",
            "Check the stated percentage against the printed counts",
            "One unweighted proportion. Accept either nearest rounding or truncation of the percentage.",
            [x, x],
            interval(m[3]),
            stop="Weighted, derived or approximate percentage"
            if WEIGHT.search(vicinity(s, *m.span()))
            else None,
            numerator=a,
            denominator=n,
            counts_with_truncation=[lower, upper],
        )
        if lower <= a <= upper and row["status"] == "review":
            row.update(
                status="context",
                reason="Consistent with truncation. Check the display convention.",
            )
        yield m.start(), m.end(), row
    yield from proportions(s)
    for m in PRODUCT.finditer(s):
        a, b, c = m.groups()

        def bounds(v):
            return interval(v) if "." in v or "e" in v.lower() else [float(v)] * 2

        u, v = bounds(a), bounds(b)
        product = [x * y for x in u for y in v]
        yield (
            m.start(),
            m.end(),
            decide(
                "multiplication",
                "Check the printed product",
                "Literal arithmetic with exact integer factors and consistent units. Exclude truncated exponents.",
                [min(product), max(product)],
                bounds(c),
            ),
        )


ARMS = re.compile(
    r"\b(group\s*[12AB]|arm\s*[12AB]|intervention|treatment|control|placebo)\s*[\[(]?\s*n\s*=\s*(\d{1,6})\b",
    re.I,
)
PAIR = re.compile(
    rf"(?<![.\d])([+-]?{N})\s*(?:±|\+/-)\s*({N})\s*(?:vs\.?|versus|\||;|\t| {{2,}})\s*([+-]?{N})\s*(?:±|\+/-)\s*({N}){END}",
    re.I,
)
BASE = re.compile(
    r"\bbaseline (?:characteristics|data|variables|demographics|table|measurements)|\btable\s*1\b",
    re.I,
)


def baseline(s):
    """Descriptive two-arm screen. Baseline variables can be dependent."""
    anchors = list(BASE.finditer(s))
    for index, m in enumerate(anchors):
        end = min(
            m.start() + 4800,
            anchors[index + 1].start() if index + 1 < len(anchors) else len(s),
        )
        section = s[m.start() : end]
        sep = re.search(
            r"\b(?:Table\s*[2-9]\d*|post[- ]treatment|follow[- ]?up|treatment outcomes|primary outcome)\b",
            section,
            re.I,
        )
        if sep:
            section = section[: sep.start()]
        arms = ARMS.findall(section[:600])
        pairs = list(PAIR.finditer(section))
        if len(pairs) < 2:
            continue
        reason = None
        if (
            len(arms) != 2
            or arms[0][0].lower() == arms[1][0].lower()
            or min(int(v) for k, v in arms) < 15
            or len(ARMS.findall(section)) != 2
        ):
            reason = "Need exactly two distinct arms with fixed n ≥ 15 each"
        elif not re.search(r"\brandomi[sz](?:ed|ation)\b|\bRCT\b", section, re.I):
            reason = "Simple random allocation not documented locally"
        elif not re.search(r"\bSDs?\b|\bstandard deviations?\b", section, re.I):
            reason = "Confirm SD rather than SEM, IQR or CI"
        elif re.search(
            r"\b(?:non[- ]?randomi[sz]ed|observational|stratif\w*|matched|cluster\w*|minimi[sz]\w*|paired|SEM|SE|IQR|median|missing|imputed|weighted|block\w*|crossover|standard error)\b",
            section,
            re.I,
        ):
            reason = "Design, missingness or dispersion requires manual review"
        elif len(pairs) < 6:
            reason = "Fewer than six continuous baseline pairs"
        out = dict(
            kind="baseline",
            label="Review the distribution of baseline differences",
            condition="Independent arms, simple randomization, fixed sample sizes and means ± SD. Variables may correlate. No combined significance test.",
            arms=arms,
            n_pairs=len(pairs),
            status="unchecked",
            reason=reason,
        )
        if not reason:
            n1, n2 = (int(v) for k, v in arms)
            rows = []
            for pair in pairs:
                u, a, v, b = map(float, pair.groups())
                s1, s2 = a * a / n1, b * b / n2
                if min(a, b) <= 0 or min(s1, s2) < 1e-70 or max(s1, s2) > 1e70:
                    out["reason"] = "Dispersion outside supported range"
                    break
                df = (s1 + s2) ** 2 / (s1 * s1 / (n1 - 1) + s2 * s2 / (n2 - 1))
                z = abs(u - v) / math.sqrt(s1 + s2)
                # Account for uncertainty in rounded means and SDs. Use a
                # conservative range of Welch df for all positive variances.
                ul, uh = interval(pair[1])
                vl, vh = interval(pair[3])
                al, ah = interval(pair[2])
                bl, bh = interval(pair[4])
                zlo = max(0, ul - vh, vl - uh) / math.hypot(
                    ah / math.sqrt(n1), bh / math.sqrt(n2)
                )
                divisor = math.hypot(
                    max(0, al) / math.sqrt(n1), max(0, bl) / math.sqrt(n2)
                )
                zhi = max(abs(uh - vl), abs(vh - ul)) / divisor if divisor else math.inf
                rows.append(
                    dict(
                        excerpt=pair[0],
                        start=m.start() + pair.start(),
                        df=df,
                        p=float(2 * student.sf(z, df)),
                        p_low=float(2 * student.sf(zhi, n1 + n2 - 2)),
                        p_high=float(2 * student.sf(zlo, min(n1, n2) - 1)),
                    )
                )
            if len(rows) == len(pairs):
                avg, low, high = [
                    float(np.mean([r[k] for r in rows]))
                    for k in ("p", "p_low", "p_high")
                ]
                out.update(
                    pairs=rows, mean_p=avg, mean_range=[low, high], status="descriptive"
                )
                if low > 0.78 or high < 0.22:
                    out.update(
                        status="review",
                        label="Check consistently "
                        + ("small" if low > 0.78 else "large")
                        + " baseline differences",
                    )
        yield m.start(), m.start() + pairs[-1].end(), out


def jats_text(node):
    """Preserve explicit chi-square and eta-square symbols, never merge footnote digits."""
    parts = []

    def walk(el):
        if el.text:
            parts.append(el.text)
        for child in el:
            if (
                child.tag == "sup"
                and "".join(child.itertext()).strip() == "2"
                and parts
                and re.search(r"(?:χ|ηp?)$", parts[-1])
            ):
                parts.append("²")
            elif (
                child.tag == "sub"
                and "".join(child.itertext()).strip() == "p"
                and parts
                and parts[-1].endswith("η")
            ):
                parts.append("p")
            elif child.tag in (
                "sup",
                "sub",
                "xref",
                "inline-formula",
                "disp-formula",
                "math",
                "inline-graphic",
                "graphic",
                "alternatives",
            ):
                parts.append(" [" + child.tag + "] ")
            else:
                if child.tag in ("p", "break", "list", "list-item"):
                    parts.append("\n")
                walk(child)
            if child.tail:
                parts.append(child.tail)

    walk(node)
    return "".join(parts)


def observations(text):
    """Return offsets into the extracted text, never PDF coordinates."""
    s = text.translate(DASH).replace("\u00a0", " ")
    for test in (statistics, classification, granularity, arithmetic, baseline):
        for start, end, row in test(s):
            yield dict(
                row,
                start=start,
                end=end,
                excerpt=text[start : min(end, start + 330)],
                context=vicinity(text, start, min(end, start + 330))[:510],
            )


class TextScreen:
    def __init__(self, a):
        self.a = a
        self.records = []
        self.context = []
        self.language = []
        self.counts = Counter()
        self.budget = 2_000_000
        self.limit = False

    def section(self, source, locator, text, table_evidence=None):
        if self.limit or not text.strip():
            return
        if len(text) > self.budget:
            self.a.skip(
                "statistical text",
                source,
                "Two million character limit. Only prefix checked.",
            )
            text = text[: self.budget]
            self.limit = True
        self.budget -= len(text)
        self.counts["characters"] += len(text)
        self.counts["sections"] += 1
        meta = self.a.meta[source]
        meta["screened_characters"] = meta.get("screened_characters", 0) + len(text)
        for kind, rule in GUARDS.items():
            if len(self.context) >= 250:
                self.counts["context_limit"] = 1
                break
            m = rule.search(text)
            if m:
                self.context.append(
                    dict(
                        kind=kind,
                        source=source,
                        location=locator,
                        start=m.start(),
                        excerpt=text[max(0, m.start() - 64) : m.end() + 80],
                    )
                )
        for kind, rule in LANGUAGE.items():
            for m in rule.finditer(text):
                if len(self.language) >= 100:
                    self.counts["language_limit"] = 1
                    break
                self.language.append(
                    dict(
                        kind=kind,
                        source=source,
                        location=locator,
                        start=m.start(),
                        term=m[0],
                        excerpt=text[max(0, m.start() - 64) : m.end() + 80],
                    )
                )
        for row in observations(text):
            if len(self.records) >= 2000:
                self.a.skip(
                    "statistical text",
                    source,
                    "2,000 record limit reached. Remaining material not screened.",
                )
                self.limit = True
                return
            offset = row["start"]
            loc = f"{locator} · line {text.count(chr(10), 0, offset) + 1}, character {offset + 1}"
            self.counts[row["status"]] += 1
            entry = dict(row, source=source, location=loc)
            if table_evidence:
                entry["table"] = table_evidence
            self.records.append(entry)

    def worksheet(self, source, sheet):
        """Screen a visible, literal table using saved cells. Never recalculate."""
        from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

        label = source + "::" + sheet.title
        visible, hidden_r, hidden_c = self.a.formulas.visibility.get(
            label, (False, set(), set())
        )
        if not visible or self.limit:
            return

        def printed(cell):
            raw = cell.value
            if raw is None or isinstance(raw, bool):
                return ""
            if isinstance(raw, str):
                return raw
            if not isinstance(raw, (int, float)) or not math.isfinite(raw):
                return ""
            fmt = cell.number_format or "General"
            if fmt.casefold() == "general":
                return str(raw)
            if re.fullmatch(r"0(?:\.0{1,14})?", fmt):
                precision = len(fmt.partition(".")[-1])
                try:
                    return str(
                        Decimal(str(raw)).quantize(
                            Decimal(1).scaleb(-precision), rounding=ROUND_HALF_UP
                        )
                    )
                except InvalidOperation:
                    return ""
            return ""

        def rows():
            used = 0
            for i, row in enumerate(sheet.iter_rows(), 1):
                if len(row) > 512:
                    # A wide data matrix is outside the scope of this screen.
                    self.counts["wide_excel_skipped"] += 1
                    return
                used += max(len(row), 1)
                if used > 500000:
                    self.a.skip(
                        "statistical table", label, "Only first 500,000 cells examined"
                    )
                    return
                if i in hidden_r:
                    yield [""] * len(row)
                    continue
                yield [
                    printed(c) if j not in hidden_c else ""
                    for j, c in enumerate(row, 1)
                ]

        self.grid(source, sheet.title, rows(), excel=True)

    def grid(self, source, label, rows, *, excel=False):
        """Recognize a single, literal header. Never join data across rows."""
        headers = None
        preamble = []
        for index, row in enumerate(rows, 1):
            if self.limit:
                return
            if len(row) > 512:
                self.a.skip(
                    "statistical table", source + " " + label, "Over 512 columns"
                )
                return
            if headers is None:
                if index > 8:
                    return
                preamble.extend(x[:200] for x in row if ADJUST.search(x))
                keys = [re.sub(r"[\s_\-]+", "", x.strip().casefold()) for x in row]
                tests = [
                    v
                    for v in keys
                    if v
                    in (
                        "t",
                        "z",
                        "f",
                        "r",
                        "χ²",
                        "χ2",
                        "chi2",
                        "tscore",
                        "tstatistic",
                        "fstatistic",
                        "pearsonr",
                        "zscore",
                    )
                ]
                pn = [
                    v
                    for v in keys
                    if v
                    in (
                        "p",
                        "pvalue",
                        "ptwosided",
                        "p(twosided)",
                        "twosidedp",
                        "pvalue(twosided)",
                        "twosidedpvalue",
                        "ptwotailed",
                        "p(twotailed)",
                        "twotailedp",
                        "pvalue(twotailed)",
                        "twotailedpvalue",
                    )
                ]
                if len(tests) != 1 or len(pn) != 1:
                    continue
                if any(keys.count(k) > 1 for k in ("df", "df1", "df2")):
                    continue
                headers = row
                self.counts["structured_tables"] += 1
                pkey, test = pn[0], tests[0]
                continue
            if not any(x.strip() for x in row):
                continue
            if len(row) != len(headers):
                self.counts["ragged_rows"] += 1
                continue
            data = dict(zip(keys, row, strict=True))
            name = {
                "tscore": "t",
                "tstatistic": "t",
                "fstatistic": "F",
                "pearsonr": "r",
                "zscore": "z",
            }.get(test, test)
            if name.lower() == "f":
                ids = ["df1", "df2"]
            elif name == "z":
                ids = []
            else:
                ids = ["df"]
            if not all(
                re.fullmatch(r"\d{1,9}(?:\.\d{1,8})?", data.get(k, "").strip())
                for k in ids
            ):
                self.counts["missing_table_df"] += 1
                continue
            pv = data[pkey].strip()
            value = data[test].strip().translate(DASH)
            if not re.fullmatch(rf"(?:<=|>=|[=<>≤≥])?\s*{N}", pv) or not re.fullmatch(
                rf"[+-]?{N}", value
            ):
                self.counts["unparsed_table_rows"] += 1
                continue
            df = "(" + ",".join(data[k].strip() for k in ids) + ")" if ids else ""
            tail = "Two-sided " if "twosided" in pkey or "twotailed" in pkey else ""
            if pv[0] not in "=<>≤≥":
                pv = "= " + pv
            statement = f"{tail}{name}{df} = {value}, P {pv}"
            selected = [test, *ids, pkey]
            if (
                len([k for k in keys if k in ("ηp²", "partialη²", "partialetasquared")])
                == 1
            ):
                eta = next(
                    k for k in keys if k in ("ηp²", "partialη²", "partialetasquared")
                )
                if re.fullmatch(N, data[eta].strip()):
                    statement += ", partial η² = " + data[eta].strip()
                    selected.append(eta)
            context = [*preamble, *(v[:200] for v in row if ADJUST.search(v))]
            if context:
                statement = "Adjusted or alternative method, " + statement
            note = "Reconstructed from printed cells. Check group, df, footnotes and original order."
            if excel:
                note = "Saved Excel values with General or simple fixed decimal formats. Check display precision, stored formula caches and footnotes."
            self.section(
                source,
                f"{label} row {index} · reconstructed",
                statement,
                dict(
                    columns={
                        k: dict(
                            column=keys.index(k) + 1,
                            header=headers[keys.index(k)],
                            value=data[k],
                        )
                        for k in selected
                    },
                    adjustment_cues=context[:4],
                    note=note,
                ),
            )

    def jats_tables(self, p):
        import jats

        doc = jats.read(p, None)
        source = str(p)
        for reason in doc["gaps"]:
            self.a.skip("JATS tables", source, reason)
        index = []
        for t in doc["tables"]:
            if "sheet" not in t:
                continue
            label = t["sheet"]
            grid = [[""] * t["columns"] for _ in range(t["rows"])]
            from openpyxl.utils import coordinate_to_tuple

            for cell in t["cells"]:
                r, c = coordinate_to_tuple(cell["cell"])
                grid[r - 1][c - 1] = str(cell["value"])
            index.append(
                dict(
                    sheet=label,
                    order=t["order"],
                    label=t.get("label"),
                    id=t.get("id"),
                    rows=t["rows"],
                    columns=t["columns"],
                )
            )
            self.grid(source, label, grid)
            self.a.attempt(
                "JATS numeric series",
                source + "::" + label,
                lambda label=label, grid=grid: self.a.fp.table(
                    source + "::" + label, grid
                ),
            )
        self.a.meta[source]["article_ids"] = doc["ids"]
        self.a.meta[source]["article_tables"] = index

    @staticmethod
    def docx_text(para):
        # Omit directly hidden runs. Keep a marker between visible tokens so
        # omission cannot join two digits or alter a comparison sign.
        parts = []
        for run in para.runs:
            if run.font.hidden:
                parts.append(" [hidden] ")
            elif run.font.superscript:
                parts.append(
                    "²"
                    if run.text == "2"
                    and parts
                    and parts[-1].endswith(("χ", "η", "ηp"))
                    else " [sup] "
                )
            elif run.font.subscript:
                parts.append(
                    "p"
                    if run.text == "p" and parts and parts[-1].endswith("η")
                    else " [sub] "
                )
            else:
                parts.append(run.text)
        return "".join(parts)

    def document(self, p):
        name = str(p)
        ext = p.suffix.lower()
        if ext in (".txt", ".md", ".tex"):
            with p.open(encoding="utf-8-sig") as f:
                self.section(name, "text", f.read(self.budget + 1))
        elif ext == ".docx":
            from docx import Document

            doc = Document(p)
            for i, para in enumerate(doc.paragraphs, 1):
                self.section(name, f"paragraph {i}", self.docx_text(para))
                if self.limit:
                    break
            for i, table in enumerate(doc.tables, 1):
                if self.limit:
                    break
                grid = [
                    [
                        "\n".join(self.docx_text(p) for p in c.paragraphs)
                        for c in r.cells
                    ]
                    for r in table.rows
                ]
                self.section(
                    name, f"table {i}", "\n".join("\t".join(row) for row in grid)
                )
                self.grid(name, f"table {i}", grid)
        elif ext in (".xml", ".nxml"):
            from defusedxml import ElementTree as ET

            if p.stat().st_size > 20_000_000:
                raise ValueError("20 MB article XML limit")
            root = ET.parse(p).getroot()
            for node in root.iter():
                node.tag = node.tag.split("}")[-1]
            if root.tag != "article":
                raise ValueError("Only single JATS articles supported")
            self.a.attempt("JATS table intake", name, lambda: self.jats_tables(p))
            abstracts = list(root.findall("./front/article-meta/abstract"))
            for part, parent in enumerate(abstracts + list(root.findall("body")), 1):
                heading = f"abstract {part}" if parent.tag == "abstract" else "body"
                cells = {id(p) for t in parent.iter("table") for p in t.iter("p")}
                for j, para in enumerate(parent.iter("p"), 1):
                    if id(para) in cells:
                        continue
                    self.section(name, f"{heading} paragraph {j}", jats_text(para))
                    if self.limit:
                        break
                for j, table in enumerate(parent.iter("table"), 1):
                    if self.limit:
                        break
                    self.section(
                        name,
                        f"{heading} table {j}",
                        "\n".join(
                            "\t".join(jats_text(c) for c in r if c.tag in ("th", "td"))
                            for r in table.iter("tr")
                        ),
                    )

    def pdf(self, page, name, number):
        tp = page.get_textpage()
        try:
            data = tp.get_text_bounded()
            if not data.strip():
                self.a.skip(
                    "statistical text",
                    name + f" page {number}",
                    "No extractable text. Read the page image manually.",
                )
            self.section(name, f"page {number}", data)
        finally:
            tp.close()

    def finish(self):
        # Group identical statements within a document for navigation only.
        # Separate records retain context and position, including repetitions.
        groups = {}
        for row in self.records:
            if row["status"] != "review":
                continue
            key = (
                row["source"],
                row["kind"],
                " ".join(row["excerpt"].split()),
                row["location"] if row.get("table") else None,
                str(row.get("alternatives")),
                row.get("n"),
                str(row.get("mean_range")),
                row.get("group"),
                row.get("denominator"),
            )
            groups.setdefault(key, []).append(row)
        for items in groups.values():
            row = items[0]
            locations = [r["source"] + " · " + r["location"] for r in items]
            self.a.hit(
                "reporting / " + row["kind"],
                locations,
                dict(row, occurrences=len(items), review_only=True),
            )
            for item in items:
                item["signal"] = self.a.hits[-1]["id"]
        self.a.cover["reporting"] = dict(
            self.counts,
            groups=len(groups),
            context_cues=len(self.context),
            language_cues=len(self.language),
            scope="Conditional arithmetic only. Review the original layout and methods. Text extraction is incomplete.",
        )
        return dict(records=self.records, context=self.context, language=self.language)
