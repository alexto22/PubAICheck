# One run keeps measurements, reporting and model checks separate

Start with the result cited by the paper. Locate the source and decide which measurements should be independent. Run from the skill root and choose a new output folder. All scans, including the synthetic demonstration, work without internet access. No PubBug installation or service is needed.

For a blind check, follow the [two-stage review](DISCOVERY.md) first. Store the neutral claim list and the public access record outside the input packet. Use the same input set for the review lock and scan.

## Start with an example or a reader packet

```sh
./scripts/run --demo --out /case/demo
./scripts/check /case/demo/scan
./scripts/run /case/reader/article.pdf /case/reader/released.xlsx --out /case/scan
./scripts/check /case/scan --init-issues /case/issues.json
```

Open `scan/worklist.html`. Search by cell range, source, label or evidence ID. Press Enter to open the first match, including a nested observation. Click an evidence link to revisit the same ID in the same run. The page keeps its filters in memory. Record decisions in a separate [linked review](REVIEW.md).

- **Review groups** collect overlapping observations for navigation. A repeated sequence and a curve check on those exact ranges may share one entry. Each underlying observation retains its ID. Similar tests on different source cells can still refer to one scientific issue. Decide that by checking the study.
- **Coverage, context and limits** shows what ran, alternative explanations, incomplete checks and eligible comparison counts. Search results apply to review groups. Expand the coverage section separately for withheld cases. No eligible comparisons means no test.
- **Calculations** opens `screening.json`. It retains formula tokens and locations, statistical assumptions and excerpts, profile comparisons, code traces and requested metadata. `audit.json` records input hashes, coverage, versions and all observations. `queue.json` maps the groups. `scripts/check` verifies their relationships and the file digests. Hashes support local consistency checks. They cannot certify the identity of the publisher or validate an interpretation.
- Keep the original scan and source paths intact. Never post, contact authors, or share a scan without separate authorization. Outputs may contain local paths, extracted text, identifiers or images.

## Import a public bibliography without uploading the library

```sh
./scripts/run --library /case/papers.bib /case/zotero.json --out /case/roster
./scripts/check /case/roster --source /case/papers.bib --source /case/zotero.json
```

Supply literal DOIs, PubMed IDs, PMC IDs, arXiv identifiers or supported exports. Use one identifier per line for plain text lists. Label numeric identifiers as PMID to avoid confusion with local keys. Literal BibTeX, Zotero and CSL JSON, RIS and delimited tables are supported. The reader retains unresolved entries and conflicts. It never searches by title, expands BibTeX macros or scans attachment paths. Review parsed titles and IDs against the source export. Check the original order, especially when the same article appears in several exports. Online alias resolution can merge a DOI, PMID and PMCID. An article and a separate correction remain distinct records.

**Online options require verified public identifiers.** Use them only when the task permits external retrieval. The service requests contain identifiers and standard request metadata. Local manuscripts, code, paths and library files stay on the computer. Lookup can disclose which identifiers were requested.

```sh
./scripts/run /case/reader/source.xlsx --publication PUBLIC_DOI --lookup --out /case/scan
./scripts/run --library PUBLIC_DOI --lookup --fetch-open --references 20 --out /case/records
./scripts/check /case/records
```

