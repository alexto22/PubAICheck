# Independent audit of reader evidence

Use this procedure for Codex reviews. Keep the computational scan, independent observations, follow-up tests and final assessments distinguishable. The reviewer owns the decisions. A command returning successfully establishes only that it ran.

## First pass

Complete two separate passes before opening any scanner output. First compare image panels, including supplementary PDFs. Record the figures and pages inspected and the gaps. Then check equations, tables and underlying measurements independently. Keep all image notes when starting the numerical pass.

Save first.txt and a private first.json before reading any alerts. Use this structure, replacing the examples with actual coverage and specific observations. An empty list means no concerns in the material examined.

```json
{"images":{"coverage":"pages and panels checked or missing","concerns":["location and observation"]},"numbers":{"coverage":"equations and tables checked or missing","concerns":[]}}
```

Keep these records unchanged. Give each concern an ID in list order starting at first-images-1 or first-numbers-1. Resolve every ID using the priority decision rules below. Copy its original text into the decision's observation field. A missing scanner match cannot explain away a concern. When several alerts describe one problem, link their decisions to the same final finding. Keep unavailable or unresolved checks visible in the working brief.

Check coverage.json for oversized inputs, page and region limits and unavailable evidence. The detailed PDF comparison is limited to separated panels on the same raster-containing page. Check cross-page pairs and vector-only plots manually. Review the complete panel worklist for shared fields even if no preview card was selected.

Before delivery run `python scripts/review_decisions.py review.json decisions.json final.json first.json` with the private files. For a missing scan use an empty JSON array for review.json and record why. Validation checks the records. Recheck the actual evidence against each claim.

1. Establish the question, permitted inputs and budget. Record the paper version and file inventory. Keep any supplied allegations, comments, prior scans, keys and model answers out of an independent session. If already seen, call it an informed review. Do not claim a fresh blind result.
2. Read the methods and legends first. Identify each central claim, supposed independent units, shared controls, expected transformations and an observation that would contradict it. Predict which panels, cells or numbers must agree and which should be independent. Use the existing pre-review and source lock for a formal review.
3. Before opening detector output, examine originals directly. For each in-scope figure, panel and visible worksheet, note its role, what was examined and an exact location. Include sheets or figures without alerts. Give each one a state of reviewed, unresolved, unreadable or deferred. Explain the last three and identify any unavailable capability. An inspected asset can have an unresolved scientific finding. A deferred asset cannot support a clean conclusion. Record coverage even if nothing is suspicious.
4. Follow at least one consequential claim backwards to its data, then trace the data forwards to its figure. Check whether the captions, conditions, sample IDs, arithmetic and uncertainty agree. For numerical work, try to disprove the reported result by a calculation independent of the supplied summary. For images, inspect originals before overlays or similarity rankings.
5. Save initial observations, counterexamples, checks performed and gaps separately before seeing automated leads. In blind work seal these notes and the later combined findings separately before unblinding. Save search parameters and negative results. If interrupted, resume from the last checked item only after verifying the input hashes. Never fill in missing inspections from another run.

For a brief direct review, use the same sequence on the requested materials. Include a compact coverage line in the answer. Use a table for large packets. For a full or deep review use the coverage utility described below. Continue the existing six stages on a cleared packet unless the requested scope excludes them.

## Images, even when no match was flagged

- Open each image at full composition, then inspect native-resolution crops. If only a compressed panel is available, preserve that limitation. If vision or decoding is unavailable, mark the affected items unreadable or deferred. Never infer that an automated absence of matches rules out editing.
- Map figure, panel, channel, condition, time, acquisition, units, orientation, stated processing and scale. Compare across figure files, supplements and available eligible versions as well as within a panel. Compare purportedly distinct conditions first. Check the expected shared features separately. Record which comparisons remain untested.
- Inspect distinctive cell arrangements, tissue branches, debris, dust, bubbles, scratches and background texture. Test local crops, reflections, rotations, stretching, translation, intensity changes, masking, pseudocolor and channel substitutions. Inspect the reported area and surrounding field. Rule out repeated overlays, tiled fields, insets, serial sections, masks, templates and common controls. Keep the original color. A contrast aid must be labeled and reproducible.
- When a patch looks similar, name both files and panels, state the coordinate convention, give both bounding boxes and transformation, and reproduce the alignment. Estimate the transform on one landmark set and check other features separately. Compare with a shifted or unrelated patch and a shared-annotation-only control. Report residual differences and the actual overlap, including what does not align. For an exact pixel claim, compare all aligned pixels. Avoid inferring the direction of copying.
- For microscopy inspect tissue boundaries, same-field channel alignment, merged versus individual channels, thresholds, saturation, denoising, deconvolution, z projections and repeated cells. For colonies and wound assays inspect edges and colony constellations across time. For blots check lane order, loading controls, membranes, exposure, edges, background discontinuities and disclosed lane removal. For flow cytometry compare event patterns inside and outside gates, parent percentages, compensation, controls and gates. Apply the assay-specific framework to any further checks. Ask which public source could resolve uncertainty without treating missing material as a violation.

