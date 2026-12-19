# The first scan located 10 of 20 unseen patterns

PubpeerCheck v0.7.0-alpha located 19 of those same 20 after the developers reviewed misses. That second result measures recovery on known examples. It cannot estimate discovery on a new paper. All benchmark panels use **Candidate** for v0.7.0-alpha.

[Exact counts](Scores.csv) · [Papers](01-papers.png) · [Detection](02-detection.png) · [Alerts](03-false-positives.png) · [Archived v0.5 protocol](../../BENCHMARKS.md)

## The workbook sets answer different questions

| Set | First scan | After review |
|---|---:|---:|
| Initial development group | 54/60 | 57/60 |
| Next group | 24/40 | 39/40 |
| Final unseen group | 10/20 | 19/20 |
| Additional Blacklight examples | 7/18 | 10/18 |
| Separate Observatory examples | 14/15 | 15/15 |

The first phase combined the initial 60 and next 40 for 78/100. Phase two combined 95/100 on reviewed examples with the first 10/20 on the final group for 105/120. Later development reached 115/120. These totals reuse cases. Do not add them. Short, rounded or edited sequences, R reference coverage and Java series account for the five remaining main misses.

The evaluation drew on [Blacklight](https://blacklight.science/posts/papers-report-rng-data/), [Observatory generator reports](https://metascienceobservatory.org/scaling-forensic-metascience/findings/projects/europepmc-rng), [supplementary file reports](https://metascienceobservatory.org/scaling-forensic-metascience/findings/projects/europepmc-supplementary-files-scan) and publisher notices. The journal eligibility screen required a verified 2025 Journal Impact Factor above 10. This purposive selection limits generalization. The investigator could see reports during collection. The scanner received source files without the reported issues or target locations. First-pass results were saved before grading. These are blinded computer scans of selected examples, with collection and grading by one investigator.

Each numerical paper earns at most one point for locating a reported pattern at the required source location with the relevant generator family and other specified constraints. Partial or order-only evidence can qualify. In one credited case only two of eight values were reproduced at stored precision. In another, only ordering matched. The separate set of 15 used sheet, generator and seed because precise locations were unevenly reported. Five of six other repeated-data examples had specific enough locations to verify. The sixth remains provisional. The formula example covers seven tests in one workbook. It cannot establish general sensitivity.

## Image detection and review burden must be read together

Of 107 enrolled articles, 65 had eligible image pairs. The scanner located at least one pair in 49/65 and both reported regions in 102/134 pairs. Multiple pairs within an article are related. Some reference rectangles were marked after scanning and before inspecting predictions. Two incomplete reference rectangles stayed in the denominator as misses. The latest new group yielded 6/11. Blot and band reuse yielded 13/23 overall.

The whole-figure check must find both regions. Giving each tool the same pair of preselected crops bypasses localization. That task yielded 94/134 for the candidate, 26/134 for imagededup and 64/134 for ImageHash. A dash denotes no comparable run.

The first review group contained 73/134 documented pairs. In 40 unverified papers, higher-priority leads appeared in 2/40, the new pass flagged 18/40 and all checks together flagged 36/40. These overlapping counts measure workload. There is no verified negative label for these papers. Shared controls, different channels or successive time points can produce legitimate overlap. Keep lower-priority leads accessible.

In 48 unverified workbooks, the candidate produced no generator alerts and one repeated-data alert. A long repeated column may reflect table design. On the fixed synthetic negatives, numerical checks triggered 0/693 alerts and image checks triggered 1/320. Perturbed generator series are positive recovery tests in this evaluation. The archived v0.5 control definitions remain unchanged. Synthetic outputs check regressions and cannot estimate the error rate on real papers.

## Time limits constrain the native comparison

The native Observatory search located 38/120 reported patterns. Of these, 26 appeared in searches that timed out. An interrupted scan can earn credit only for a saved match meeting the same location rule. The other 72 interrupted main searches remain unresolved. The 120 include 20 completed searches with usable series, one file with zero eligible series and one that skipped rows without a timeout.

| Host | Inputs | Complete | No eligible series | Skipped rows only | Search timed out | Worker cutoff |
|---|---:|---:|---:|---:|---:|---:|
| Mac | 152 | 31 | 2 | 1 | 118 | 0 |
| Windows | 49 | 1 | 0 | 0 | 47 | 1 |

These 201 inputs comprise 120 main, 18 additional, 15 independent and 48 unverified workbooks. The [pinned native scanner](https://github.com/The-Metascience-Observatory/metascience-observatory-rng-detector/tree/9dc566d2a9460522af301e2dbbbbcfc46602f980) used ordered, sorted and trend searches on CPU, 1,107 seed settings, 16,000 outputs per reference and 29 available variants. Nine variants were unavailable, including native MATLAB normal. Both hosts used a 600-second limit per workbook. The Windows wrapper used a timer and an additional 60-second worker allowance. Stream array hashes differed between hosts. The Windows queue continued outstanding cases from a Mac checkpoint. Host assignments were not randomized. Forty of 48 unverified native searches timed out or reached the worker cutoff.

The separate Observatory 27-seed column used only the ordered NumPy normal matcher. The [PubBug numerical module](https://github.com/dnncha/pubbug/blob/d3794ba9145d27d4a5f65c9d13db6306aff1401d/src/lib/forensics/supplement.ts) and restricted matcher received the same extracted sequences. Historical versions use archived results where applicable. The tools have different budgets and generator support. These figures do not establish an overall product ranking.

## Checking the public record

Run `python benchmarks/v0.7/check.py` to compare the counts, denominators, rates and rendered cells with the frozen display files. Run `python benchmarks/check_scores.py` for the historical v0.5 matrix. Only aggregate data and methods are distributed. The public checks verify internal consistency and file integrity. Replaying the study-level evaluation would require the original inputs, adjudications and scan records.
