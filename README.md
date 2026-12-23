# PubAICheck

**Check a scientific paper against its figures, spreadsheets and published source data.** PubAICheck is a local Codex skill that points reviewers to specific cells, image regions and calculations. Each finding needs a human check against the original material and study design.

[Download v0.10.0-alpha](https://github.com/alexto22/PubpeerCheck/raw/main/releases/v0.10.0-alpha/PubAICheck-0.10.0-alpha.zip) · [SHA-256](releases/v0.10.0-alpha/SHA256SUMS.txt) · [Install](#install) · [Benchmarks](#benchmarks) · [Release notes](releases/v0.10.0-alpha/README.md)

Formerly PubpeerCheck. The repository URL and the command `$pubpeercheck` stay the same. The project is independent of PubPeer.

## What changed in v0.10

In a replay against v0.7, PubAICheck found 16 more short sequences and 28 more edited sequences in synthetic data. It eliminated 76 alerts across three groups of synthetic controls and retained every previously detected target in the scored comparison. The two versions found the same verified targets in real papers.

These cases informed development. Performance on new papers remains unknown.

## What you can check

- **Images** — Locate matching regions after cropping, rotation or reflection. Inspect shared labels and scale bars before interpreting a match.
- **Numbers** — Trace repeated values, transformed series and matches to seeded random generators back to their cells.
- **Reported results** — Recalculate statistics, inspect spreadsheet formulas and compare reported values with source data.

### A finding you can reproduce

In the [synthetic demo](#try-the-demo), line 4 of `Synthetic results.txt` reports a two-sided *t*(10) = 2.10 with *P* < 0.05. PubAICheck recalculates **P = 0.0621**. Even allowing for rounding, the range is 0.0616–0.0626. Open finding E00013 to check the calculation and the original sentence together.

## Install

Extract the ZIP and place the `pubpeercheck` folder in your Codex skills directory, usually `~/.codex/skills/`. For an upgrade, move the old folder aside first so obsolete files cannot carry over. From the new folder on macOS or Linux, run

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r scripts/requirements.txt
.venv/bin/python -m pip install reportlab
./scripts/doctor
```

On Windows, use `py -3.12 -m venv .venv`, run both pip commands with `.venv\Scripts\python.exe` and check the installation with `.venv\Scripts\python.exe -X utf8 scripts/doctor.py`. Rscript is optional for R reference streams. See [runtime and font settings](references/MAINTENANCE.md).

Restart Codex and try this prompt with a paper and its released workbook.

> Use $pubpeercheck to compare Figure 3 with the workbook. Show the exact cells and arithmetic. Check for legitimate reuse and explain which conclusions depend on these values.

### Try the demo

From the installed folder, choose a fresh output directory.

```sh
./scripts/run --demo --out ./demo-review
./scripts/check ./demo-review/scan
```

Open `demo-review/scan/worklist.html`. For a full review, keep the input files separate from the output folder. See the [review workflow](references/SCREENING.md) and [evidence checks](references/REPLAY.md).

## Benchmarks

[Download the scores](benchmarks/v0.10/Scores.csv) · [Read the methods and limitations](benchmarks/v0.10/README.md) · [Explore the 11 historical sets](benchmarks/RELEASES.md)

We scored 54 of 85 measurements across 52 categories. A dash means the score was unavailable or outside the tool’s scope. Shading includes ties, even when every tool scored zero. Compare tools only where their targets and denominators match.

### A · Real papers

The 120-paper collection includes 80 known cases, 20 previously exposed discovery cases and 20 unverified papers. A1 and A2 count distinct verified targets. A2 replays a reconstructed selection. A3 counts papers that raised an alert. Its 100% alert rate cannot establish a false-positive rate.

![Both versions detected 314 of 478 known targets and 16 of 24 discovery targets. Both flagged all 20 unverified papers.](benchmarks/v0.10/A.png)

### B · Image detection

The synthetic tests require correct localization. Both versions missed all 40 background duplications. We lacked verified locations for duplicate pairs in the real image packets.

![Image detection by transformation, with unavailable real-paper scores shown as dashes](benchmarks/v0.10/B.png)

### C · Numerical detection

Detection rose from 24/40 to 40/40 for short synthetic sequences and from 12/40 to 40/40 for edited sequences. Both versions missed all eight sample-size inflation cases. The two scored real-data rows reuse targets from A.

![Numerical tests for generated sequences, data duplication, formulas and reported statistics](benchmarks/v0.10/C.png)

### D · False alarms

Lower is better. Alerts fell from 8/8 to 0/8 for shared numerical patterns, from 8/8 to 0/8 for short coincidences and from 60/60 to 0/60 for clean workbooks. Both versions flagged one of 40 shared scale bars.

![False alarms on synthetic controls, including shared graphics and numerical coincidences](benchmarks/v0.10/D.png)

## Interpretation

An alert is a lead. Shared controls, rounding and documented reuse can explain a match. Check the evidence, report missing coverage and avoid inferring intent. A quiet scan cannot establish that a paper is error-free.

## Third-party code

The bundled components retain their MIT licences and attribution. See [PaperConan](scripts/vendor/paperconan/LICENSE), [HoneyMeta Geng](scripts/vendor/geng/LICENSE), [Academic Integrity Skill](scripts/vendor/integrity/LICENSE) and [PubBug](scripts/vendor/pubbug/LICENSE). The [maintenance notes](references/MAINTENANCE.md) identify revisions, reused materials and scope.