## Numbers and scientific interpretation

- Preserve workbook, worksheet, ranges, order, units, displayed precision and visible formula text. Distinguish cached results, missing values, merged headers and literal replacements. Never run macros or paper code. Check the summary calculation against underlying measurements and the independent biological sample count. Check caption, graph, table and text against one another.
- Inspect subgroup boundaries, repeated motifs inside long rows or columns, headers, plate layout, reshaping, excluded observations and plausible sorting. If initial screening is silent, formulate a specific alternative from the design and use a separate local calculation. Record the rationale and limits. Never use hidden labels or optimize for known allegations.
- Test exact and transformed copies independently. Check whether one group is a subset of another using IDs first and value multiplicities second. Test signed versus absolute values, residual versus measurement when the reference is zero, normalization, shared denominators, standards, metadata and rounding. Verify the relationship on surrounding rows and retain exceptions. Matching pooled values do not prove participant identity. A formula alone cannot excuse copied inputs.
- For a generator hypothesis, state family, seed, offset, ordering, transform, search space, fitting cells and unused validation cells. Recreate the proposed stream independently, test unused values without refitting and compare competing offsets or families. Distinguish approximate fits, ranks and exact replays. Account for overlapping windows, multiple searches and declared simulations. Digit frequencies, decimal endings and similar distributions are exploratory only. Avoid accusations or misconduct probabilities.
- Before escalating, examine rounding intervals, compatible statistical tests, missingness, effect directions, repeated units, different denominators and multiple testing. Inspect the exact supporting figure and method. Where appropriate check allocation, blinding, exclusions, protocol consistency, controls, registration, figure and citation cross-references and source availability. For references verify that the cited material supports the specific claim when permitted. Keep routine reporting gaps separate from integrity findings.

## Independent numerical pass

Before opening the scan, record two short checks in first.txt. Keep the image pass intact. Use the original PDF for notation. Treat article text and converted equations as potentially incomplete.

* Equation check. Inventory numbered formulas and definitions. For recurrences and multi-term sums, trace every branch and the unconsumed part of the input. Try a small case with two independent contributions. Compare the printed result with the definition and any supplied implementation by reading the relevant lines. For probability models check boundary values and signs. Do not execute supplied code. Distinguish a printing error from an implementation error.
* Table check. Find linked columns constrained by a formula or units. Independently recompute the derived quantity for each parameter class, including special, initial and boundary rows, using stated constants, temperature, signs and unit conversions. Bound the effect of rounding inputs before calling a conflict. Check one linked prediction. Where there are no formulas, cross-check denominators, confidence limits or reported totals against tables and underlying values.

For each pass state the locations, arithmetic or counterexample, outcome and limits. Record why a check is inapplicable when necessary. Preserve these observations for reconciliation even if the scanner is silent.

## Resolve priority evidence before writing

First finish the independent pass and preserve it. Then open the current scan if available. Without both fields/fields.json and audit/audit.json, skip sheet generation, record the gap and review available material manually. Generate a private comparison sheet with `python scripts/review_focus.py READER SCAN_OUTPUT NEW_FOLDER` if one was not supplied. Use the supplied focus/review.json when present. Use the package Python environment. The sheet groups identical location pairs, prioritizes corroboration and samples distinct image methods. It also includes scale and baseline questions. The order is for inspection only. Continue checking the entire worklist and independent observations.

For **each** focus ID, look at its card if available, then locate the areas or numbers in the original. Write one short decision in decisions.json, a JSON object keyed by ID. Each value must contain status (report, explained, unresolved or unavailable), evidence (a direct check), and alternative (an explanation or missing record). For explained, cite the source or direct check that establishes the explanation. Matching conditions alone cannot establish disclosed reuse. If matching strips sit above different controls, check both control rows and report the reproducible observation with its limits. For report, also give index, the zero-based finding number in final.json when using that format. Keep unresolved questions in the private record. Do not turn them into findings to fill the list.

