# PubAICheck v0.10 benchmark methods

[All scores](Scores.csv) · [A · Real papers](A.png) · [B · Images](B.png) · [C · Numbers](C.png) · [D · False alarms](D.png)

This internal replay compares standalone v0.10 with public v0.7.0-alpha. The release uses the tested v0.10 development detector with updated version labels, branding and packaging. Neither run invoked the optional Audit Science companion. The release removes that companion.

We reused the locked standalone results for Audit Science, PubBug and statcheck on the corresponding cases. Coverage varies. Five A1 targets were outside the scope of Audit Science and PubBug. Statcheck contributes only to C17. PubAICheck includes attributed PubBug components, so shared detections can reflect shared code.

## What the counts mean

- **A1** covers 478 verified targets in 78 of the 80 known papers. A target can earn at most one credit, even if multiple alerts match. The reference inventory is incomplete.
- **A2** covers 24 verified copy pairs in eight of the 20 reconstructed discovery papers. The original blind roster was unavailable. These papers were already exposed when we ran this comparison.
- **A3** counts each paper with at least one alert once. The random unverified set comprises eight fixed and twelve returning papers. We did not draw a fresh sample or confirm negatives.
- **B** requires a localized match. The 20 real-paper figure packets yielded no pairs with both locations independently verified for scoring. All 14 real rows remain unavailable.
- **C** reports recovered numerical targets. Real C1 reuses 11 A1 targets with explicit seeds. Real C9 reuses A2. The other 17 real rows lack verified category labels. C1 grouping is provisional because the original Windows mapping was unavailable. C18 retains all eight unsuccessful attempts to link sample counts to observations.
- **D** counts controls with an alert. Lower is better. These controls informed the detector changes, so a zero is specific to this replay.

Each percentage uses the denominator shown. We highlight tied best rates where two or more tools have scores, except for A3. Dashes indicate unavailable or out-of-scope results. Do not pool rows or use these results to estimate precision, population sensitivity or the prevalence of research problems.

## Coverage and reproducibility

Five of 608 timed scans reached the 600-second paper budget. Both versions preserved a verified A1 match before timeout. Figure coverage was incomplete for two papers in v0.10 and one in v0.7. Their workbooks already triggered A3 alerts. Timed-out cases remain in the denominators.

The CSV distinguishes recovered, reconstructed and regenerated fixtures. It contains aggregate counts only. Private papers, answer keys and per-paper logs are excluded. The software tests exercise synthetic examples and cannot reproduce the private replay.

The [historical 11 sets](../RELEASES.md) retain their original scoring and figures. Their paper-level endpoints differ from this target-level comparison.
