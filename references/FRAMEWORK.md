# Scientific forensics framework · version 2.0

## Default to reader access

For every scope, including deep checks, use only the article, visible figures and legends, released supplements, source data, corrections and repositories accessible to an ordinary reader. Record the public link and version for each source. A promise to supply data on request does not give access. When no public release is verified, use only a clearly identified reader-equivalent packet and label the exercise a simulation. Never scan an entire project directory by default.

Exclude Prism projects, private instrument exports, revision history, earlier workbooks, reviewer correspondence, hidden draft material and internal logs. Do not use an earlier private investigation to supply a cause, interpretation or comparison. Reproduce observations afresh from eligible files alone. Give a reader the panel, sheet, cell addresses, arithmetic and limits. If the necessary information is unavailable, say what cannot be tested. List records that could answer an open question separately from evidence used.

Only an explicit request for an internal audit enables private evidence. Keep internal work and outputs separate. The run command rejects Prism inputs by default. Its --internal flag is reserved for expressly authorized internal work. Other files require a manual check of access and contents before selection. Never infer permission from a local path or from the word deep.

## Scope boundary for every audit

Investigate possible creation, alteration, reuse, substitution or misrepresentation of data. Do not run routine peer-review checks for unclear methods, missing statistical details, choice of test, multiple-comparison procedures, significance stars or P values reconstructed from assumed models. Omit these entirely from forensic worklists, findings, coverage gaps, slides and appendices. If specifically requested, handle methods review separately with nature-statistics.

Keep checks tied to observable records. Examples include incompatible sample counts or dates, a survival curve that conflicts with its event rows, identical measurements presented as independent, or a plotted value that differs from the corresponding source. Confirm the cohort, units and definitions or state the dependency explicitly. A discrepancy that arises only because a reviewer guessed a test or adjustment is out of scope. Statistical tools may still assess measurement patterns, duplication or the impact of an independently supported data discrepancy. Never equate a discrepancy with intent.

## Decide what would contradict the claim

Separate four questions. Did files or measurements share a source? Did the paper present them as independent? Is the reuse disclosed and justified? Would it change an estimate, uncertainty, interpretation or central conclusion? A copied object establishes only the first question. Fabrication, falsification, selective reporting and honest error are different possibilities. Leave intent unresolved.

For each central claim, trace **claim → figure and legend → graph or image → analysis and parameters → individual measurement → sample or acquisition record**. Map control reuse, batches, pairing, biological units and subsampling. Record file versions, source links and checksums. Where relevant record cell line, donor, species, tissue, condition, time, endpoint and denominator. Separate biological and technical replication. Record exclusions, missing points and repeated measures. A paper under review is an object of investigation. Follow applicable journal filters and exceptions. Report blocked comparisons explicitly.

## Choose scope

| Scope | Evidence to seek | Minimum output |
|---|---|---|
| Quick | Named panels, paper text or supplied data. Target high-value comparisons first. | Exact locations, signal, benign explanation, limits |
| Full | Main work, supplements, source data, corrections, relevant public discussions and available protocols. Cover all applicable layers. | Coverage, grouped evidence, alternative explanations, consequence, disposition |
| Deep | Full scope plus public acquisition files, released identifiers, public code and independent reanalysis. Depth never expands access | Claim-to-source reconciliation, reproducible calculations, unresolved gaps |

For an unpublished submission, isolate a simulated reader packet locally and disclose the assumed access. Do not infer authors, search by private file content or demand a DOI. For public studies, match DOI, title, version, authors, file labels and identifiers. Prefer the publisher, institutional records, trial registry and original repository. Verify corrections and responses. Treat comments as leads. Access absence is a limit. Use only eligible papers as supporting evidence. Keep a query and access record for broad searches.

## Twelve layers

Each row specifies the automatic starting point and the checks the investigator must consider. Mark each applicable check **run**, **partial**, **untested** or **not applicable** with reason, eligible count and comparison universe. Do not convert suggestions in the right column into claims that a script ran them.