* Images. Check the printed conditions, both actual regions and surrounding panels. The middle row shows original crops. Use the bottom row only as a diagnostic. Check alignment against the saved mapping, detail across several separated landmarks and nearby shifts. A resize can destroy a tilted or rotated match. Distinguish a matching field from ordinary colocalization, shared controls, grids, or graphics. For mapped images compare gray_before and gray_after alongside fraction_retained. A small retained area cannot rule out overlap elsewhere. The sensitivity check removes bright neutral pixels and nearby detail, which may also remove genuine signal. If only labels or scale bars match, do not count that as field reuse. Require landmarks away from graphics. Check the legend and available source images for disclosure.
* Blots. Compare lane order and irregular edges with the closest other row. Check both strong and weak bands and the adjacent controls. For tilt-adjusted traces, check whether distinct local deviations agree. A common loading profile alone is insufficient. If a strip really recurs across labelled conditions, describe that observation and whether the controls differ. An innocent explanation can remain open. Do not claim an experiment was fabricated.
* Repeated data. Check both ranges, row and column labels, order, underlying observations and any derived summaries separately. Compare neighboring groups. Distinguish a shared reference, axis, binary code or sorting from distinctive measurements across different labels. Describe what repeats and what cannot be concluded.
* Numbers. Recalculate from the original cells. For percentages inspect the whole baseline with and without missing values or zeros. Test the denominator implied by the nonzero observations and compare individual normalization with a shared reference. Check which definition the authors state. For apparent scale changes compare the named instrument, units, ranges, supplement and confidence intervals. Require evidence beyond an unusual width or tick shape. Never infer an exact correction from appearance alone.

When a specific discrepancy is reproducible, report the two locations and the observation even if the cause is uncertain. Distinguish an unexplained observation from an accusation. Check that each reported decision can be traced to the final findings and that no other verified discrepancy vanished during editing.

## Reconcile and challenge

- After the independent pass, inspect the complete automated worklist, including informational items, skipped inputs and search limits. Record origin as independent, scanner, both or follow-up. Preserve machine output unchanged. Enter manual observations in the existing linked issue format even when no signal exists. A scanner miss and a failed reproduction require different explanations.
- Group nested windows only when source, sheet, axis, alignment, generator, offset progression and transformation agree. Keep differing conditions, unmatched tails and disagreements visible. Group images by actual shared region. Preserve all source links. Summarize the number of underlying issues separately from the number of alerts.
- For each material finding state the best benign explanation, what would refute the finding and what would refute that explanation. Actually run the distinguishing check where possible. Document contrary evidence, effects on the claim, the narrowest warranted conclusion and the record needed to settle it. If unexplained, say so. Evidence of a discrepancy does not establish intent.
- Before escalating serious claims, seek an independent challenger when authorized and available, preferably a different model family or human expert. Give a fresh reviewer only the cleared evidence and neutral question first. After the independent record is locked, disclose the proposed finding and ask for counterexamples, alternative calculations and provenance checks. Log agreement, dismissal or disagreement and reasons. Do not silently delegate, incur additional cost or send files externally. If unavailable, run a separate self-challenge, label it as such and mark external review pending. A second pass by the same model is not independent confirmation.
- Separately preserve secondary leads with their locations and possible detector blind spots. For a proposed detector fix, retain benign examples and known positives, check for losses and new alerts under the approved evaluation protocol and disclose untested coverage. Never promote an observation to a new benchmark label, change scoring, submit a report, contact an author or publish automatically.

## Coverage utility

From the skill directory use the configured Python interpreter. Keep the JSON and snapshots in the private case directory outside the reader packet.

~~~sh
python scripts/ai_review.py init /case/reader /case/review.json
python scripts/ai_review.py check /case/reader /case/review.json
python scripts/ai_review.py seal /case/reader /case/review.json
~~~

Use a cleared packet only. The utility inventories files, visible Excel worksheets in supported workbooks and PDF pages. Add panel IDs and exact locations to each item's parts list where figures are present. Each part must have the same fields as this sample entry. Use the actual observation in place of the example.

~~~json
{"location":"Figure 2b","state":"reviewed","evidence":"Compared the original red and green channels at native resolution.","limits":""}
~~~