- `--publication` records one ID on a single scan. Without `--lookup` the status remains unchecked. Conflicting identifiers in an input JATS article withhold publication notices. A spreadsheet, PDF or other file still needs independent study linkage.
- `--lookup` consults the [PMC ID converter](https://pmc.ncbi.nlm.nih.gov/tools/id-converter-api/), Europe PMC where needed, [Crossref](https://www.crossref.org/documentation/retrieve-metadata/retraction-watch/) and the arXiv API for supported inputs. Inspect the source, date and direction of every relationship. An `updated-by` notice concerns the target. An `update-to` relationship can identify the target itself as a notice for a different work. A missing link does not exclude a correction, expression of concern or retraction.
- `--references N` checks up to N distinct cited DOIs from public Crossref records across the run, in deposited order. N defaults to 0 and can be at most 100. Counts distinguish deposited entries, distinct resolvable DOI strings, attempts and successful checks. Entries without a DOI, failed lookups and the rest of a capped list remain unverified. The numbers refer to Crossref order. Read the actual citation, compare dates and check what it supports. A citation to a retracted work alone proves nothing about the citing result.
- `--fetch-open` requests full-text journal XML through [PMC OAI](https://pmc.ncbi.nlm.nih.gov/tools/oai/) with Europe PMC as fallback. Check study identity and licence before using it. The run preserves the OAI response when it extracts the article from an envelope. It never follows arbitrary links from articles. A free abstract does not guarantee access to full text, figures or source data.
- Limits are 10 MB per export, 500 entries offline, 100 entries online, 5 MB per metadata response and 20 MB per article response. Only fixed service endpoints are allowed. Review requests, errors and retrieval hashes in `library.json`. Use the publisher or trusted repository directly to resolve incomplete coverage.

Open `records/index.html`. Verify each entry against the publisher and access log, including journal eligibility. Preserve the sealed `plan.json`. If needed, make a working copy alongside it and add the verified supplements or remove ineligible files while retaining unavailable records and reasons. Never follow an arbitrary file link or run downloaded study code. For public GitHub or Drive files, verify the release and use available connectors to save only the named, released files. Record the commit or version. Keep a separate alias for each distinct source.

```sh
./scripts/batch /case/records/plan.json --out /case/batch --jobs 2
```

The library step creates an inventory. The batch step scans only the selected local files and retains metadata-only cases. See [collection review](METHODS.md).

## Verify the printed statement before interpreting a mismatch

Body-text coverage includes selectable PDF text within the page budget, ordinary Word paragraphs and tables, JATS abstracts and body, and plain UTF-8 text, Markdown and literal TeX. The scanner never compiles TeX or applies OCR. Review scanned pages, mathematical markup, nested tables, headers, footnotes, charts, split lines, page breaks and column order manually. A record points into extracted text. The printed page governs the final decision.

Simple single-header tables may supply a statistic, its degrees of freedom and P on one row. The first eight rows are checked for a unique header. CSV, TSV, JATS, DOCX and visible XLSX/XLSM sheets are supported. Excel uses stored values, General or simple fixed-decimal formats and available caches. Confirm the original formatting, formula results and adjustment labels. Reconstructed statements list the contributing cells or columns. No pairing across rows. The text budget is two million characters and 2,000 records per run.

| Observation | How to check it |
|---|---|
| Test statistic with P | Use the printed t, z, F, χ² or Pearson r, its df, the inequality and stated tail. For an unknown direction, check all plausible tails. A compatible alternative withholds the lead. Check multiplicity and the prespecified threshold. A reversal at 0.05 is conditional. |
| Partial η² | Verify a univariate F test and both df. Compare with F × df1 / (F × df1 + df2). Exclude generalized measures and unverified model variants. |
| Ratio and interval | Check log symmetry only for an explicit log-Wald interval. The geometric mean of its endpoints should match the estimate after rounding. Other constructions can be asymmetric. |
| Classification metrics | For one binary confusion matrix, accuracy lies between sensitivity and specificity. F1 is the harmonic mean of precision and recall. Without evidence for a common matrix, only an upper bound is screened for F1. Check cohort, fold and weighting definitions. |
| Counts, percentages and means | Preserve printed precision. Percentages allow nearest rounding or truncation. Check missing respondents and smaller possible denominators. An integer-mean lead requires an explicit integer scale and one unweighted measurement per unit. Verify weights, imputation and multi-item composites. |
| Literal products | Verify units, signs, exponents and whether the integers really were exact. |
| Two-arm baseline summaries | An exploratory check requires a local randomization statement, two fixed arms of at least 15 each, SD and six or more eligible pairs. Inspect Welch P values and their rounding ranges. Review only if the entire mean range lies below 0.22 or above 0.78. These are descriptive triage settings. Correlated outcomes, blocking or matching invalidate a naive combined test. |

Synthetic example — a two-sided t(10) of 2.10 gives P about 0.0621. A displayed P < 0.05 differs even after allowing for the printed precision. An upper-tailed comparison gives about 0.031. Check the method before making any claim. Use [focused reconciliation](REPLAY.md#check-reported-statistics-separately-from-fabrication-findings) to document an independent replay.

The screening categories are `review`, `compatible`, `context`, `unchecked` and `descriptive`. Only `review` enters a review group. Context passages can point to shared controls, corrections, simulation, weighting and reused panels. The wording cues in the coverage section are literal matches only. Verify quotations and unusual terms. Never infer authorship, generated text or intent. Context and wording lists are capped at 250 and 100 snippets respectively.

## Trace the displayed numbers to their source

**Formulas.** The scanner reads saved worksheet XML without recalculating cells, following links or executing macros. It expands supported shared formulas and records the master address. Look for random draws, additive offsets, scale factors next to summary functions and a literal between two formulas that translate to the same expected expression. The last pattern does not establish an editing history. Ordinary decimal powers are context. CSV and TSV expressions are strings. Review hidden-region omissions, cache gaps, calibration, legitimate resampling and whether the displayed result depended on the cell. Matching cache warnings from two readers count once. Both underlying coverage records remain available. Formula coverage is bounded by 50,000 expressions, about four million characters, 8,192 characters per expression and 3,000 retained records.

**Repeated ranges.** The workbook comparison uses eligible equal-length numeric runs by orientation, at least six observations and four distinct values among the first 60, excluding regular grids. Exact equality refers to the parsed numeric representation. The local denominator for a repeated block uses eligible windows of its length at the same position in the same sheet and orientation. Repeated fragments can be as short as five. Neither count measures the probability of obtaining a match after searching. Inspect the listed ranges and shared references.

**Curves.** Confirm axes, units and series identity before reviewing a correlation. The scanner uses labelled contiguous axes, or an anonymous regular axis within its own block. It compares like axis labels within a file. It excludes runs crossing known hidden regions. A monotonic decreasing axis is reversed with its response. A common uniform grid uses its observed points whenever possible. Otherwise, the comparison uses linear interpolation within the overlap and the smaller observed point count. It requires 12 original points per series in the overlap and rejects large interpolation gaps over four median steps.

- Inspect levels, first differences and second differences, the fitted relationship, both one-point shifts, and the median absolute correlation of other pairs. Second differences cancel linear trends and can retain shared peaks or background subtraction. Compare the direct level fit with the separate reconstruction B ≈ aA + bx + c. The second fit estimates the multiplier and step offset on first differences and recovers the mean level offset using the common axis. Both residuals use all fitted observations. Neither is an independent prediction. When exact axis and measurement profiles repeat, an additional sibling count collapses those copies. The original all-pair denominator remains visible and governs triage.
- Automatic review requires at least 20 aligned points, absolute second-difference correlation at least 0.90, at least four sign changes and at least 15% of the difference count in each series. The absolute correlation must exceed both shifts by at least 0.08 and, when two or more comparison pairs are available, exceed their median by at least 0.08. These are review settings. The [focused trace](REPLAY.md#compare-fluctuations-across-curves-on-a-shared-axis) returns every selected pair without these filters.
- The automatic scan considers up to 1,200 curves, 600,000 points, 5,000 pairs, 2.5 million paired points and 100 new review items. Candidate previews cover at most 500 aligned points. Inspect skipped comparisons, incomplete sibling groups and the raw, unresampled observations before interpreting any pattern.

## Check model evaluation without running study code

For released Python and Python notebooks, the scanner parses statements and traces simple assignments within a scope. It looks for resampling, fitted preprocessing or supervised selection feeding a split, a training metric, and a held-out partition used for validation. Inspect both linked statements and any separate held-out evaluation that the parser can trace to the same fit. A training diagnostic or an explicitly designated validation set can be appropriate. Verify the actual independent patients or samples, the final test set and the estimate cited by the paper.

Only code cells are parsed. Outputs and Markdown are ignored. Document order can differ from execution order. Branches, notebook extensions, unrecognized packages, indirect calls, dynamic code and complex pipelines need manual inspection. Skipped code breaks the trace. The limits include 8 MB per file, 1,000 cells per notebook, 600,000 characters and 15,000 lines per section, two million characters total and 500 traces. No study module is imported and no study code runs.
