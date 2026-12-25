# PubAICheck v0.13 benchmark

[Real papers](A.csv) · [Image, numerical and control results](C-E.csv) · [Previous public evaluation](../v0.10/README.md)

This internal replay uses previously seen material. The baseline is the archived v0.12 development build. The previous public release was v0.10.1-alpha. The revised A1 roster and target inventory differ from that release. We retained archived results for community tools on the corresponding tasks. No external scanner ran as part of PubAICheck.

## Timing and coverage

**The benchmark allowed 600 seconds per paper.** Workbooks and follow-up image checks shared that time. Only findings verified before the deadline earned credit. We kept all scored targets in the denominator and retained earlier verified results from incomplete runs.

- **A1 numerical errors.** Two papers ran out of time during verification. Three targets credited in v0.12 lost credit. The published A1 total includes those misses.
- **D1 real seeded sequences.** A third paper timed out. Recovery fell from 11/11 (100%) to 9/11 (81.82%). The synthetic result stayed at 874/874 (100%). D1 overlaps A1 and uses its own scoring rule. Do not add the losses together.
- **A3 alerts.** Seven of 20 papers had incomplete coverage. Both papers without alerts timed out. The change from 20/20 to 18/20 alerts cannot establish a reduction in false alarms.

Fourteen of 281 timed packets reached the limit. Multiple packets can belong to one paper. The Mac processed 69 packets and the Windows desktop processed 164 synthetic and 48 real-source packets. Other image and numerical checks ran on the Mac. Hardware and concurrent load differed. Three serial diagnostic repeats on Windows also timed out. These results cannot isolate the cause or establish what would happen given more time.

## A · Real papers

We randomly retained 40 papers from the old A1 roster. Of these, 39 appeared on the Blacklight list, including eight also on the Metascience Observatory list. One came only from the Observatory. We added 20 retractions and 20 corrections from *Nature Communications*. The 40 notice papers contributed 33 verified targets. The 40 retained papers contributed 146. Consequently half the papers came from notices, but most scored errors came from the retained group.

Only 51 of 80 papers had independently verified targets. The remaining 29 stayed in the roster without contributing to the denominator. Each target earns at most one credit. Image credit requires both localized regions and the correct relationship. For a repeated spreadsheet row pair, both reported rows must cover the keyed cells at the same offset. The correction result comes from just two scored papers.

A2 retains the historical label “Blind discovery.” It uses previously seen replacements because the original blind sample was unavailable. A3 counts papers with at least one alert. These unverified alerts have no known truth label.

## B · AI review

The v0.12 pilot sampled ten computational misses across eight papers for Terra Medium. Astra Medium reviewed a nested five. B1 counts reference errors recovered. B2 counts verified additional discrepancies absent from the reference and computational findings. There is no known total for B2.

| Model and sample | B1 recovered | B2 additional | Per paper | Papers with at least one |
|---|---:|---:|---:|---:|
| GPT-6.1 Terra Medium, all eight papers | 0/10 (0%) | 6 | 0.75 | 3/8 (37.5%) |
| GPT-6.1 Terra Medium, shared five | 0/5 (0%) | 3 | 0.60 | 2/5 (40%) |
| GPT-6.3 Astra Medium, shared five | 1/5 (20%) | 7 | 1.40 | 3/5 (60%) |

In a separate v0.13 diagnostic each model reviewed 13 papers with 30 previously identified misses, with 600 seconds per model per paper. Each located 2/30 (6.67%). Astra located image overlaps. Terra followed scanner leads to numerical similarities without exact reconstruction. The sample was fixed before the timed replay. Partial coverage and the changed sample prevent a direct comparison with the pilot. Neither exercise changes A1.

## C–E · Detection and controls

The CSV records the source and status of every row. Some synthetic sets were reconstructed after the original Windows mapping became unavailable. The D2 and D4 standalone harness originally passed the package label instead of the detector identifier, disabling linked checks. Using the same identifier as ordinary paper scans restored both to 40/40 under unchanged limits. The earlier harness outputs are excluded.

D1 real and D9 real reuse A1 and A2 material respectively. Unavailable category-specific labels remain unscored. E measures alerts on synthetic controls. Lower rates are better. All 2,547 synthetic outcomes were unchanged. Do not pool overlapping rows.

The columns cover different tasks and eligible denominators. Statcheck contributes only to D17. PubAICheck incorporates attributed PubBug components. A dash indicates no applicable score. Shading includes tied best rates and does not establish statistical superiority. Cases informed development, so these scores cannot estimate performance on new papers.
