# Reproduce a specific comparison

**Reader access is required.** Follow [the evidence boundary](../SKILL.md#reader-only-evidence) before using any example.

Use real source files and blank output paths. The commands are offline. Keep the plans, checksums, commands and unmatched rows. The [number plan](../assets/trace-example.json) and [image plan](../assets/panels-example.json) use fictitious addresses for syntax only. Substitute verified fields. Validate the question before using a model.

For a saved numerical lead, see [the fixed replay procedure](DISCOVERY.md). It preserves the selected parameters. The trace command below can fit a new model or search a stated grid. Label refits as exploratory. A 256-layer normal reference is available as MT19937.ziggurat256. An explicit initializer of 5489 corresponds to the default reference. Do not confuse it with NumPy's normal distribution or claim package identity.

## Values and generators

```sh
./scripts/trace /case/plan.json --file w=/case/data.xlsx --out /case/replay
```

- Each series needs an id, a file alias, a single contiguous row or column in cells, and sheet for Excel. Use simple identifiers beginning with a letter. Repeat --file for other inputs. CSV and TSV are UTF-8, with original row numbers including headers. XLSX and XLSM retain cached formula results and formula text. No evaluation. Missing values, uncomputed formulas, overlapping comparisons and invalid ranges stop the replay. Split ranges explicitly and explain omissions. Binary floating point is used. Recheck delicate decimal claims in the source XML or another parser. Original formatting and display precision are separate.
- Each check has id, kind and model. **pair** uses a and b with equal length. Order is forward by default. reverse reverses the input only. sorted compares ordered multisets and cannot establish original row correspondence. Use identical for exact numeric equality, fixed for externally specified scale and optional intercept, ratio for one multiplier selected from the largest absolute input in a nonzero prefix (fit_n defaults to 1), or affine for a fitted intercept and multiplier. Preserve different total lengths and excluded tails with exclusions. Test later points without refitting. Explain units and transformations first.
- **rng** uses an ordered list of ids. Pick engine, seed and offset (zero-based number of skipped draws), or use search with engines, seeds and max_offset. Searches compare absolute correlation of at most 48 leading values in each of the first three groups and return the strongest candidate and next score. Every following range consumes consecutive draws. Per-group coefficients cost degrees of freedom. Use one scale across groups when the scientific claim requires it. Record prior leads, all earlier exploratory attempts and alternate layouts too. A best match exists even for unrelated data. A fixed recipe checked on untouched observations is stronger.
- Engines include numpy.RandomState.normal, numpy.RandomState.uniform, numpy.default_rng.normal, numpy.default_rng.uniform, python.Random.random, python.Random.gauss, python.Random.normalvariate and optional R.rnorm, R.runif, R.rnorm_after_runif. The last option discards one uniform draw before counting skipped normal draws. Use Rscript with Mersenne-Twister and Inversion. A compatible stream does not identify the actual software.
- For affine fits specify fit_n per group, or "all" to declare no values left for a check. The unrounded fit uses least squares. With decimals the fit minimizes maximum deviation in quantization steps, allowing an explicit ceiling. The output rounds using NumPy then clips at the chosen ceiling. Check rounding conventions, precision and saturation against the actual source. Record each attempted adjustment. Never quietly remove a miss. Default tolerance is the larger of 1e−12 times range and eight floating-point spacings. A specified atol must be at most 0.001 of the range. An identical comparison uses zero tolerance.
- Read trace.json for search size, source hashes, selected cells, formulas, versions, coefficients and exclusions. Inspect rows.csv for **every** prediction and exception. “Check” means outside the coefficient fit. It may still be discovery data. Run a wrong offset, seed or matched negative control. Do not infer likelihood or a universally unlikely coincidence. Claims of chance require a defensible null, all search paths, dependence, measurement precision and multiplicity accounted for.

## Compare fluctuations across curves on a shared axis

Use this optional trace plan for ordered measurements such as spectra. Verify that all columns use the same physical axis and select comparable sibling curves before examining results. Here A is the axis and B–D are illustrative measurements in a CSV.

```json
{"series":[{"id":"x","file":"w","cells":"A2:A101"},
           {"id":"a","file":"w","cells":"B2:B101"},
           {"id":"b","file":"w","cells":"C2:C101"},
           {"id":"c","file":"w","cells":"D2:D101"}],
 "checks":[{"id":"profiles","kind":"curves","axis":"x","ids":["a","b","c"]}]}
```

Use 2–32 distinct aligned curves on a single sheet, with at least 12 points and equal nonzero axis increments (relative tolerance 1e−7). This single-axis form uses no interpolation or exclusions. A decreasing axis is reversed with its measurements. In trace.json inspect every pair's Pearson correlations of levels, first differences and second differences (n, n−1 and n−2 values). Second differences remove linear trends but retain peaks and curvature. Null means variation is unresolved at working precision. These comparisons make no predictions and add no rows to rows.csv.

Compare the candidate with all selected pairs. Check shared peaks, preprocessing, smoothing, common references and intentional reuse before interpreting a match. Adjacent differences share observations. Do not assign significance or infer copying from correlation. Independently reproduce the differences at the original cells.

Inspired by PubBug’s [curve comparisons](https://github.com/dnncha/pubbug/blob/bcc1caa090725979751f8b8b1f119720918ccbdb/src/lib/forensics/spectra.ts) and [sibling checks](https://github.com/dnncha/pubbug/blob/bcc1caa090725979751f8b8b1f119720918ccbdb/docs/audit-checks.md). The focused comparison returns every selected pair. The [automatic worklist](SCREENING.md) separately ranks candidates and records its limits.

### Compare two explicitly different grids

Use `axes` in the same order as `ids` and supply a common physical unit after confirming the source units. Each response must align with its own axis on the same sheet. Ranges cannot overlap. Use `--file u=/case/a.csv --file v=/case/b.csv` for the synthetic example below.

```json
{"series":[{"id":"xa","file":"u","cells":"A1:A60"},
           {"id":"a","file":"u","cells":"B1:B60"},
           {"id":"xb","file":"v","cells":"A1:A119"},
           {"id":"b","file":"v","cells":"B1:B119"}],
 "checks":[{"id":"overlap","kind":"curves","axes":["xa","xb"],"ids":["a","b"],"unit":"nm"}]}
```

Check `overlap`, `original_points`, `reversed_axes`, `grid` and `step`. Only the overlap of monotone axes is used. The program never converts units, extrapolates or sorts unordered points. It retains an identical uniform grid and otherwise resamples both series linearly to the smaller point count in the overlap. Reject sparse overlap or gaps spanning more than four median increments. Compare one-point shifts and sibling pairs before interpreting any agreement. Interpolation can create correlated differences. Verify the original observations independently.


## Check reported statistics separately from fabrication findings

Use `./scripts/reconcile PLAN --out NEW` with a verified transcription. Example using synthetic values:

```json
{"kind":"reporting","source":"Synthetic example","assumptions":"Ordinary two-sided t test, unadjusted, exact df","alpha":0.05,
 "rows":[{"ref":"Results paragraph 2","test":"t","stat":"2.10","df":[10],"tail":"two","adjustment":"none","op":"<","p":"0.05"}]}
```

For each result record the exact location, original number strings and operator (=, <, <=, >, >=). Use t, z or pearson with two, lower or upper tails. Use upper for F and chi2. Supply exact integer degrees of freedom in a list, numerator then denominator for F, n−2 for ordinary Pearson correlation under zero correlation, and [] for z. Verify the null distribution and alpha from the source. Use adjustment none only for verified unadjusted results. Leave uncertain rows unchecked. Exclude permutation, adjusted and nonstandard tests. If the source explicitly gives rounded decimal df for a t or F distribution, use quoted decimal strings such as `["10.26"]` or `[2,"30.67"]`. JSON floats discard printed precision and remain unchecked. Integer df are exact. The calculation lets each quoted df vary by half its final place. For the [t](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/TDist.html) and [F](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/Fdist.html) distributions, it bounds each chi-square variate and its divisor separately. This conservative envelope can withhold a borderline discrepancy. Inspect `df_intervals`. A named Welch t or F test with printed fractional df can produce a review item. If the method is unspecified, the automatic screen retains a fractional-df mismatch as context for the reviewer.

Read result.rows in reconciliation.json. The check allows half a last printed unit on the statistic and equality P values, treating boundary ties as compatible. Inequality cutoffs are fixed. A decision reversal requires the reported and calculated ranges to imply opposite decisions under P < alpha. An equality printed as 0.05 can straddle the threshold. Check unchecked rows, original typesetting, transcription, tail and corrections independently. Keep reporting discrepancies separate from evidence about data integrity. Inspired by [PubBug statcheck](https://github.com/dnncha/pubbug/blob/bcc1caa090725979751f8b8b1f119720918ccbdb/src/lib/forensics/statcheck.ts).

## Discovery in scripts/run

The base contiguous pass is documented in [methods](METHODS.md). The new linkage pass examines rows and columns with five or more contiguous values and at least four distinct values among the first 60. It omits regular arithmetic and geometric series over that prefix. It tests exact full vectors, reversals, nonoverlapping internal blocks and shared ordered fragments using first five-value anchors. It compares aligned unequal prefixes using five discovery values, at least eight matches and at least 90% agreement. The 5-value signature is quantized for indexing. Tolerance is the larger of 1e−11 times the target prefix range and 16 spacings. A short or tied sequence can be a coincidence. Preview text left of and above a starting cell may describe a neighboring group. Check the original merged headers.

Bounds include 42,000 vectors, 1.6 million indexed values, 400,000 cross-vector windows, 2 million extensions, 12 previous affine candidates per key, 2.5 million paired observations and 500 emitted groups in this pass. Overlaps, regular values, very short sequences, non-prefix transforms and data beyond limits may be missed. The first anchor may prevent other matches from being found. Check coverage and pursue targeted ranges.

Full and deep add an exploratory search (offsets 0–256 or 0–16,384, respectively, or --explore-offset -1 to disable). It compares normalized five-value prefixes within 5e−6 Euclidean distance in either direction, follows near-exact affine runs to the first break with tolerance of 2e−6 times the range, and chains consecutive generator offsets across separate vectors in source order. A chain needs at least 12 total values. Full eligible lengths and tails remain visible. Up to 1,024 values per segment. Groups can skip intervening material. Justify order and exclusions. A separate exploratory pass compares 32-value windows with initial generator draws, retaining at most the strongest absolute correlation of 0.94 or higher per batch of up to 256 positions. Check audit.json for positions, exclusions, streams, caps and failed attempts. All of these are nominations for verification.

## Images

```sh
./scripts/panels /case/panels.json --file fig=/case/figure.png --out /case/batch
./scripts/compare /case/figure.png /case/figure.png --box-a 60 30 360 240 --box-b 380 30 680 240 --out /case/pair
```

Supply 2–32 labelled boxes for a batch. Use different --file aliases as needed. Coordinates are left, top, right, bottom in original pixels with the right and bottom edges excluded. PDF pages render at 2,400 pixels wide for this operation. Use page or --page-a and --page-b for 1-based pages or planes. A batch permits 30 MP across crops and retains 20 exhibits by default (up to 50). Inspect pair records even after the cap. An overlapping crop on the same source is an exclusion to examine. Visually inspect similar texture even when no eligible keypoints exist.

For a known pair the tool checks four variants (reflection and intensity inversion) and retains up to one fit per variant with distinct support. It removes fits overlapping more than 25% of the smaller target support. Check all part-N files and transforms. See comparison.json for original pixel coordinates, derived previews, matrix from A to B, scale, inliers and support. Original RGB displays, marked crops, aligned grayscale, red/cyan overlay, support mask and absolute difference are saved separately when applicable. White background replaces transparency. Other modes may be contrast-adjusted previews. Zero difference outside the mask carries no information. Detail correlations subtract a blurred copy and compare four 8-pixel shifts. Alignment, support and shifts were selected on the same image. They are descriptive, never independent observations or a statistical test.

Independently confirm at least three distinctive structures and inspect unmatched edges, negative pairs, labels, compression and acquisition context. Show unaltered context and a declared transformation. If multiple regions align differently, a single whole-panel relabel does not explain the geometry. This alone cannot identify the processing history or the effect on other results.

## Follow-up, survival and group labels

Use `./scripts/reconcile /case/plan.json --out /case/result` for a manually verified source-to-claim reconciliation. Save the independent extraction and source checksums with the plan. The launcher checks arithmetic on the plan. It does not verify the transcription.

- [Follow-up plan](../assets/followup-example.json). Enter every event or right-censoring record, time origin, group, source cell, and number of measurements at each visit. Use one row per subject followed from time zero. Code 1 means event and 0 means censored. Enter subject keys only if verified. This excludes staggered entry, competing risks, repeated events, weights and replacement. Count all same-day exits as potentially measured. Compare the strict earlier-exit bound, and the more permissive bound retaining earlier censors. A censor means unknown later status. Never describe it as a death. Recalculate the Kaplan–Meier curve with same-time events preceding censoring. Compare only at explicit dates with justified reading error. If the displayed X axis is a scheduled day, test a documented alternative in visit_shifts alongside 0. State the strongest surviving discrepancy under each assumption.
- [Rate plan](../assets/rates-example.json). Supply exact numerators and labelled source estimates with absolute extraction bounds. Hold numerators and displayed rate labels fixed. Test all denominator-group mappings consistently across periods and each declared rate multiplier. Inspect every prediction and potential exception. The interval reflects source reading uncertainty, never sampling uncertainty. A good fit identifies a compatible mapping only. Unverified counts, changing cohort definitions or an age-adjusted rate can make the simple relation inappropriate. A source key is needed to prove which column or legend is wrong.

Check a focused output with `./scripts/check /case/result --source /case/plan.json` for reconcile, or supply the original workbook, PDF or image with --source for each unique file in trace, panels or compare. With no --source the checker verifies only listed output hashes and warns. Preserve an independent copy of the original manifest. Hashes alone do not authenticate origin.
