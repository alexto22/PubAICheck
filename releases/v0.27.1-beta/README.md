# PubAICheck v0.27.1-beta

The prepared evidence command now compares short blot and gel strips, rotated colony wells, shifted fields and repeated bars in charts. It also checks lane counts against time labels, dose denominators, current units and timing scales. Reviewers supply panel coordinates and numerical records.

### Stability fixes

- The scanner reads UTF-8 and BOM-marked UTF-16. When article text is unreadable, it saves the other findings and identifies the gap.
- An axis with fewer than three ticks now produces a coverage warning. Two endpoints can still provide a span.
- Reader reports, working briefs and the collection index now use UTF-8 on Windows.

### What to check

Check the original panels before interpreting a match. Similar bands and shared controls can generate many candidates. The false-positive rate of the new checks is unknown. The published benchmark retains its original version labels.

On Windows, 40 software test groups passed initially and three passed after fixes and targeted reruns. The installed Mac package also passed eight stability cases and three paper spot checks.

Download the ZIP and SHA256SUMS.txt, then run `shasum -a 256 -c SHA256SUMS.txt`. See the [installation guide](https://github.com/alexto22/PubAICheck#install-and-try-it) and [prepared evidence instructions](https://github.com/alexto22/PubAICheck/blob/v0.27.1-beta/references/PREPARED.md).
