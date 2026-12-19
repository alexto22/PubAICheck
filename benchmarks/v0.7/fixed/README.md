# All 11 fixed sets are back in the v0.7 report

The [original three panels](../README.md) combined some groups and used narrower definitions of negative controls. They left out the two shared-position controls and the original six component comparisons. These four companion tables restore the original 24 measures across 2,782 cases and the six overlapping comparison rows. The released skill, its archive, the three original panels and the earlier matrices remain unchanged.

[Workbooks](workbooks.png) · [Recovery](recovery.png) · [Control alerts](controls.png) · [External components](external.png) · [All four tables](matrix.html) · [Counts](scores.csv) · [Checksums](SHA256SUMS.txt)

## All searches located 47 of 50 known targets, up from 41

The original stages produced the same counts in both builds. Later searches located six more targets in v0.7 than in the archived v0.6 pilot. We linked the original 58 workbooks to the stored results by digest and checked the stage records. The table reuses the same papers in each column.

| Set | Original passes, both versions | All passes, v0.7 | All passes, v0.6 pilot |
|---|---:|---:|---:|
| 01 Initial discovery | 9/10 | 9/10 | 9/10 |
| 02 Independent confirmation | 7/12 | 12/12 | 11/12 |
| 03 Transfer to new cases | 3/12 | 11/12 | 9/12 |
| 04 Final workbook set | 11/16 | 15/16 | 12/16 |
| 05 Journal sample, generator alerts | 0/8 | 0/8 | 0/8 |

Sets 01–03 use the main scan. Set 04 retains all three original passes, including one partial match beyond ten main results. Approximate or partial evidence can qualify. The last row counts requests for review because the eight workbooks have no established negative label. [Full workflow counts](whole-workflow.csv) describe recovery on previously examined papers. The original [first scan on unseen examples](../README.md) remains **10/20**.

## The 35 numerical alerts occurred on altered streams

We reran all six numerical searches in the released v0.7 build on the 26 original synthetic workbooks. These contain 1,924 test cases. We verified each file against the archived input digest. Recovery required the original generator, location and other case-specific evidence in the [fixed definitions](../../../BENCHMARKS.md). All 1,196 targets qualified, including 27 interrupted sequences. The earlier column uses the saved pilot results.

The control rows count any generator alert before review. Of the 108 sequence controls, 27 came from generated sequences with added noise. The approximate search flagged all 27. Of 80 transformation controls, eight contained deliberate edits and all eight triggered alerts. These results explain why the broader detection figure records recovery on noisy streams while the fixed matrix counts them as control alerts. Both views describe the same observations.

| Unrelated numerical controls | v0.7 alerts |
|---|---:|
| Sequence controls without the 27 noisy streams | 0/81 |
| Transformation controls without the eight edited streams | 0/72 |
| Unrelated embedded groups | 0/540 |

## Shared positions triggered 32 of 40 image alerts

We checked both pixel arrays in each of the 800 original synthetic pairs, then reran the image tests. All 760 pairs that also appeared in the broader study retained the same final score. On one JPEG pair an additional comparison found the same alignment as the main pass. It earned no extra credit. Of 200 transformed crops, 195 generated a lead and 194 aligned with the correct source region. Only the latter earned credit.

Sets 10 and 11 each include 20 pairs sharing spot positions with independent noise. Each group generated 16 alerts. These are difficult controls because their layouts genuinely match. Shared graphics alone generated one alert in 160 pairs. The 120 unrelated pairs and 40 visually similar fields generated none. The results describe reviewer workload under these specific conditions.

## The six external rows reuse 1,053 cases

The 405 intact targets split into 216 standalone and 189 embedded or offset cases. The comparison also includes 108 controls, 270 unlabeled targets and 270 unrelated groups. We verified the archived decisions on all 1,053 cases for the default PubBug component and the Metascience Observatory ordered matcher with 27 seeds. These rows are repeated measurements from sets 06 and 08. Search budgets differ, so they cannot establish a ranking of complete tools.

[Verification instructions and paper budget](../../RELEASES.md) · [Original matrix](../../../assets/benchmarks/matrix-v0.5.csv)
