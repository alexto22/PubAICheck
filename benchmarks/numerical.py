"""Cross-check the local statistical screens against independent, synthetic calculations in base R."""

import csv
import io
import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from reconcile import reporting
from reporting import count_interval, observations

# R uses Student's t for Pearson r. Python uses the beta CDF.
R_CODE = r"""
options(digits=17)
d <- read.csv(file("stdin"),stringsAsFactors=FALSE)
p <- function(q,k,df,a,b){
 if (k=="F") return(pf(q,df,a,lower.tail=FALSE))
 if (k=="chi2") return(pchisq(q,df,lower.tail=FALSE))
 if (k=="pearson") q <- q * sqrt(df/(1-q^2))
 x <- if(b=="two") abs(q) else if(b=="lower") -q else q
 u <- if(k=="z") pnorm(x,lower.tail=FALSE) else pt(x,df,lower.tail=FALSE)
 if (b=="two") 2*u else u
}
for(i in 1:nrow(d)){
 r <- d[i,]
 v <- r$value
 points <- c(v, v-.00005, v+.00005)
 vals <- vapply(points,p,numeric(1),k=r$kind,df=r$df,a=r$df2,b=r$tail)
 cat(sprintf("%.17g,%.17g,%.17g\n", vals[1], min(vals),max(vals)))
}
"""


def check_stats():
    rng = random.Random(101701)
    request = io.StringIO()
    writer = csv.writer(request, lineterminator="\n")
    writer.writerow(["kind", "df", "df2", "tail", "value"])
    specs = []
    for k, lo, hi in [
        ("t", -4, 4),
        ("z", -5, 5),
        ("F", 0.2, 9),
        ("chi2", 0.3, 28),
        ("pearson", -0.82, 0.82),
    ]:
        tails = ["upper"] if k in ("F", "chi2") else ["upper", "lower", "two"]
        for tail in tails:
            for _ in range(60):
                d = rng.randrange(3, 50)
                d2 = rng.randrange(5, 200)
                df = [d, d2] if k == "F" else [] if k == "z" else [d]
                value = f"{rng.uniform(lo, hi):.4f}"
                writer.writerow([k, d, d2, tail, value])
                specs.append(
                    dict(
                        ref=str(len(specs)),
                        test=k,
                        stat=value,
                        df=df,
                        tail=tail,
                        adjustment="none",
                        op="=",
                    )
                )
    raw = subprocess.run(
        ["Rscript", "--vanilla", "-e", R_CODE],
        input=request.getvalue(),
        text=True,
        capture_output=True,
        check=True,
    )
    expected = [list(map(float, row)) for row in csv.reader(io.StringIO(raw.stdout))]
    assert len(expected) == len(specs)
    rows = [dict(r, p=f"{v[0]:.9e}") for r, v in zip(specs, expected, strict=True)]
    good = reporting(dict(rows=rows, alpha=0.05))
    largest = 0.0
    for row, ref, values in zip(rows, good["rows"], expected, strict=True):
        assert ref["status"] == "compatible", (row, ref, values)
        for u, v in zip(
            [ref["p_at_printed_stat"], *ref["possible_p"]], values, strict=True
        ):
            error = abs(u - v)
            largest = max(largest, error)
            assert error <= 1e-13 + 1e-10 * abs(v), (u, v, row)
        k = {"chi2": "χ²", "pearson": "r"}.get(row["test"], row["test"])
        df = "(" + ",".join(map(str, row["df"])) + ")" if row["df"] else ""
        tail = row["tail"] + "-tailed " if k not in ("χ²", "F") else ""
        sentence = f"{tail}{k}{df} = {row['stat']}, P = "
        matched = list(observations(sentence + row["p"]))
        assert len(matched) == 1 and matched[0]["status"] == "compatible", (
            row,
            matched,
        )
        wrong = "0.925" if values[0] < 0.5 else "0.075"
        flagged = list(observations(sentence + wrong))
        assert len(flagged) == 1 and flagged[0]["status"] == "review", (row, flagged)
    return dict(
        pairs=len(rows),
        bounds_compared=len(rows) * 3,
        max_absolute_error=largest,
        scipy=good["scipy"],
        r=subprocess.check_output(
            ["Rscript", "--vanilla", "-e", "cat(R.version.string)"], text=True
        ),
    )


def check_rounded_df():
    # Vary both df and the statistic inside the intervals represented by the
    # printed digits. Check containment in a bound, not pointwise equality.
    rng = random.Random(2407)
    f = io.StringIO()
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["kind", "df", "df2", "tail", "value"])
    plans = []
    for kind, tail in (("F", "upper"), ("t", "upper"), ("t", "two"), ("t", "lower")):
        for _ in range(60):
            d, second = (f"{rng.uniform(1.2, 45):.2f}" for _ in range(2))
            x = f"{rng.uniform(0.05 if kind == 'F' else -4, 4):.4f}"
            plans.append(
                dict(
                    test=kind,
                    df=[d, second] if kind == "F" else [d],
                    stat=x,
                    ref=str(len(plans)),
                    adjustment="none",
                    tail=tail,
                    op="=",
                    p=".990",
                )
            )
            for i in (-1, 0, 1):
                for j in (-1, 0, 1):
                    writer.writerow(
                        [kind, float(d) + i * 0.005, float(second) + j * 0.005, tail, x]
                    )
    calc = reporting(dict(rows=plans, alpha=0.05))["rows"]
    data = subprocess.run(
        ["Rscript", "--vanilla", "-e", R_CODE],
        input=f.getvalue(),
        capture_output=True,
        text=True,
        check=True,
    )
    tested = 0
    for index, values in enumerate(csv.reader(io.StringIO(data.stdout))):
        a, b = calc[index // 9]["possible_p"]
        for value in map(float, values):
            assert a - 1e-13 <= value <= b + 1e-13, (index, values, calc[index // 9])
            tested += 1
    assert tested == len(calc) * 27
    return dict(statements=len(calc), values_in_bounds=tested)


def check_counts():
    checked = 0
    for n in range(2, 101):
        for k in range(n + 1):
            for places in (0, 1, 2, 3):
                scale = 10**places
                # Exhaust all k/n, use integer arithmetic for round-half-up and truncation.
                q, rest = divmod(k * 100 * scale, n)
                for v in (q, q + (2 * rest >= n)):
                    printed = (
                        str(v) if not places else f"{v // scale}.{v % scale:0{places}}"
                    )
                    lo, hi = count_interval(printed, n)
                    assert lo <= k <= hi, (printed, n, k, lo, hi)
                    checked += 1
    return checked


if __name__ == "__main__":
    print(
        json.dumps(
            dict(
                rounded_and_truncated_counts=check_counts(),
                test_statistics=check_stats(),
                rounded_df=check_rounded_df(),
            ),
            indent=2,
        )
    )