| Layer | Local starting point | Independent confirmation and exclusions |
|---|---|---|
| 1. Generated numbers | Ordered contiguous NumPy, Python and optional R streams with affine fit and out-of-fit continuation where available | Replay with the exact version, ordering and units. Check stated simulation, example data, imputation, jitter, augmentation, synthetic controls, randomization and bootstrap. Distinguish plotted x jitter from measured y. Compare acquisition export. Never use normality as proof. |
| 2. Numerical reuse | PaperConan tables, repeated blocks, same-order vectors, rows, columns, ratios, shifts, decimal tails, dispersed repeats and exact reordered vectors | Compare across sheets, files, conditions and publications. Test complements, differences taking few values, partial reuse, rank, residual, reverse, affine and normalized relationships. Exclude units, sorted axes, plate standards, shared controls, common denominators, derived endpoints, paired values and spreadsheet links. |
| 3. Statistical structure | Digit and rounding screens, structured tables | Assess heaping, missing digits, excess precision, variance, covariance, repeated residuals, autocorrelation, implausible regularity, baseline balance and missingness under an assay-specific null. Model sample size, nesting, pairing, censoring, technical precision, batch effects and multiplicity. Avoid Benford for bounded, normalized, small or constructed samples. |
| 4. Data consistency | Counts, discrete means and percentages | Reconcile individual values, risk sets, denominators, participant totals, timing and exclusions. Confirm scale and rounding before calling an arithmetic contradiction. |
| 5. Image reuse | File hashes, normalized planes, local feature and affine registration within and across images | Check partial crops, arbitrary rotations, flips, anisotropic scale, translation, shear, colour reassignment and repeated panels. Confirm original distinctive structures and noise at high resolution. Rule out labels, scale bars, same field across channels, insets, serial sections, repeated controls, adjacent tiles and earlier versions. |
| 6. Local editing | Self-registration, optional lane and vertical-boundary cues, file metadata | Trace clone, removal, seams, local masking, clipping, background, channel merges, resolution, scale bars, lane order and selective contrast against raw pixels. Check all relevant Z, time and channel planes. Processing history and compression can mimic boundaries. |
| 7. Synthetic images | Inventory and acquisition context only | Examine source stacks, sensor behaviour, optics, anatomy, repeated morphology and generator disclosures. Avoid unreliable AI scores as proof. Record untested when there is no acquisition comparison. |
| 8. Graphs | PDF paths, rendered pages, published tables and released source spreadsheets | Reconcile points, denominators, error bars with documented definitions and exclusions. Inspect boxplots, survival steps, dose curves, spectra, embeddings and heatmaps. Verify axes, scales, clipping, limits and transposition. Quantify digitization uncertainty. Identical plot templates are routine. |
| 9. Digital provenance | SHA-256 before/after, archive members, spreadsheet formulas and hidden regions, TIFF and FCS metadata | Trace cached values, overwritten formulas, history, macros, sample IDs, acquisition dates, software and run order. Verify against instrument exports or authorized historical copies. Renaming, conversion, time zones and restoration affect metadata. |
| 10. Biological plausibility | FCS event identity, FASTQ sample overlap and sparse counts in deep mode | Reconcile cells, wells, organs, animals and donors. Check cell line identity, assay limits, reagent specificity, matched controls, acquisition and experimental timelines. Biological surprise alone is weak evidence. |
| 11. Cross-publication evidence | Compare explicitly grouped sources together, then rerun within each study | Verify cohorts, registry, accessions, licence, prior disclosures, reused figures, sample identity, text and citation claims. Check versions, preprints, translated copies, corrections and shared consortia. Never use coauthorship or affiliation alone as evidence. |
| 12. Reproducibility | Machine log, raw pointers, comparison records and decision ledger | Trace every central result to acquisition. Reconstruct data-to-figure conflicts using documented endpoints, censoring, cutoffs and units. Compare protocol, ethics, consent scope, eligibility, registration dates, primary endpoints, data/code availability, author contributions and competing interests when relevant. Separate unavailable records from contradictory ones. |

