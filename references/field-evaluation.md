# Match the reported measurements before interpreting a lead

## Check short series on unused observations

The field stage tests eligible nonmonotone spans of 6–96 cells. A reference lookup compares the shape of four to six values with a fixed grid of R, NumPy and Java statistical streams. The Java comparison follows [java.util.Random](https://docs.oracle.com/en/java/javase/17/docs/api/java.base/java/util/Random.html) for uniform and Gaussian draws. It requires no Java installation. R coverage requires Rscript.

For 12–14 values the search uses two disjoint five-cell windows. For 15 or more values it uses two six-cell windows. A shorter series uses a single window. The last two or more cells can never nominate a match. Each proposal fixes a positive scale, location and tolerance on the lookup cells. At least two of the final cells must agree. Below ten observations, require additional support from a separate source range with disjoint draws from the same initializer. A scaled copy does not supply that support. At length 12 or greater one exception may be shown as a partial match. A withheld check within a known workbook is distinct from a new paper evaluation.

Inspect `scope.checked_prefixes` in `fields.json` for the reference families and budgets. Corroboration limits, discarded neighbors, missing R coverage and omitted spans can reduce coverage. Read `training_cells`, `withheld_cells`, `withheld_matched` and `exception_cells` in a new record or in the existing record's `prefix_checks`. These checks retain earlier evidence and do not add duplicate alerts for the same source and alignment.

Use `python scripts/evidence_levels.py /case/investigation` to check the numerical index against all six saved stage ledgers. Verify the stage outputs against the original sources separately. The index counts overlapping review leads. Never use that count as a paper-level score.

Run the full driver with the original reader-visible workbooks and figure images. Use a fresh directory. The fields pass is also available separately.

```sh
python scripts/fields.py /case/investigation/audit --out /case/field-review
python scripts/verify.py /case/field-review
```

Check the source hash, exact locations, skipped sheets, omitted ranges and search caps. The scanner never needs a paper name, DOI, allegation, seed or target location. It works on visible rows and columns. Optional R needs Rscript. There is no online search. The first run builds a public reference cache in the user's cache folder. Set PUBPEERCHECK_CACHE to change the location. Reserve at least 1 GB of free space for the basic index. Allow several additional GB and more time for extended R indexes. Set PUBPEERCHECK_EXTENDED_R=0 to omit the extended R searches and check the omissions in the field ledger. The index uses standard NumPy, R and a local compatibility implementation of a 256-layer normal distribution. A matching integer does not identify software, a date, a person or intent.

Inspect every matched range in its original units. For 6–7 points, require simple coefficients and a disjoint corroborating interval from the same stream. An additional rounded series only supports a stronger anchor. Small residuals in two groups are labelled paired resemblance. Verify whether exceptional points, rounding or choice of a model could change the interpretation. Do not report a near-match as exact replay. For longer traces, the first 360 values may nominate up to five stream segments. Two separate later intervals and one-draw-shift alternatives check the selected sum. An aligned fluctuation is not a reproduction of the complete measurements. Fitting and choosing a family on these papers cannot measure future performance.

Keep every full figure intact. The local comparison pass tests automatically proposed regions, records coordinates in the original images and tests displaced matches, local texture and spatial support. Check shared channels, intentional repeats, positive controls, plots, scale bars and graphics before attributing any meaning to an alignment. Some charts, narrow lanes and white-background crops will be missed. Use the evidence only for manual follow-up. No additional screening lead is exported as a verified issue.

Release validation must use distinct real papers for development and holdout. Report the first locked pass, post-reveal changes, per-type rates, denominators, failures, matched components only, and workload on unverified papers. Never pool uncertain alarms with confirmed false positives. Keep the established synthetic controls as regression checks only.

## Check the experimental meaning of every proposed match

Inspect `series_checks.review` for large repeated tables, adjacent copies of a series, long rows after different starting values, and shared low-order digits. Check the two ranges in the source and verify labels, precision, repeated formulas, shared controls and shared subjects. A low-order match alone provides no evidence of origin. Check `repetitions.review` separately for smaller duplicates. Report coverage limits even when neither list has leads.

For a conditional rounded fit, read the predictor and response from the same table. Verify the training positions, subsequent validation positions, discrepancies and rounding. The ordered predictor alone never counts as a lead. Review stated simulations, imputation and other legitimate explanations. A relation fitted on opening rows does not constitute a separate blind paper evaluation.

Inspect `formula_checks` for summary formulas included among their inputs and `group_sizes` for count differences. Confirm the independent unit and check which test the paper actually reports. For image leads, show both located regions and surrounding panels alongside the authors’ labels. A copied control, a repeated legend, or overlapping fields can be intentional. Do not equate requests for review with verified problems.


The image ledger assigns a review order. Inspect entries marked `first`, then `context`. The latter include possible diagrams, channels, inset enlargements and weak local texture. Some real overlaps are in that second group. Preserve both groups in the evidence and the overall review count.
