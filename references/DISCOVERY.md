# A match is a reason to reconstruct a result

Keep three separate records. The first states what the paper claims, the second lists relationships found by the search, and the third shows which relationships survive a source check and affect the claim. A review may stop with an unresolved question.

## Protect an independent first pass

1. An informed reviewer can prepare the public article, its supplements and a neutral access list. Before anyone searches for anomalies, assign the full packet to a fresh context. Do not include annotated images, focus panels, expected results, earlier runs, high-risk case names, public criticisms or a private benchmark key. Separate studies and revisions. If this cannot be done, call the check informed.
2. For an answer-free review, read the original article and legends first. List the results in scope, figure and table claims, outcome, groups, expected unit, reused controls, derived measurements and a check that would contradict each interpretation. Copy [the claim header](../assets/pre-review.csv) to a file **outside** the reader folder. Give each row a distinct ID. Enter unknown where necessary. Use one row per testable claim and relative filenames from [access.csv](../assets/access.csv). Record a public link and version, or a simulated source explicitly.
3. Run the following commands from the skill folder, using absolute case paths. Keep files and findings separate. The lock binds local bytes and times. It cannot verify who saw a result or establish the true publication time.

~~~sh
./scripts/challenge freeze --reader /case/reader --access /case/access.csv --claims /case/claims.csv --out /case/lock
./scripts/check /case/lock
./scripts/run /case/reader --mode full --out /case/scan
./scripts/check /case/scan --init-issues /case/issues.json
./scripts/challenge recheck /case/scan --lock /case/lock --out /case/verification
./scripts/check /case/verification
~~~

The control replay reads public spreadsheet or delimited cells a second time, checks visibility and uses the stored coefficients, seed and exact draw positions. It also checks the neighboring seed, one-draw shift, natural order for permutations, repeated cells and any tested larger range. Use repeated `--signal ID` options for up to 50 leads per call. Record every failed, unsupported or graphic-only replay. Check the observations in challenge.json, including original cells and any discrepancies. A replay and control use the discovery sample. For a material finding, compare directly with the original cells and an independent calculation or an independent implementation. A distinct block predicted before inspecting it is stronger evidence.

4. Freeze the full initial report with an external digest before revealing prior comments. Then check publication status, corrections, explanations and published critiques. Record what was detected automatically, what a reviewer found, what was missed, what came only from a hint, and anything that contradicted an apparent problem. A revised run that has seen the answer is a regression. Preserve the original outcomes. Do not let the topical content of a blind assessment enter the skill or synthetic tests.

## Check the plotted result against its source

- Map the experimental quantity, group names, order, units and denominators to the figure. Check the legend and source labels before using the numerical pattern to suggest a different ordering. Inspect sibling panels, units, repeated controls and alternate versions within the eligible release.
- In screening.json, agreement records include named summaries in simple visible tables, ordered metadata and conditional links between counts, the number of measurements and repeated tails. Check all candidate links. A matching sum does not identify the objects or the range used for a plot. Compare the full range and both sides of each proposed boundary, keep blanks in place, and check consistency with actual plotted points. Row order can suggest a verification step. It cannot reconstruct history.
- Run a focused comparison for consequential plots. Copy [the synthetic plan](../assets/groups-example.json), replace all example fields, pin both the source and a figure, and transcribe the published annotations. Use distinct series IDs across the plan. Preserve every group, including those that agree.

~~~sh
./scripts/map-groups /case/panels.json --file fig=/case/reader/article.pdf --file workbook=/case/reader/source.xlsx --out /case/groups
./scripts/check /case/groups
~~~

Use string values for printed decimals to preserve trailing zeros. For means measured from an image, supply a linear_axis with two values, matching pixels, a nonzero uncertainty_px and a render description. Put mean_pixel alongside printed in each group. Do not infer nonlinear or truncated axes. Check a second calibration or have another reader confirm the transcription. For a proposed permutation, report whether the solution is unique. More than one mapping may fit. Never infer the intended corrected labels solely from proximity.

