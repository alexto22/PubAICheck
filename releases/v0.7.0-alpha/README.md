# PubpeerCheck v0.7.0-alpha adds a sixth screening stage

[Download the Codex skill](https://github.com/alexto22/PubpeerCheck/raw/main/releases/v0.7.0-alpha/PubpeerCheck-0.7.0-alpha.zip) · [SHA-256](SHA256SUMS.txt) · [Setup](../../README.md#local-setup) · [Three benchmark figures and methods](../../benchmarks/v0.7/README.md)

PubpeerCheck checks scientific figures, tables and reader-accessible data locally. Review the original evidence, the study design and plausible explanations for every lead. The skill cannot determine intent.

## Review the source cells and image regions behind a lead

- Run all six stages with `scripts/investigate.py`. The final stage checks more generator families, interrupted and rounded series, repeated values, spreadsheet formula ranges, sample counts and local image reuse.
- Inspect approximate matches separately from exact replays. The ledgers record source locations, exceptions, coverage and relevant search limits. Optional R reference streams require Rscript. Image label recognition can use Swift on supported Macs.
- Check the strongest leads first and retain the full list. The reporting workflow requires source-linked counterevidence checks before export.

## The first scan located 10 of 20 unseen patterns

The revised search found 19 of the same 20 after review and 115/120 across known numerical cases. Partial and order-only matches can count. These reruns measure recovery on examples used in development. Coverage and time limits differ across tools.

Whole-figure screening located 102/134 documented image pairs. The first review group included 73/134. In 40 unverified papers, the first group flagged two papers and all image checks combined flagged 36. These are review workloads on papers without confirmed negative labels.

## Verify the download locally

Check the ZIP against `SHA256SUMS.txt` before extracting it. From inside the extracted `pubpeercheck` folder, follow the setup instructions and run `python -X utf8 scripts/doctor.py` with the configured interpreter. Add `--tests` to run the synthetic suites. The manifest covers the skill files. The aggregate benchmark ledger and the release download live separately in the repository.

The release contains the skill and synthetic checks. Original research files, study-level validation records and local environments stay outside the distribution.
