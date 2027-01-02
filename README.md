# PubAICheck

PubAICheck is a Codex skill that combines **computational detection and AI auditing** to check scientific papers against their figures and published source data.

- **For a large collection**, run the computational checks alone. Use the flagged cells, image regions and statistical discrepancies to decide which papers warrant a closer look.
- **For one paper**, use both. Codex reviews the original material independently, then compares its observations with the scan. For example, the software can show that two panels share an image. The AI review checks whether the authors described a shared control.

[Download v0.27.2-beta](https://github.com/alexto22/PubAICheck/releases/download/v0.27.2-beta/PubAICheck-0.27.2-beta.zip) · [Install and try it](#install-and-try-it) · [Methods](#how-pubaicheck-finds-hidden-patterns) · [Benchmarks](#benchmarks) · [Limitations](#limitations)

## Release highlights

- **v0.27.2 beta** — Reports put the concern in the headline, show where to check it and give longer PDF titles two lines.
- **v0.27.1 beta** — Adds blot, well and chart comparisons, flags axes with too few ticks and saves other findings when article text is unreadable.
- **v0.26 beta** — Combines independent AI review with checks for reused figures, conflicting sample sizes, unit conversions and graph scales.
- **v0.22** — Adds a separate check of equations and tables and gives reviewers paired image regions and numerical comparisons to verify.
- **v0.18** — Checks for reused gel lanes and small image regions, and compares reported percentages with counts in article tables.
- **v0.16** — Added checks for repeated Western blot strips, including short rows and rows that share a frame.
- **v0.15** — Reduced repetitive alerts by grouping related findings and recognizing routine spreadsheet patterns.
- **v0.14** — Redesigned PDF reports with plain-language explanations and annotated evidence.
- **v0.13** — Improved detection of partial image overlaps and manipulated numerical sequences.
- **v0.10.1** — Renamed the project and Codex skill to PubAICheck.
- **v0.10** — Improved random-number detection and reduced false alarms.
- **v0.7** — Expanded screening to six stages, covering additional numerical and image checks.
- **v0.5** — Introduced deeper searches for artificially generated numerical data.
- **v0.4** — Integrated spreadsheet, image and statistical checks into one workflow.
- **v0.3** — Introduced computational screening and AI-assisted scientific auditing.

## What a report looks like

[**View the example report (PDF, 2 pages)**](docs/PubAICheck-example.pdf)

We highlighted overlapping regions in two retracted papers and placed the images side by side. The overlaps are consistent with the concerns described in the retraction notices. Neither notice identifies the exact pair we marked. The images alone cannot establish intent.

**Synthetic example from a spreadsheet**

> Both rows start with 3817. The next two readings differ. The file has no sample IDs, so we can’t tell whether the groups share a reference.

The report shows the comparison and where to check it. The working brief keeps the follow-up steps. [How to write a finding](references/SHORT-REPORTS.md) · [Release notes](releases/v0.27.2-beta/README.md)

## How we built it

(The only human written notes) I have no idea what codex does. "Swarm persistent" is how I built it. When we benchmark it, we turned off the codex Audit and only rely on computational algorithm that codex developed. Obviously, it missed a lot of known issues in retraction/correction notice. But when we turned on the codex Astra medium, it still missed a lot of issues (only 2/8 is recovered?). Will keep "swarm persistent. Figure it out" as a long term project (after my token reset)

PubAICheck draws on [open-source tools and review practices](#credits) from the research integrity community. Codex wrote the software and ran the tests under a researcher’s direction. Much of the weekly token budget went into investigating individual misses and false alarms, then testing whether a change helped on other papers.

## How PubAICheck finds hidden patterns

Many of the reference errors involve random-number generators (RNGs). PubAICheck combines several searches for patterns that survive changes to spreadsheet values.

| Method | What it lets us find |
| --- | --- |
| **Generator coverage** | The [PubBug scanner](https://github.com/dnncha/pubbug/blob/d3794ba9145d27d4a5f65c9d13db6306aff1401d/src/lib/forensics/supplement.ts) we tested checks NumPy’s legacy normal and uniform draws and Python’s uniform draws. PubAICheck also checks R, newer NumPy generators and MATLAB-compatible normal draws. [Audit Science](https://github.com/marcusbuffett/science-audit/blob/6d42d389aeefb50b8745a056ef9b52bcaf88a88b/batch_scanner/detectors/source_data_forensics.py) covers these major families too. |
| **Search depth** | PubBug’s column check tries the first five starting positions. PubAICheck can search much deeper. For example, its curve check searches 524,288 draws from one default MATLAB-compatible sequence. |
| **Processed data** | PubAICheck tests whether scaling and rounding explain the recorded values. For curves, it can also isolate small fluctuations around a trend and check whether the same pattern continues in data it set aside. |

**An example from the earlier v0.10 benchmark.** In one curve, the match began more than 62,000 draws into a generator’s output. [PubAICheck’s curve check](scripts/field_curves.py) used the first 204 values to fit the pattern, kept that fit fixed and verified it in **four out of four** later sections. Neither Audit Science nor PubBug matched this target in the tested runs. This is evidence of matching fluctuations. It does not establish an exact reconstruction of the original values.

## Benchmarks

### Beta test

PubAICheck v0.27 found **37 of 46 verified errors (80.4%)** in the final reports, up from **34 of 46 (73.9%)** for v0.26. It found four errors that v0.26 missed and missed one that v0.26 found.

![Final report recall for v0.27 and v0.26. Numerical errors 16/21 vs 15/21, image errors 21/25 vs 19/25, retractions 18/22 vs 17/22, corrections 19/24 vs 17/24.](benchmarks/v0.27/Beta.png)

Both versions reviewed the same ten retracted and ten corrected papers. The v0.27 replay reused the prepared inputs, first AI review and earlier scanner results. New checks shared the original 600-second scanner limit per paper. AI review time was separate.

The scores count verified errors that made it into the final reports. Differences can reflect both the added checks and reviewer judgment. This replay cannot tell us how often the tool raises false alarms or how well it performs on new papers.

<details>
<summary>Earlier beta test · v0.26 and previous best scores</summary>

PubAICheck v0.26 combined independent AI review and mathematical checks on 20 previously seen papers. The reviewers found **34 of 46 verified errors (73.9%)**, seven more than v0.25. They retained all 27 earlier detections.

| Error type | v0.26 beta | Previous best on these papers | Change |
| --- | ---: | ---: | ---: |
| Images | **19/25 (76.0%)** | 17/25 (68.0%) · v0.24 and v0.25 | +8.0 pp |
| Numbers | **15/21 (71.4%)** | 11/21 (52.4%) · v0.23 | +19.0 pp |
| Overall | **34/46 (73.9%)** | 27/46 (58.7%) · v0.25 | +15.2 pp |

The test counted distinct verified errors in ten retracted and ten corrected papers. Each row uses its strongest earlier result on the same cases. Changes are in percentage points. The scanner had 600 seconds per paper, including time charged for reused results. AI review time was separate.

This development replay informed the beta. It measures recall on familiar cases. It does not estimate false alarms or performance on new papers. The [prepared evidence workflow](references/PREPARED.md) uses reviewer-supplied inputs. The older benchmarks below retain their original versions.

</details>

### v0.16 scanner checks

On ten papers with published corrections, the scanner located **5/10 known Western blot pairs (50%)**, up from **3/10 (30%)** in v0.15. It kept the original three detections. Of the four extra alerts, two matched the notices and two remain unresolved. We used these figures during development, so performance on new papers is still unknown.

The scanner also located 4/6 image pairs (66.7%) on a separate [A1 subset of three papers](benchmarks/v0.16/README.md#a1-image-subset).

### Full benchmark from v0.13

Figures A, C, D and E show the last full run. The Western blot supplement under Figure A reports a separate AI-assisted review. The figures below retain their original version labels. We have not repeated the full benchmark for v0.22.

**PubAICheck v0.13 located 141/179 verified errors (78.77%)** on previously reviewed papers, up from 132/179 (73.74%) for the internal v0.12 baseline. The scanner found six additional image pairs and six additional numerical errors. Three earlier numerical matches missed the verification deadline. These scores exclude AI review.

### A · Real papers

![Real-paper scores by target type and source](benchmarks/v0.13/A.png)

<p align="center">
  <a href="benchmarks/v0.16/README.md#ai-assisted-review-of-the-same-ten-papers"><img src="benchmarks/v0.16/Western-blot-AI.png" width="55%" alt="AI-assisted Western blot review of 10 papers. PubAICheck v0.15 with Codex shortlisted 8/10 pairs (80%), including three tentative leads. NoFake with Codex shortlisted 6/10 (60%). Only the NoFake reviewer had seen the correction notices in advance."></a>
</p>

We randomly retained 40 papers from earlier Blacklight and Metascience Observatory lists and added 20 retractions and 20 corrections from *Nature Communications*. We verified errors in 51 of 80 papers. The 40 notice papers supplied 33 of the 179 scored errors. Each verified error counts once. Tools cover different subsets, so compare denominators alongside percentages. A2 uses previously seen replacements despite its historical label.

### How timeouts affected the scores

**The benchmark allowed 600 seconds per paper.** Workbooks and follow-up image checks shared that time. Only findings verified before the deadline earned credit. We kept all scored targets in the denominator and retained earlier verified results from incomplete runs.

- **A1 numerical errors.** Two papers ran out of time during verification. Three targets credited in v0.12 lost credit. The published A1 total includes those misses.
- **D1 real seeded sequences.** A third paper timed out. Recovery fell from 11/11 (100%) to 9/11 (81.82%). The synthetic result stayed at 874/874 (100%). D1 overlaps A1 and uses its own scoring rule. Do not add the losses together.
- **A3 alerts.** Seven of 20 papers had incomplete coverage. Both papers without alerts timed out. The change from 20/20 to 18/20 alerts cannot establish a reduction in false alarms.

### B · What AI review added

In a separate v0.13 review of 30 previously missed targets across 13 papers, Astra Medium and Terra Medium each located **2/30 (6.67%)**. They found different targets. Astra located image overlaps. Terra investigated scanner leads for two numerical sequences. Neither match established how the original data were generated. [AI pilot and follow-up methods](benchmarks/v0.13/README.md#b--ai-review)

<details>
<summary><strong>C · Image detection</strong></summary>

![Image detection](benchmarks/v0.13/C.png)

</details>

<details>
<summary><strong>D · Numerical detection</strong></summary>

![Numerical detection](benchmarks/v0.13/D.png)

</details>

<details>
<summary><strong>E · False alarms</strong></summary>

![False alarms](benchmarks/v0.13/E.png)

</details>

[Methods and coverage](benchmarks/v0.13/README.md) · [Real-paper scores](benchmarks/v0.13/A.csv) · [C–E scores](benchmarks/v0.13/C-E.csv) · [Archived v0.10 results](benchmarks/v0.10/README.md)

## Limitations

The scanner missed 38 verified A1 targets, including 34 numerical errors and four image pairs. It also missed all 40 synthetic background duplications and all eight sample-size inflation cases. A generator can start from many seeds, skip draws or produce groups that someone later rearranges, rounds or edits. The scanner tests a limited set of these possibilities.

These papers informed development. Performance on new papers remains unknown. Check each finding against the original records. A disclosed simulation can produce a perfect match to a generator, and a match alone cannot establish intent.

## Install and try it

Download the [v0.27.2-beta ZIP](https://github.com/alexto22/PubAICheck/releases/download/v0.27.2-beta/PubAICheck-0.27.2-beta.zip). Verify its [SHA-256 checksum](releases/v0.27.2-beta/SHA256SUMS.txt) and extract `pubaicheck` into `~/.codex/skills/`. Move any older installation outside that directory first.

From the new `pubaicheck` folder on macOS or Linux, run

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r scripts/requirements.txt reportlab
./scripts/doctor
```

<details>
<summary>Windows setup in PowerShell</summary>

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r scripts/requirements.txt reportlab
.\.venv\Scripts\python.exe -X utf8 scripts/doctor.py
```

</details>

Install R with `Rscript` on your PATH for R reference sequences. Restart Codex and provide the articles, publication links and publicly released supplements.

**Screen a collection**

```text
Use $pubaicheck to run computational checks only on these papers.
List the strongest matches by paper, with the exact locations and any
files you couldn't check.
```

**Review one paper**

```text
Use $pubaicheck for both computational checks and an AI audit.
Inspect the original figures and worksheets before reading the scan.
Show the evidence, possible explanations and which conclusions depend
on each finding.
```

## Credits

PubAICheck uses code and review guidance from [PaperConan](scripts/vendor/paperconan/LICENSE), [HoneyMeta Geng](scripts/vendor/geng/LICENSE), [Academic Integrity Skill](scripts/vendor/integrity/LICENSE) and [PubBug](scripts/vendor/pubbug/LICENSE). Shared code can produce overlapping results. [Attribution and setup notes](references/MAINTENANCE.md)

Formerly PubpeerCheck. Independent of PubPeer.