Use summary_unit row for a descriptive comparison of the plotted rows. If public IDs demonstrate nesting, enter unit_ids in row order, cite id_evidence, use unit_mean and check independent counts and technical repeats. Never pair adjacent rows by convenience. Separate biological n from the number of dots, observations or wells. Recompute a named analysis only when the design identifies the test and independent units. Ask how discrepancies change the reported claim.

## Search coverage is finite and adaptive

The original exact pass, the shape-prefix screen and the extended search have different budgets. The default full run searches visible numeric runs in both directions and independently searches subgroups bounded by nearby labels. Hidden or inaccessible values, unsupported formats, oversized inputs and exhausted limits reduce coverage. See the per-source counts under generator discovery, the recorded arguments and the gaps in audit.json. Keep short_prefixes private. They include preliminary fits that can disappear after an additional point.

| Pass | What the default can find | What to inspect |
|---|---|---|
| Direct and prefix checks | 27 starting seeds and the legacy exact window. Separate prefix shape checks include R when installed. | Verify the original cell order and exact window. Tolerance for exact matches does not give a rounding interval. |
| Expanded windows | Up to 120,000 candidate positions in full mode and 220,000 in deep, sampled across sheets. Six or seven values can be provisional. Eight-value windows and longer anchors search rounded blocks, embedded runs and clear changes in stored precision. | Gaps break series. Repeated prefixes supply no new draws. Distinct formulas can fit rounded output. Read the beginning, end and exceptions in the source. |
| Transformations | Affine fits and selected reordered, clipped, alternating, log, logistic and trend fits. Some test a named time or neighboring x column. A bounded check handles mixed fixed and scientific decimal presentation. | Confirm the assumed x variable, shape and range. Check graphic coordinates independently. The more choices made during fitting, the weaker an apparent match. |
| More initial values | At least 12 observations, offset zero, on a fixed set including 0–1023, years, common digit patterns and YYYYMMDD integers from 1990 through 2026. NumPy normal and uniform, Python random and available R normal and uniform. | This pass tests only the start of each reference. The date-like integer is a number. It cannot date a file, observation or action. |
| Longer streams | Full searches to offset 512 for the regular flexible grid. The prefix pass reaches 16,384 in deep. The flexible index has a separate cap. Two standard MT19937 references and up to 32 streams in total nominated by earlier matches can reach 16,384 in full and 65,536 in deep. | A secondary search depends on previous matches. Disclose the actual offsets, number of anchors, sampling and any cap. The normal reference uses 256 equal-area layers, compatible with the printed [MATLAB example](https://www.mathworks.com/help/matlab/ref/double.randn.html). No vendor software or version has been identified. |
| High precision subsets | Fixed unit-interval endpoints at tenths, or scale one and offsets at hundredths, for the default MT uniform reference. At least six distinct draws with a common offset are required. | Always provisional. Review the exact positions, all remaining values, the common-offset count and extra fitted offsets separately. They need not be consecutive. Do not add overlapping subsets or windows. |

An explicit seed list replaces default and supplemental seed grids. An explicit explore-offset also bounds long offsets. Use -1 to disable the flexible and shape passes, or quick for a reduced run. Use separate output directories for every change. Missing R limits the available streams. Never execute an article's analysis code to check an identity.

Use the numerical control option for consequential or large searches. The example below repeats the expanded search on two unrelated starting grids, with identical eligible positions and the same number of initial seeds. Adaptive extensions may differ. The control results are separate in screening.json and never enter the evidence queue.

~~~sh
./scripts/run /case/reader --mode full --decoys 2 --out /case/controls
./scripts/check /case/controls
~~~

A matched seed, high correlation, small residual, resolution index, clean control grid or low hit count cannot establish a probability of misconduct. Do not report a discovery score as a P value. Assess named negative controls, sibling figures and known inputs. Evaluate at the level of independent studies. Match dose, precision, transformations, multiplicity and replicate structure before comparing background rates.

## Inspect graphics independently

- PDF and SVG marker families are candidate positions, including possible overlap, clipping, masked elements, insets and jitter. Check axes, units, panel boundaries, grouping and drawing order on the visible original. A match on a jitter axis can be routine. Confirm that any matched coordinate represents a measurement. A spreadsheet and its plotted copy are the same observations.
- For sparse panels, a bounded second pass checks containment under flips, rotations, contrast inversion and selected scales, plus local translated copies. Match detail in several separated regions against shifted controls. Work with original resolution for conclusions. Record how many pairs were skipped and rerun selected panels individually. Shared labels, axes or scale bars can dominate registration. Little agreement away from sharp edges lowers review priority. Resizing, compression and denoising can also weaken background support.
- Check unstretched acquisition fields, labels, channels and shared controls. For strips, confirm lane boundaries, lane count, protein, loading controls, declared reuse and ordering. Fitted transforms and grayscale previews cannot decide image provenance. Preserve alternate alignments and any mismatched region.

## Separate detection, disclosure and consequences

Record three outcomes separately for every consequential candidate.

1. Which public values or regions reproduce under a specified rule, and where does that rule fail?
2. Were those values used for measurement, plotting, a reference simulation, imputation, bootstrapping, normalization or another disclosed purpose? What evidence would distinguish them?
3. Which exact claim could change, what survives the strongest ordinary explanation, and what minimum public correction or source record would resolve the question?

A routine plotting explanation can resolve an exact match. A verified mismatch can require clarification even when its cause is unknown. Keep unresolved questions private as directed in the [review rules](REVIEW.md).

## Extend the first pass without choosing a target

For a broad audit with visible numerical tables, run this separate pass **before** opening outside commentary. Use an entirely new output directory. It reads the verified primary packet. A quick primary pass or custom primary seed list does not narrow this independent grid. If the user requests only a particular set of seeds or a quick run, leave this extension off and state the scope.

~~~sh
./scripts/sweep /case/scan --out /case/extended
./scripts/check /case/extended
~~~

Read summary.md and sweep.json together. Keep the primary queue, the extended output and the decisions separate. Inspect scope, gaps, manual, omitted and omitted_long even if there are no matches. Count each observation once across overlapping ranges, order choices and passes. Recheck against the plotted axis and the paper's descriptions of simulations, processing and measurement. Do not import the extended search into a blind score after unblinding. A reproducible search documents the procedure, not the interpretation.

- The reader reopens pinned UTF-8 CSV and TSV or visible XLSX and XLSM tables. It uses visible cached values and excludes hidden rows, columns and worksheets. It does not calculate formulas. A blank interrupts a series. A change in the width of a contiguous numeric block ends that rectangle. Review formula cells and uncached entries manually. Other formats require a separate check.
- The search checks contiguous rows and columns, runs with a completely labelled adjacent grouping and full rectangles in row and column order. Rectangles are 2–64 by 2–64 with 16–4,096 values. A proposed matrix replay must cover at least 80% with support in every row and column. Series longer than 10,000 positions are skipped. No observations are reordered to maximize agreement.
- It uses ten-value starting windows, the nearest signed shape per reference batch, a fixed scale and intercept, and forward prediction of the whole block. It checks decimal places, significant digits and an optional single absolute-value operation for a nonnegative series with at least two matched negative predictions before taking the absolute value. At least 12 positions, eight distinct observed values and a continuous run of ten must agree. The anchor is part of the fit. Inspect positions outside it, all exceptions, all reflected indices and both controls. A recorded prefix separated by a single missing reference draw is a separate conditional observation. Do not impute the missing value or assume an exclusion.
- It checks the stated Python and NumPy reference grids through offset 4,096. The R grids reach 16,384 and include normal draws following one uniform draw. Two MT19937 references with initial integer 5489 reach 131,072. See scope.search.shards for exact seeds, engines and offset limits. The extended pass checks shifted and neighboring-seed controls independently of a primary decoy search.
- For one-dimensional series of 128 or more entries, two long streams also screen for agreement after taking third differences. This test uses the initial 18 entries for discovery, both 48-entry ends and the whole profile for comparison, with the final 48 separate from nomination. It is sensitive to rounding and smoothing. A high correlation indicates a relationship in the fluctuations only. It cannot reproduce the unfiltered signal. Never add filtered cases to the direct replay count.
- Coverage caps include 200 MB per file, 500,000 cells and 100,000 rows per sheet, 3.5 million cells total, 30,000 ranges, 2.8 million candidate values, 36,000 anchors, 1,000 proposed alignments for model fitting and 200 records or 240,000 observation positions for reporting. Split at document boundaries if needed, log every rerun and never silently drop an unsupported or truncated sheet.

The checker rereads original cells using a separate extraction path and applies the frozen generator, order, offset, model and controls without searching again. Hashes catch accidental changes when compared with a trusted copy. They do not authenticate the source or prove that a prior reviewer searched exhaustively. Missing software, undisclosed transformations, unsupported distributions, arbitrary seeds or sparse observations can all produce misses.

## Check positions and transformed series independently

For a broad numerical review, keep this exploratory pass alongside the extended search. It reads the same original, visible sources through the primary scan and keeps its own fixed grid. Skip this step for a quick scan or a request limited to other tests. Its four checks can identify problems that a straight-line comparison misses. The output summary is private working material. Open patterns.json to review every location, unmatched position, comparison count and omission.

~~~sh
./scripts/patterns /case/scan --out /case/patterns
./scripts/check /case/patterns
~~~

- **Order after transformation.** For a series of 48 or more observations, the first 32 ranks nominate a candidate. Check Spearman correlation in the whole series and both halves. Require absolute correlations of at least 0.97 overall and 0.94 per half in the same direction. This is an order check only. The search tests NumPy uniform and normal streams, integer keys 0 through 1,023 and the ordinary grid at the start, then offsets up to 512 for the ordinary grid. A possible matching distribution does not identify the originating software.
- **Values under a fitted rule.** For a rank candidate, the first part of the series can set a truncated-normal quantile function or an exponential model with a lower limit. The separate latter part tests the coefficients. Candidate selection also uses the full series. Record its influence and separate the exact rounded predictions from every exception. Independent confirmation needs a new series or a separately fixed prediction. Ties at a floor can make shifted or alternate seeds agree at many individual positions. Count distinct values as well.
- **Rounding to a grid.** For data in the unit interval, test candidate 12-point windows every four positions. Check a single affine rule and equally spaced levels, then export precision. It requires at least 16 matching positions, 14 consecutive and 12 distinct values. At most four candidate denominators from 8 through 20,000 enter follow-up per window. They must remain distinguishable at the reported precision. Check instrument resolution and rounding before treating this as unexpected.
- **Short groups.** For rectangles with three through six measurements per group, the first and last values in each group determine a separate linear rule. Only the interior values test that rule. Four aligned groups in a span of five, at least three distinct rules and a common reference alignment are required. Preserve the surrounding groups and failed fits. Any one three-point fit is insufficient. A negative starting offset means earlier cells lack reference values. Report the fitted endpoints separately.
- **Fluctuations.** For series of at least 128, compare non-overlapping sections of 64 using first or third differences. At least two sections must have an absolute correlation of 0.9995 or more with consistent slopes within 10%. Ignore an incomplete last section and report it. The initial part of a qualifying section nominated the alignment. Distinguish fluctuations, the overall shape and the raw levels. Check prior filtering or any reference and background correction. Do not claim that a filtered match reconstructs the underlying measurements.

Coverage limits include the [extended reader limits](#extend-the-first-pass-without-choosing-a-target), 2,500 ranked series, 24,000 grid windows, 2,000 small rectangles and 16,000 sections. Up to 150 records or 180,000 positions are retained. Check scope.patterns and scope.gaps, including which references, positions and fits were eligible. Every case includes shifted and alternate reference checks. Small-group controls also fit the two endpoints in each control group. For the remaining checks the controls keep the fitted model fixed. A few control matches may occur. Neither a single failed control nor a clean control run measures the chance of a false finding. Count overlapping evidence once.
