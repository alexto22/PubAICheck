# PubpeerCheck v0.5 recovered 11 of 16 reported numerical relationships

**Internal evaluation · 18 December 2026** · [Score table](benchmarks/scores-v0.5.csv) · [Software checks](#how-to-check-the-release) · [Return to the README](README.md)

The main scan located ten targets, each in the first review group for its workbook. The extended search added a partial match in a spectral dataset. The additional pattern search found no further workbook. Version 0.4 located one target on the same files.

We evaluated **11 sets with 2,782 cases**. The unit is a workbook, a synthetic numerical case or a synthetic image pair. The sets share some seeds, transformations and underlying fields. Pooling their scores would overstate the independence of the evidence and mix different outcomes.

## The final set tested the complete workflow

We selected distinct [Nature Communications](https://www.nature.com/ncomms/) workbooks using a fixed ordering of eligible publisher files from [Blacklight’s public list](https://blacklight.science/posts/papers-report-rng-data/). We excluded previously examined papers and duplicate DOIs or file hashes. The final set was limited to publicly accessible XLSX files up to 2.4 MB. The benchmark team knew the source of the list. The scanners received separate reader folders without the descriptions of reported findings.

We saved each version’s results and file hashes before reading the withheld descriptions for that trial. A reviewer then compared the source region, series and generator family. A repeat by itself or an unrelated match elsewhere earned no credit. A workbook contributed at most one hit. Correct localization can cover only part of a reported series. Subsequent investigations leave the original scores unchanged.

| Search on the same 16 files | Targets located | Median local time | What changed |
|---|---:|---:|---|
| v0.4 main | 1/16 | 12.02 s | Original release |
| v0.5 main | 10/16 | 16.68 s | Shorter runs, separate groups and broader generator coverage |
| v0.5 main plus sweep and patterns | 11/16 | 30.59 s | The sweep recovered 2,472 of 5,120 values across five traces. Four traces had value matches. |

Times exclude downloads, verification and human review. Each combined time sums the three searches for a single workbook before taking the median. The sample favors previously reported patterns in one journal and one file format. It cannot estimate prevalence, general sensitivity or specificity. A reference-list entry does not establish wrongdoing. Simulated values, plotting coordinates and normalization can all warrant different interpretations.

## Earlier trials exposed different limitations

The programs evolved between trials. Earlier sets tested the version available when the target descriptions were still concealed. The first three rows count main-scan leads, including approximate ones. The fourth counts localized value matches including the extension. The last row counts alerts in an unlabelled sample.

| Set | Workbooks | v0.4 | Revised | Interpretation |
|---|---:|---:|---:|---|
| Initial prototype | 10 | 1 | 2 | A later informed rerun located nine. Only two count here. |
| Main scan confirmation | 12 | 2 | 7 | One baseline lead was approximate. Three revised matches covered part of the series. |
| Transfer to new cases | 12 | 2 | 3 | Both baseline leads were approximate. The revised main scan gave two value matches and one approximate lead. |
| Final blind comparison | 16 | 1 | 11 | Ten main hits and one extended partial match. |
| Journal archive sample | 8 | 0 | 0 | Neither version flagged a generator relationship. The true status of these files is unknown. |

The separate extension in the transfer trial added a partial replay and a filtered relationship. Counting only value-level evidence gives three workbooks in that trial. A filtered match describes fluctuations only. The eight archive workbooks came from journal listings without using the lead list for selection.

**Five final targets were missed.** After opening the reference descriptions we recovered all 2,000 entries in one matrix using four column scales and row-wise reading. Another six-value group matched two equivalent starting conditions. Three remained unresolved under the checks tried, involving a Java generator, short wavelength series and coarsely rounded data. None of these investigations changed the 11/16 result.

## Numerical checks covered 1,924 synthetic cases

A target success requires the expected generator, seed and interval. An alignment can be a preliminary lead. Control rows count alerts, where lower is better.

| Set | Subset and metric | Cases | v0.4 | v0.5 |
|---|---|---:|---:|---:|
| Sequences | Short, rounded or embedded runs aligned | 405 | 167 | 405 |
| | Comparison cases with alerts | 108 | 0 | 0 |
| | Interrupted runs aligned across the gap | 27 | 0 | 0 |
| Transformations | Planted intervals aligned | 224 | 72 | 208 |
| | Controls with alerts | 80 | 8 | 8 |
| Group boundaries | Planted groups aligned | 540 | 0 | 540 |
| | Unrelated groups with alerts | 540 | 0 | 0 |

The sequence set used 20 designs × 27 seeds. The 405 targets include 27 deliberate examples of plotting jitter. The revised skill marks them for context. A gap breaks a continuous run. The transformation targets covered 28 designs × eight examples. All eight control alerts came from deliberately edited sequences and stayed preliminary. Group tests varied the number of units separating two means, group order and heading layout.

## Image checks covered 800 synthetic pairs

For transformed crops, a correct alignment requires a maximum corner error of three pixels or less. We tested rotation, inversion, rescaling, JPEG compression and reduced contrast. The second set reused the transformations on 20 fresh underlying fields.

| Set | Subset and metric | Pairs | v0.4 | v0.5 |
|---|---|---:|---:|---:|
| Basic images | Sparse crops aligned | 60 | 6 | 53 |
| | Dense crops aligned | 60 | 60 | 60 |
| | Exact duplicates detected | 120 | 120 | 120 |
| | Unrelated pairs with alerts | 120 | 0 | 0 |
| Transformed images | Crops aligned | 100 | 14 | 91 |
| | Unrelated fields with shared graphics that triggered alerts | 80 | 77 | 77 |
| | Similar fields with alerts | 20 | 0 | 0 |
| | Same spot design with different noise and an alert | 20 | 17 | 17 |
| Fresh fields | Crops aligned | 100 | 15 | 93 |
| | Unrelated fields with shared graphics that triggered alerts | 80 | 78 | 78 |
| | Similar fields with alerts | 20 | 0 | 0 |
| | Same spot design with different noise and an alert | 20 | 19 | 19 |

**Shared artwork can dominate the alignment.** The revised skill warned on every artwork alert in both sets. This warning leaves the candidate visible for review. Shared spot positions with independent noise are a different control. Neither test establishes accuracy on real microscopy acquisitions.

## Competitive benchmarks

The [fourth figure](assets/benchmarks/external.png) compares selected numerical components retrospectively. The [matrix CSV](assets/benchmarks/matrix-v0.5.csv) includes every numerator and denominator. These six rows add no cases to the original 2,782. The earlier [development harness](benchmarks/README.md) uses a different PubBug revision and separate examples.

- **Set 06** uses 405 intact targets and 108 controls. The 216 standalone targets and 189 embedded, restarted or delayed targets partition the 405. The 27 interrupted series remain in the main comparison. Recovery requires the correct generator, seed, starting draw, observed position and length. Targets include simulated jitter. A control alert means any generator match.
- **Set 08** uses the 270 unlabeled target rows and 270 unlabeled unrelated rows. Each target contains an eight-value block within 28 values. The matcher received the full row in both group orders without target coordinates.
- [PubBug d3794ba](https://github.com/dnncha/pubbug/tree/d3794ba9145d27d4a5f65c9d13db6306aff1401d) ran scanPrngColumns on intact numeric vectors with default seeds and draw offsets 0–4. It checks from the start of each vector. Adding seeds 321 and 123456789 increased recovery from 200 to 216 of 405 in a separate run. All 25 default control alerts came from the 27 generated sequences with added noise. The other 81 controls produced none.
- [The Metascience Observatory 9dc566d](https://github.com/The-Metascience-Observatory/metascience-observatory-rng-detector/tree/9dc566d2a9460522af301e2dbbbbcfc46602f980) ran match_ordered with a custom index of 27 NumPy RandomState normal streams. Each stream contained 16,000 draws for set 06 and 300 for set 08. PubpeerCheck used its archived 27-seed scans.

These tests compare specific settings. Search budgets differ, and some PubpeerCheck components draw on PubBug. The results do not measure end-to-end product accuracy or establish fabrication. See the [release guide](references/BENCHMARKS.md) for the fixed layout and rules for adding versions.

## How to check the release

After [installation](README.md#local-setup), run the packaged regression suites and verify the counts in the published aggregate table.

~~~sh
./scripts/doctor --tests
.venv/bin/python benchmarks/check_scores.py
~~~

The 27 software suites exercise the release. The score checker verifies the aggregate arithmetic. Neither reruns the historical blind evaluation. That evaluation used separate input packets, frozen result files and human matching decisions. The release excludes publisher workbooks and case-level adjudications. See the [discovery protocol](references/DISCOVERY.md) for preparing a new evaluation and [earlier development comparisons](benchmarks/README.md) for their narrower scope.

Separately, 360 eligible primary replay records across 28 cases, including a known regression paper, reproduced from the source cells. Shifted and alternative sequences never reproduced a whole record. Records overlap and reuse values selected during discovery. The 360 replays and 27 software suites do not add to the 2,782 cases. These internal checks cannot establish author intent or comparative accuracy against another tool.