## Assay-specific review

- **Microscopy, organoids, histology and spatial** — distinguish tissue section, specimen, region, field, time and channel. Verify objective, pixel calibration, overlap, mask, denominator, cutoffs, per-sample aggregation and registration. Match molecular coordinates to tissue. Preserve original colours. For positive-area analysis follow project mask and cutoff approval rules.
- **Blots, gels and colonies** — compare uncropped exposures and ladders, lane order, controls, split marks, common membranes, background features and independent runs. Distinguish staining of the same membrane from independent experiments.
- **Flow** — compare FCS channels, event tuples, sample and compensation metadata, transformations, parent gates and percentages. Reopen the original workspace with FlowJo if required. Verify denominator, gate hierarchy, exclusions and gate boundaries. A shared event subset may be an intentional export.
- **Plate assays** — trace well map, sample IDs, raw curves or absorbance, standards, dilution, blanks, normalization, Ct conversions and technical repeats. Recompute per biological unit.
- **Sequencing, proteomics and spatial** — verify sample identity, lane splitting, shared sequencing libraries, reference build, feature order, barcode whitelist, read and spectrum provenance, normalization, imputation, batch correction and raw counts. Identical barcodes alone establish nothing. Restrict patient-level identifiers to authorized local use.
- **Clinical and animal studies** — reconcile randomization, visits, attrition, overlapping cohorts, exposure dates, adverse events, registry changes, survival risk sets, censoring, welfare and ethical approval. Do not infer duplication from low-resolution demographics alone.

## Adjudication

Follow [linked review](REVIEW.md) for every substantive finding. A review status describes the observation. Record cause, evidence of invention, evidence of misrepresentation, impact and any official finding separately. Keep unresolved cases distinct from demonstrated errors.

1. Assign a stable case ID and preserve raw evidence IDs. Count independent underlying issues rather than detector hits. Freeze scope and save settings before rechecking. Log additional searches as exploratory.
2. Recreate the finding from source cells, pixels, event rows or instrument records independently of the first detector. Check transcription and data lineage. Record search multiplicity. For statistical evidence of data reuse or generation, specify the null, dependence, eligible universe and correction. A match coefficient or tolerance is not a P value.
3. Make the strongest case for a legitimate explanation. Test it against legends, alternate versions, original files and methods. Seek contradictory evidence. Where feasible compare known independent and known shared controls from the same modality. Distinguish the relationship from the claim it allegedly contradicts.
4. Assign **explained**, **informational**, **unresolved**, **strong unexplained relationship** or **verified inconsistency**. Keep **untested** for coverage. Use the last category only for a reproducible contradiction under confirmed assumptions. Keep impact separate, e.g. presentational, affects uncertainty, changes result, central conclusion at risk, or unknown. A verified inconsistency still does not establish intent.
5. Specify a proportionate remedy. Examples include correcting a label, disclosing shared controls, revisiting n, restoring a missing panel, reconciling a graph with its source or obtaining the original export. Preserve both original and corrected results. Do not silently repair data.

Use [methods and limitations](METHODS.md) for exact implementation. See [ORI definitions](https://ori.hhs.gov/definition-research-misconduct), [STM image-integrity guidance](https://stm-assoc.org/what-we-do/strategic-areas/research-integrity/image-integrity/), [Nature image standards](https://www.nature.com/nature/editorial-policies/image-integrity), [INSPECT tools](https://crsuzh.pages.uzh.ch/inspect/Resources/tools_list.html) and [Blacklight's original technical account](https://blacklight.science/posts/papers-report-rng-data/) for context. Verify current policies when relying on them.
