# PubAICheck v0.15.0-alpha

Repeated spreadsheet matches now appear together. If two tables share hundreds of rows, the worklist shows both ranges together and links to the original checks.

## Reviewing a scan

1. Start with `worklist.html`. Check the labels and ranges for each grouped comparison.
2. Open `table-context.html` when linked. It shows duplicate alerts and patterns that row numbers, category codes, sample sizes or measurement intervals can explain.
3. Check those explanations against the source before dismissing a concern. The original evidence IDs and locations remain in `audit.json`.

The [published benchmark](../../benchmarks/v0.13/README.md) covers v0.13. A shorter review list alone cannot establish a lower false-positive rate.

## Installation

Verify the ZIP against `SHA256SUMS.txt` and follow the [installation instructions](../../README.md#install-and-try-it). The command remains `$pubaicheck`. The package version is 0.15.0-alpha and the scan compatibility identifier remains 0.11.0-dev.
