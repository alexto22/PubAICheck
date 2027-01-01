# PubAICheck v0.26.0-beta

The new prepared evidence command compares individual panels, checks linked numerical claims and looks for whole figures repeated in supplementary PDFs. Codex first reviews images and numbers independently, then checks both sets of findings against the original paper.

### Beta test

PubAICheck v0.26 combined independent AI review and mathematical checks on 20 previously seen papers. The reviewers found **34 of 46 verified errors (73.9%)**, seven more than v0.25. They retained all 27 earlier detections.

| Error type | v0.26 beta | Previous best on these papers | Change |
| --- | ---: | ---: | ---: |
| Images | **19/25 (76.0%)** | 17/25 (68.0%) · v0.24 and v0.25 | +8.0 pp |
| Numbers | **15/21 (71.4%)** | 11/21 (52.4%) · v0.23 | +19.0 pp |
| Overall | **34/46 (73.9%)** | 27/46 (58.7%) · v0.25 | +15.2 pp |

The test counted distinct verified errors in ten retracted and ten corrected papers. Each row uses its strongest earlier result on the same cases. Changes are in percentage points. The scanner had 600 seconds per paper, including time charged for reused results. AI review time was separate.

This development replay informed the beta. It measures recall on familiar cases. It does not estimate false alarms or performance on new papers. The [prepared evidence workflow](https://github.com/alexto22/PubAICheck/blob/v0.26.0-beta/references/PREPARED.md) uses reviewer-supplied inputs.

Download the ZIP and SHA256SUMS.txt from this prerelease. Verify with `shasum -a 256 -c SHA256SUMS.txt` and follow the [installation instructions](https://github.com/alexto22/PubAICheck#install-and-try-it).
