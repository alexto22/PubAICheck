# PubAICheck v0.13.0-alpha

This release expands image matching for small shared regions and numerical checks for reordered batches and related sequences. The Codex skill guides reviewers through an independent reading of the original material, comparison with scanner findings and checks for alternative explanations.

On previously seen real papers the scanner located **141/179 verified errors (78.77%)**, compared with **132/179 (73.74%)** for the internal v0.12 baseline. It gained six image pairs and six numerical matches and lost three numerical matches. All 2,547 synthetic outcomes matched the baseline.

**The benchmark allowed 600 seconds per paper.** Workbooks and follow-up image checks shared that time. Only findings verified before the deadline earned credit. We kept all scored targets in the denominator and retained earlier verified results from incomplete runs.

- **A1 numerical errors.** Two papers ran out of time during verification. Three targets credited in v0.12 lost credit. The published A1 total includes those misses.
- **D1 real seeded sequences.** A third paper timed out. Recovery fell from 11/11 (100%) to 9/11 (81.82%). The synthetic result stayed at 874/874 (100%). D1 overlaps A1 and uses its own scoring rule. Do not add the losses together.
- **A3 alerts.** Seven of 20 papers had incomplete coverage. Both papers without alerts timed out. The change from 20/20 to 18/20 alerts cannot establish a reduction in false alarms.

The three affected A1 and D1 papers also reached the limit when processed individually on the Windows desktop. These diagnostics did not replace the original scores. We have no verified unlimited-time result.

[Scores and methods](https://github.com/alexto22/PubAICheck/tree/v0.13.0-alpha/benchmarks/v0.13) · [Installation](https://github.com/alexto22/PubAICheck/tree/v0.13.0-alpha#install-and-try-it)

Use the attached PubAICheck-0.13.0-alpha.zip for installation. The package manifest identifies v0.13.0-alpha. Scan records retain the tested 0.11.0-dev compatibility identifier because verification rules depend on it. The package contains no private benchmark inputs, case records or answer keys.
