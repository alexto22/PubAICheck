# PubpeerCheck v0.5.0-alpha

PubpeerCheck is a Codex skill for checking a paper against the evidence its readers can inspect. It can flag repeated measurements, numerical transformations, matches to seeded random sequences and overlapping images. It also checks printed statistics, visible formulas, curve fluctuations and model evaluation in released Python code. One local worklist connects each observation to its evidence. A reviewer checks the original figure, table or source line and the study design.

![Four synthetic PubpeerCheck examples. A recalculated P value exceeds 0.05, two panels match after a horizontal flip, two curves share all 58 changes in slope, and Python seed 123 reproduces 17 values.](docs/PubpeerCheck-features.png)

**Alpha release.** Independent benchmarks have yet to establish how often the skill misses real problems or flags harmless patterns. A match alone cannot establish fabrication or intent. This project is independent of PubPeer.

## Benchmark results

**PubpeerCheck v0.5 located 11 of 16 reported numerical relationships, including one partial match added by the extended search.** Version 0.4 located one on the same files. We kept the reference descriptions separate until we saved and hashed the search results.

| Final blind comparison | Workbooks matched | Recovery | Median time per workbook |
|---|---:|---:|---:|
| v0.4 main scan | 1/16 | 6.3% | 12 s |
| v0.5 main scan | 10/16 | 62.5% | 17 s |
| **v0.5 with both additional checks** | **11/16** | **68.8%** | **31 s** |

The final 16 workbooks came from [Blacklight’s public list](https://blacklight.science/posts/papers-report-rng-data/). Each counted once when the search located the reported series and generator family. A match can cover part of a series and can have a legitimate explanation. This selected sample cannot establish how often the skill detects fabrication in general.

**11 benchmark sets covered 2,782 cases** across 58 published workbooks, 1,924 synthetic numerical cases and 800 synthetic image pairs. Some cases share seeds or images. The 27 software test suites are counted separately.

[All 24 original measures and six comparison rows](assets/benchmarks/matrix-v0.5.csv) · [Scoring rules and limitations](BENCHMARKS.md) · [Original scores](benchmarks/scores-v0.5.csv)

### 1. Published workbooks

![Five trials on 58 workbooks. Only the final blind trial used the full v0.5 workflow.](assets/benchmarks/workbooks.png)

### 2. Detection capabilities

![Version 0.5 recovered 405 of 405 intact sequences and 93 of 100 transformed crops on fresh fields. Both versions missed all 27 interrupted sequences.](assets/benchmarks/recovery.png)

### 3. Control alerts

![The two versions produced the same control counts, including alerts on 155 of 160 unrelated pairs with shared graphics.](assets/benchmarks/controls.png)

**Shared graphics remain a frequent source of false alerts.** The revised skill warned on all 78 of these alignments. Inspect image content away from labels, axes and scale bars before drawing a conclusion.

### 4. Competitive benchmarks

![On the same 405 synthetic targets, v0.5 recovered 405, v0.4 recovered 167, PubBug recovered 200 and the Metascience ordered matcher recovered 389.](assets/benchmarks/external.png)

These [component tests](BENCHMARKS.md#competitive-benchmarks) reuse synthetic cases from sets 06 and 08. The tools used different search budgets. Neither external tool participated in the blind workbook trials.

## Choose the evidence

1. Collect the article, figures, corrections, supplements and publicly released source data. Record the version and URL in a copy of [the access log](assets/access.csv). Use a separate folder for each paper.
2. Exclude private drafts, lab records and native Prism projects. No GraphPad software or project files are needed. Check availability yourself. The scanner cannot tell whether a spreadsheet came from a public repository or a private drive.
3. For a simulated review, isolate only the packet a reader would receive and label it as simulated throughout. If a source is missing, report which comparison remains untested.

All modes use reader-accessible evidence. Deep mode runs additional checks on publicly released data.

## First review with Codex

Install the folder containing SKILL.md as `pubpeercheck` in your Codex skills directory and set up the Python environment below. Try this prompt with a paper and its source data.

> Use $pubpeercheck to compare Figure 3 with the released workbook. Show the exact cells and arithmetic, check for legitimate reuse and explain which conclusion depends on the values. Put each material issue on its own PDF page.

## Local setup

From the skill directory, use Python 3.12. Rscript is optional for R reference streams. The launchers use the Python environment in `.venv` by default.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r scripts/requirements.txt
.venv/bin/python -m pip install reportlab
./scripts/doctor
```

Run `./scripts/doctor --tests` for the synthetic suites. See [maintenance](references/MAINTENANCE.md) for report fonts and runtime options.

## Try the local worklist

```sh
./scripts/run --demo --out /case/demo
./scripts/check /case/demo/scan
```

Open `/case/demo/scan/worklist.html`. In this synthetic example, two curves move in opposite directions but share the same short fluctuations. Compare the traces and their second differences. Check the stated P value against the printed t statistic. Inspect a spreadsheet expression and a training split without running the study code. All these checks run in one Python installation.

## Run a scan

Replace the example paths below with your own. Keep research inputs and review outputs outside this repository. Choose a new output directory for every run.

```sh
./scripts/run /case/reader/article.pdf /case/reader/source.xlsx --mode full --out /case/scan
./scripts/check /case/scan --init-issues /case/issues.json
```

For a broad numerical review, run both additional checks before opening external commentary. The first checks matrix order and longer sequences. The second checks grouped values, rounding and transformed patterns. Both use the original scan.

~~~sh
./scripts/sweep /case/scan --out /case/extended
./scripts/check /case/extended
./scripts/patterns /case/scan --out /case/patterns
./scripts/check /case/patterns
~~~

The [discovery guide](references/DISCOVERY.md) explains how to record claims before scanning, verify a candidate against source cells, check alternative explanations and map groups to figures.

Use the [review workflow](references/REVIEW.md) to inspect each lead and record decisions. Keep unreviewed alerts separate from confirmed observations.

Open `worklist.html` inside the scan folder. Compare each candidate with the original material. Check shared controls, rounding, normalization and units before drawing conclusions. The [skill instructions](SKILL.md), [methods](references/METHODS.md), [decision guide](references/DECISIONS.md) and [PDF guide](references/SLIDES.md) explain the remaining steps.

## Review a collection

```sh
./scripts/run --library /case/library.bib /case/zotero.json --out /case/records
./scripts/check /case/records --source /case/library.bib --source /case/zotero.json
```

Review the roster in `/case/records/index.html`. Keep unavailable studies visible. Scans and import are offline by default. For verified public identifiers only, `--lookup` enables publication metadata and notices. With it, `--fetch-open` can save matching article XML in library mode, and `--references N` can check up to N distinct cited DOIs. The lookup sends identifiers to bibliographic services. Files stay local. Check eligibility and the publisher before starting a batch.

See [integrated checks and limits](references/SCREENING.md) for the exact workflow, [focused replay](references/REPLAY.md) for verification and [development comparisons](benchmarks/README.md) for test design and limitations. Neither the optional external comparison nor Node is needed to run the skill.

## Third-party code

The bundled components retain their MIT licences and attribution. See [PaperConan](scripts/vendor/paperconan/LICENSE), [HoneyMeta Geng](scripts/vendor/geng/LICENSE), [Academic Integrity Skill](scripts/vendor/integrity/LICENSE) and [PubBug](scripts/vendor/pubbug/LICENSE). The [maintenance notes](references/MAINTENANCE.md) identify revisions, reused materials and scope.
