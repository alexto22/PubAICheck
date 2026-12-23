"""Generate reproducible, explicitly synthetic inputs for a local walkthrough."""

import csv
from datetime import datetime, timezone

import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill


def generate(root):
    root.mkdir(parents=True)
    folder = root / "reader"
    folder.mkdir()
    text = folder / "Synthetic results.txt"
    text.write_text(
        "Synthetic demonstration. No human or experimental data.\n"
        "The simulated traces share a background component. Check the shared reference before interpreting the match.\n"
        "The following arithmetic discrepancies are intentional.\n"
        "A two-sided test yielded t(10) = 2.10, P < 0.05.\n"
        "A separate analysis yielded F(2, 30) = 4.00, P = 0.029, partial η² = 0.61.\n"
        "The binary classifier showed accuracy = 98%, sensitivity = 71% and specificity = 83%.\n"
        "For comparison, the Holm-adjusted comparison gave t(10) = 2.10, P = 0.186.\n"
        "An interval with no stated method was HR = 2.00 (95% CI 1.20–8.00).\n",
        encoding="utf-8",
    )
    code = folder / "Synthetic evaluation.py"
    code.write_text(
        "# Synthetic excerpt. Read as text only. No dataset or executable pipeline is supplied.\n"
        "scaled = StandardScaler().fit_transform(features)\n"
        "x_train, x_test, y_train, y_test = train_test_split(scaled, labels)\n"
        "model.fit(x_train, y_train)\n"
        "held_out = model.score(x_test, y_test)\n"
    )
    path = folder / "Synthetic measurements.xlsx"
    w = Workbook()
    s = w.active
    s.title = "Signals"
    s.append(["Wavelength (nm)", "Trace A", "Trace B", "Independent trace"])
    rng = np.random.default_rng(672)
    x = np.arange(60)
    fluctuation = rng.normal(0, 0.3, len(x))
    for j in x:
        s.append(
            [
                400 + 2 * int(j),
                float(3 + 0.11 * j + fluctuation[j]),
                float(8 - 0.078 * j + fluctuation[j]),
                float(3 + 0.11 * j + rng.normal(0, 0.3)),
            ]
        )
    s = w.create_sheet("Measurements")
    s.append(["Series A", "Series B", "Series C", "Reference", "Formula", "Purpose"])
    for j in range(8):
        val = round(float(rng.uniform(10, 45)), 4)
        s.append(
            [
                val,
                round(float(rng.uniform(10, 45)), 4),
                val if j < 5 else float(rng.uniform(9, 35)),
                float(rng.uniform(1, 2)),
            ]
        )
    for j, (formula, label) in enumerate(
        [
            ("=RAND()", "Demonstration only"),
            ("=AVERAGE(A2:A9)+1.5", "Verify the offset"),
            ("=AVERAGE(B2:B9)*100", "Unit conversion"),
            ("=MEDIAN(C2:C9)", "Unmodified summary"),
        ],
        2,
    ):
        s.cell(j, 5, formula)
        s.cell(j, 6, label)
    for sheet in w:
        sheet.freeze_panes = "A2"
        for c in sheet[1]:
            c.fill = PatternFill("solid", fgColor="155D5B")
            c.font = Font(bold=True, color="FFFFFF")
            sheet.column_dimensions[c.column_letter].width = 26
    w.save(path)
    with (root / "access.csv").open("w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(
            [
                "Study",
                "File",
                "Access status",
                "Public URL or simulated packet",
                "Version",
                "Access date",
                "Panel or sheet",
                "Derived from",
                "Eligible",
                "Reason",
            ]
        )
        for p in (text, path, code):
            wr.writerow(
                [
                    "Demo",
                    p.name,
                    "Simulated",
                    "Synthetic reader packet",
                    "0.10.0-alpha",
                    datetime.now(timezone.utc).date(),
                    "All",
                    "scripts/demo.py",
                    "yes",
                    "Simulated exercise only",
                ]
            )
    (root / "Read me.txt").write_text(
        "Synthetic demonstration only\n\nOpen scan/worklist.html and expand the checks.\n"
        "Measurements repeats five numbers. The two traces share an additive component despite opposite slopes.\n"
        "Inspect the formula locations without recalculating the source. Missing formula caches are expected.\n"
        "The text contains three reporting discrepancies. The adjusted comparison and unspecified interval require context.\n"
        "The Python excerpt fits a scaler before the split. No study code is executed.\n"
        "Other low-priority observations can arise from short sequences and derived quantities. Review them individually.\n"
        "Only unmodified files at the original scan paths can be verified by scripts/check.\n"
    )
    return folder
