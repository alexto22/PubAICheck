# Review and reader selection

**Reader access is required.** Follow [the evidence boundary](../SKILL.md#reader-only-evidence) before using any example.

Keep sealed observations and prior versions intact. Use linked group decisions by default. Store related issue files, independent confirmations, figure builders and reports outside it. The scanner keeps all original IDs, including uninteresting signals. Group them by what caused the observation. Identical tests of one feature count once.

```sh
./scripts/check /case/scan --init-issues /case/issues.json
./scripts/check /case/scan --issues /case/issues.json --brief /case/internal.md --reader /case/reader.md
./scripts/check /case/scan --issues /case/issues.json --complete
```

The first command creates a new template. Replace template text and copy the object per independent case. Use distinct IDs. For a manual finding, give precise accessible sources and leave signals empty. Cross-link related issues without combining different questions. Review files using schema version 1 remain compatible with scans in that format. A pass checks source hashes, sealed outputs, IDs, structural consistency and completeness when requested. It cannot confirm a statement from an external source.

## Make one decision for related observations

The shortest workflow is to set disposition on the issue itself. Only include IDs that you checked together. Unreviewed remains unreviewed. The checker uses these explicit decisions in memory and leaves review.json intact. Add `--export-ledger /case/ledger.json` to the --issues command for a new combined snapshot. Never assign one decision to a whole inspection category just to improve completion counts. A queue group may span several causes. Investigate the IDs before consolidating. A signal has at most one assigned disposition. Link additional context by related IDs or use the original per-signal ledger for mixed cases.

## Two records

1. **review.json** records the status of each machine observation. Use unreviewed until checked. For explained, informational, unresolved, strong unexplained relationship or verified inconsistency, fill claim, verification, alternative, impact and resolution. Check whether the status agrees with the linked finding. Assign verified inconsistency only for a contradiction under verified assumptions.
2. **issues.json** stores what a reader should know. Record the claim, location, observation and independent verification. Cite the source version and specific sheet, cell, image, legend or other locator. For each competing mechanism record support, evidence against, a distinguishing test and state (unknown, plausible, contradicted or demonstrated). Cite sources by ID. A demonstrated cause needs a reproduction. Record the impact on the display, estimate and conclusion separately, including unknown. State limitations and the minimum record that would resolve the issue.
3. **Separate assessments.** For both fabrication and falsification record unassessed, no evidence identified or evidence for review, with a reason. “No evidence identified” is scoped to what was checked. “Evidence for review” requires specific sources and a material, reproduced conflict after testing the alternative. Explain evidence for invention separately from evidence for alteration. A main finding can be a consequential reporting error with no evidence of either. Leave formal_decision null unless a verified authoritative determination applies. Then include body, date (YYYY-MM-DD), scope, status and official URL. An assessment never establishes intent.
4. **Decision.** Write a specific headline, why it matters and an actual countercheck. Set alternative_checked to true only if you performed that check. Evidence is lead, reproduced (independently rechecked against the original) or corroborated (a second independent record also agrees). Compatibility is conflict, uncertain or compatible. Compatible requires positive evidence of the explanation. Stake is source, independence, result, interpretation, display or unknown. Use [the decision guide](DECISIONS.md).

Use [the short report style](SHORT-REPORTS.md). Keep the required resolution field in the technical record. The reviewer’s working brief uses the same reader-accessible evidence and contains all linked issues and technical counts. The private reader draft accepts reviewed main findings and consequential open questions in separate sections. It withholds issues with linked unreviewed, explained or informational signals. Keep main findings separate from the question of misconduct. Review manually and add actual exhibits using [the slide guide](SLIDES.md). With no eligible finding report limitations. Do not infer a clean bill of health. For partial audits quantify pending signals and missing comparisons. --complete requires all signals disposed and linked when a linked file is supplied, including grouped informational issues. Zero pending decisions does not mean every scientific question is resolved.

## Independent checks and manual observations

A disagreement between a paper and a source file can be important even with no automatic signal. Record it with an empty signals array. For a manual observation, explicitly set disposition to unresolved, verified inconsistency or strong unexplained relationship after checking the original. An empty array with no decision stays out of the reader report. The complete check also rejects pending manual entries. For an explanation, use explained and demonstrate the cause. For low-impact context use informational.

When a reviewed source is separate from the scan, retain the public record and the precise locator. Add a local path and its lowercase SHA-256 digest to that same source entry. The validator checks both whenever either is supplied. The local path can be absolute or relative to the review file. Pin the actual file, including independent reconstructions, rather than a filename alone. This checks the bytes. The author of the review must check that they support the statement. Keep local paths private.

```json
{
  "record": "Archive, version 2",
  "locator": "Control, rows 18–25",
  "local": "preserved/table.csv",
  "sha256": "replace with the actual 64-character digest"
}
```

## Review a collection

Use the original study plan and separate reviews outside the batch. For example, if only studies A and C have reviewed evidence, run

```sh
./scripts/review-batch /case/batch --plan /case/plan.json \
  --issues A=/case/A.json --issues C=/case/C.json --out /case/evidence
./scripts/check /case/evidence
```

Open index.html for the private report and searchable coverage table. A dash means no result in that field. The report shows only linked, reviewed findings and material questions. The per-study worklists still show the original machine output. collection.json preserves the linkage to the plan, inventory, files, individual ledgers and issues. The checker follows those links and recalculates the index. Rebuild into a new folder after changing a decision. The report stays private because the local item references may be confidential.

The command only reads existing scans. It does not run a missing scan or fill in a decision. Use --complete on review-batch to require usable material everywhere and all alerts and manual observations reviewed and linked. Remaining method limits still apply. For a collection with partial access, keep inaccessible papers visible and report the narrower scope. Do not use scan counts as a score for an author or lab.
