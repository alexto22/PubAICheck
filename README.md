# PubpeerCheck v0.3.1-alpha

PubpeerCheck is a Codex skill for checking a paper against the evidence its readers can inspect. It can flag repeated measurements, numerical transformations, matches to seeded random sequences and overlapping images. A reviewer checks each lead against the study design and the original figure or table.

![PubpeerCheck detects three patterns in synthetic data. All 12 treated values equal the controls multiplied by 2.5, two images match after a horizontal flip, and Python seed 123 reproduces all 17 values.](docs/PubpeerCheck-features.png)

**Alpha release.** Independent benchmarks have yet to establish how often the skill misses real problems or flags harmless patterns. A match alone cannot establish fabrication or intent. This project is independent of PubPeer.

## Choose the evidence

1. Collect the article, figures, corrections, supplements and publicly released source data. Record the version and URL in a copy of [the access log](assets/access.csv). Use a separate folder for each paper.
2. Exclude private drafts, lab records and native Prism projects. No GraphPad software or project files are needed. Check availability yourself. The scanner cannot tell whether a spreadsheet came from a public repository or a private drive.
3. For a simulated review, isolate only the packet a reader would receive and label it as simulated throughout. If a source is missing, report which comparison remains untested.

All modes follow these rules. Deep mode adds checks on publicly released data. The previous internal mode has been removed. Recheck any earlier internal findings from eligible sources in a new scan.

## First review with Codex

Install the folder containing SKILL.md as `pubpeercheck` in your Codex skills directory and set up the Python environment below. Try this prompt with a paper and its source data.

> Use $pubpeercheck to compare Figure 3 with the released workbook. Show the exact cells and arithmetic, check for legitimate reuse and explain which conclusion depends on the values. Put each material issue on its own PDF page.

## Local setup

From the skill directory, use Python 3.12. Rscript is optional for R reference streams. Keep the environment variables in the shell running the tools.

```sh
python3.12 -m venv .venv
export FORENSICS_PYTHON="$PWD/.venv/bin/python"
"$FORENSICS_PYTHON" -m pip install -r scripts/requirements.txt
"$FORENSICS_PYTHON" -m pip install reportlab
export FORENSICS_REPORT_PYTHON="$FORENSICS_PYTHON"
./scripts/doctor
```

Run `./scripts/doctor --tests` for the synthetic suites. See [maintenance](references/MAINTENANCE.md) for report fonts and runtime options.

## Run a scan

Replace the example paths below with your own. Keep research inputs and review outputs outside this repository. Choose a new output directory for every run.

```sh
./scripts/run /case/reader/article.pdf /case/reader/source.xlsx --mode full --out /case/scan
./scripts/check /case/scan --init-issues /case/issues.json
```

Use the [review workflow](references/REVIEW.md) to inspect each lead and record decisions. Keep unreviewed alerts separate from confirmed observations.

Open `worklist.html` inside the scan folder. Compare each candidate with the original material. Check shared controls, rounding, normalization and units before drawing conclusions. The [skill instructions](SKILL.md), [methods](references/METHODS.md), [decision guide](references/DECISIONS.md) and [PDF guide](references/SLIDES.md) explain the remaining steps.

## Third-party code

The bundled components retain their MIT licences and attribution. See [PaperConan](scripts/vendor/paperconan/LICENSE), [HoneyMeta Geng](scripts/vendor/geng/LICENSE) and [Academic Integrity Skill](scripts/vendor/integrity/LICENSE).