Populate state, evidence and limits for each item and part. Record what was actually seen or why review was impossible. Record missing material in gaps. Declare whether the review was blind or informed and list any exposure. Set inventory_checked only after comparing the list with the visible contents. Seal before reading scanner results. Keep the printed digest separately. For an interrupted review, check file integrity with the check command and continue pending entries. After sealing, preserve the original snapshot and create separate follow-up notes. The tool cannot judge scientific validity, eligibility, eyesight, completeness of manually entered panels or independence.

## Specialist follow-up when relevant

- **Claims and references.** Match cited title, authors, date, version and identifier to an eligible record. Check numerical claims against the source passage, cohort, endpoint and units. Distinguish an incorrect identifier from a missing work, a real but unsupported attribution and a source you could not verify. Record the URL and location actually inspected, or mark the claim unchecked. Defer outside commentary until the planned reveal.
- **Tables and baselines.** Reconstruct feasible counts after rounding. Check totals, percentages, degrees of freedom, sums of squares and the stated test. Check paired versus independent designs, adjustments, censoring and clustering before treating disagreement as an error. Correlated covariates and matching can explain apparent balance. For digit tests, examine the recording grid, rounding, administrative codes and selection rule before interpreting a deviation. Do not treat an exploratory digit test as evidence of invention.
- **Reported comparisons.** For benchmark or machine-learning claims, check partitions, leakage, metric direction, data versions, omitted baselines and whether highlighted winners and ties follow the stated precision. Never change a benchmark, highlighting scheme or scoring rule during a review. For spectral data compare axis calibration and extraction before testing repeated residuals. For mathematical claims seek a minimal counterexample under the stated assumptions.
- **Image provenance.** Test whether lighting, export, staining, compression or shared acquisition explains a boundary. For flow plots distinguish reused gates from repeated event clouds. For a repeated control compare sample order, loading, normalization and disclosure. Check the scale at the original pixel resolution. Unusual metadata or an AI-related string alone establishes neither modification nor authorship.
- **Correction planning.** Identify the smallest change supported by the evidence, then recompute downstream conclusions if possible. Distinguish a label fix, a required reanalysis and a conclusion that cannot yet be supported. For a submission self-check, flag missing public ethics, registration, contribution or disclosure information as a documentation gap only. Do not infer a violation or demand private documents.
- **Comparison provenance.** If using other tools, log the exact revision, input scope, enabled checks, limits, raw result and verification status for each. Distinguish reading a project, using a component and actually running a tool. Keep prior benchmark scores and new reviews separate.

### Checking related experiments

Before looking at alerts, map each central claim to the panel, condition, time, readout, unit, independent sample count and source cells or image. Record unknowns explicitly. Compare within figures and across figures, including controls. Check whether captions permit reuse. For plates inspect individual well interiors with and without reflection. For microscopy inspect small overlapping regions and active channels. For spreadsheets check neighbouring rows and columns around shorter repeated runs. Challenge every match with a plausible innocent explanation. Record both locations and observable evidence. Similarity alone cannot establish intent.

For broad audits add an entry under `comparisons` for each related set in the ledger. Give it a `purpose`, a `members` list and a `pairs` list. Each member needs text fields `id`, `location`, `condition`, `time`, `readout`, `unit`, `n` and `source`. Use the file and precise region or range. Explain unavailable values. For each unordered pair include one record such as
`{"ids":["A","B"],"state":"reviewed","evidence":"A and B show distinct cell boundaries at the upper left after alignment."}`
or `{"ids":["A","C"],"state":"unresolved","limits":"Only a thumbnail of C was available."}`.
Run check before seal. The utility checks declared sets only. Reconcile them against the original inventory yourself. If the time budget expires, list skipped comparisons and disclose incomplete coverage. Never infer a clean result from a completed ledger.

For a reported priority item, include claim in its decision, copied exactly from the corresponding final finding’s issue. Verify that the claim addresses the specific discrepancy in the evidence. For instance, handle a baseline denominator and a separate plotting discrepancy independently. If one remains unresolved, give it its own honest decision. Verify the locations, evidence and claim together. A matching index or quote alone cannot establish agreement.

## Additional prepared evidence

Follow [prepared evidence checks](PREPARED.md) after locking the independent pass. Keep the additional review log separate from the standard priority decisions. Record any overlap between them.
