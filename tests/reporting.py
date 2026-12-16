"""Synthetic detector-level positives and counterexamples, plus a CLI replay."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from reporting import observations


def arm_table(mode):
    header = "Baseline characteristics. Randomized trial. Mean ± SD. Control n=51, Treatment n=54\n"
    if mode == "matched":
        header = header.replace("Randomized", "Propensity-matched")
    if mode == "sem":
        header = header.replace("SD", "SEM")
    if mode == "stratified":
        header = header.replace("Randomized", "Stratified randomized")
    if mode == "observational":
        header = header.replace("Randomized", "Observational")
    if mode == "third":
        header += " Group B n=42\n"
    diff = {"small": 0.01, "large": 28.0, "ordinary": 1.4}.get(mode, 0.01)
    rows = [
        f"Trait {i}   {30 + i:.2f} ± 10.21 vs {30 + i + diff:.2f} ± 10.11"
        for i in range(9)
    ]
    if mode == "few":
        rows = rows[:5]
    if mode == "rounded":
        rows = [f"Trait {i}   {30 + i} ± 1 vs {30 + i} ± 1" for i in range(9)]
    return header + "\n".join(rows)


# The target is an arithmetic or pattern lead under the specified conditions.
# A review lead is never a ground-truth misconduct claim.
CASES = [
    ("t", "P value", True, "Two-sided t(10) = 2.10, p < 0.05."),
    ("F", "P value", True, "F(2,30) = 4.00, p = 0.70."),
    ("Pearson", "P value", True, "Two-tailed Pearson r(10) = .500, p < .001."),
    ("chi-square", "P value", True, "χ²(2, N = 50) = 5.991, P = 0.80."),
    ("z", "P value", True, "Two-sided z = -2.58, p = 0.270."),
    ("partial eta", "partial eta squared", True, "F(2, 30) = 4.00, partial η² = 0.61."),
    ("Wald ratio", "ratio interval", True, "Wald HR = 2.00 (95% CI 1.20–8.00)."),
    (
        "accuracy",
        "accuracy",
        True,
        "Binary accuracy = 0.98, sensitivity = 0.71, specificity = 0.83.",
    ),
    ("F1", "f1", True, "Precision = 0.70, recall = 0.80, F1 = 0.94."),
    (
        "integer mean",
        "integer mean",
        True,
        "Single-item integer score: mean = 2.45, n = 3.",
    ),
    ("fraction", "count percentage", True, "9/20 (75.0%)"),
    ("percent", "percentage granularity", True, "33.3% of 10 participants"),
    ("product", "multiplication", True, "12 × 6 = 84"),
    ("small baseline", "baseline", True, arm_table("small")),
    ("large baseline", "baseline", True, arm_table("large")),
    ("rounded t", "P value", False, "Two-sided t(10) = 2.10, p = 0.062."),
    ("upper tail", "P value", False, "Upper-tailed t(10) = 2.10, p = 0.031."),
    ("adjusted P", "P value", False, "Holm adjusted tests: t(10) = 2.10, p = 0.186."),
    ("rounded F", "P value", False, "F(2,30) = 4.00, p = 0.029."),
    ("rounded r", "P value", False, "Two-tailed Pearson r(10) = 0.500, p = 0.098."),
    ("rounded chi", "P value", False, "χ²(2) = 5.991, p = .050."),
    ("rounded z", "P value", False, "Two-tailed z = 1.96, p ≥ 0.05."),
    (
        "partial eta rounded",
        "partial eta squared",
        False,
        "F(2, 30) = 4.00, partial η² = 0.21.",
    ),
    ("Wald interval", "ratio interval", False, "Wald OR = 2.00 (95% CI 1.00–4.00)."),
    (
        "profile interval",
        "ratio interval",
        False,
        "Profile-likelihood HR = 2.00 (95% CI 1.20–8.00).",
    ),
    (
        "accuracy valid",
        "accuracy",
        False,
        "Accuracy = 77%, sensitivity = 70%, specificity = 84%.",
    ),
    ("F1 valid", "f1", False, "Precision = 0.70, recall = 0.80, F1 = 0.75."),
    (
        "integer valid",
        "integer mean",
        False,
        "Single-item integer score: mean = 2.33, n = 3.",
    ),
    ("fraction valid", "count percentage", False, "9/20 (45.0%)"),
    ("percent valid", "percentage granularity", False, "33.3% of 12 participants"),
    ("product valid", "multiplication", False, "12 × 6 = 72"),
    ("ordinary baseline", "baseline", False, arm_table("ordinary")),
    ("matched baseline", "baseline", False, arm_table("matched")),
    ("rounded baseline", "baseline", False, arm_table("rounded")),
]


def test():
    for case, expected in [
        ("6 of 17 samples (35.2%)", "context"),
        ("6 of 17 samples (35.3%)", "compatible"),
        ("6 out of 17 specimens (41.5%)", "review"),
        ("6 of 17 eligible patients (40%)", "review"),
    ]:
        record = list(observations(case))
        assert (
            len(record) == 1
            and record[0]["kind"] == "count percentage"
            and record[0]["status"] == expected
        ), record
    for name, kind, target, text in CASES:
        rr = [r for r in observations(text) if r["kind"] == kind]
        assert len(rr) == 1 and (rr[0]["status"] == "review") == target, (name, rr)
    for mode in ("sem", "matched", "stratified", "observational", "third", "few"):
        assert list(observations(arm_table(mode)))[0]["status"] == "unchecked"
    for s in [
        "Spearman r(25) = .91, p = .89",
        "F(1.8,3.2)=44.8, P=.65",
        "Weighted 9/20 (80.0%)",
        "t(28) = 2.20, p = 0.036",
        "t(5) = 2.21, adjusted p = .56",
        "accuracy = 99%. Sensitivity = 30%, specificity = 70%",
        "Macro precision = 0.1, recall = 0.24, F1 = 1.0",
        "t(50)=1.3, p=1.5 × 10⁻⁴",
        "t(10) = 2.1, p = 0.05%",
    ]:
        assert not any(r["status"] == "review" for r in observations(s)), s
    assert list(observations("two-sided t(10)=2.10, p<.05"))[0][
        "reversal_for_all_tested_tails"
    ]
    assert list(observations("t(10)=2.10, p<.05"))[0]["status"] == "context"
    assert not list(observations("two-sided t(10)=2.10, p=.05"))[0][
        "reversal_for_all_tested_tails"
    ]
    assert (
        list(observations("Two-tailed z = −3.40, p=3.0e-1."))[0]["status"] == "review"
    )
    assert list(observations("F(2,30)=4.00, P=.029, ηp²=.55"))[1]["status"] == "review"
    assert (
        list(observations("Single confusion matrix precision=.75, recall=.75, F1=.10"))[
            0
        ]["status"]
        == "review"
    )
    assert list(observations("ACC=88%, TPR=50%, TNR=56%"))[0]["status"] == "review"
    for expr in (
        "Welch two-sided t(10.26)=2.10, P=.850",
        "Welch F(2,30.67)=4.00, P=.850",
    ):
        row = list(observations(expr))[0]
        assert row["status"] == "review" and row["alternatives"]
    for expr in (
        "F(2,30.67)=4.00, P=.850",
        "Welch two-sided t(10.26)=2.10, P=.061",
        "Adjusted Welch F(2,30.67)=4.00, P=.850",
    ):
        assert list(observations(expr))[0]["status"] != "review", expr
    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        txt = base / "paper.txt"
        text = CASES[0][-1]
        txt.write_text(
            "Shared control. <script>doBadThing()</script>\n" + text + "\n" + text
        )
        xml = base / "article.xml"
        xml.write_text(
            "<article><front><article-meta/></front><body><p>F(2,30) = 4.00, <italic>P</italic> = 0.70.</p></body></article>"
        )
        out = base / "result"
        subprocess.run([ROOT / "scripts/run", txt, xml, "--out", out], check=True)
        audit = json.loads((out / "audit.json").read_text())
        rows = json.loads((out / "screening.json").read_text())["text"]
        assert len(rows["records"]) == 3 and len(rows["context"]) >= 1
        assert audit["coverage"]["reporting"]["groups"] == 2
        assert len({r["signal"] for r in rows["records"]}) == 2
        assert all(h["details"]["review_only"] for h in audit["signals"])
        assert "<script>doBadThing" not in (out / "worklist.html").read_text()
        subprocess.run(
            [ROOT / "scripts/check", out], check=True, stdout=subprocess.PIPE
        )
    print(
        "PASS statistical triggers, guardrails, source precision, grouped leads, text and JATS intake"
    )


if __name__ == "__main__":
    test()
