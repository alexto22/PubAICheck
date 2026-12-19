# Every release retains the same 11 benchmark sets

The fixed report covers 58 published workbooks, 1,924 synthetic numerical cases and 800 synthetic image pairs. The four panels keep the original order and counting rules. The first three panels contain 24 measurements on 2,782 cases. The six rows of the fourth panel reuse cases from sets 06 and 08. Some cases share seeds, source fields or transformations. Do not pool these outcomes.

[Original definitions](../BENCHMARKS.md) · [Original score matrix](../assets/benchmarks/matrix-v0.5.csv) · [Restored v0.7 panels](v0.7/fixed/README.md)

## Compare the current version with its immediate predecessor

Publish one versioned folder per release. Show the candidate first and the immediately preceding PubpeerCheck version second. Keep earlier comparisons, their files and original scores available in their existing folders. The external panel retains the pinned PubBug and Metascience components. Report new competitors or changes to search scope separately.

For sets 01–03, count the main screen at the original locations. For set 04, include the original extended and additional pattern checks. For set 05, count requests for review without assuming a true negative label. Report the result with all available passes in a separate table on the same papers. Revisiting a paper cannot produce another first-pass observation.

Retain the 27 interrupted cases separately from 405 intact sequences. The 108 sequence controls include 27 perturbed streams. The 80 transformation controls include eight edited examples. Also show the narrower negative-control definitions when relevant. Keep the initial and fresh image fields separate, including both sets of shared spot positions. An image alert cannot substitute for correct registration.

## Limit the active evaluation to 120 papers per release

Starting with the next round, keep all 58 original workbooks and reserve 20 places for a new random sample. Use up to 42 places for other previously examined papers. A paper with multiple files or multiple analyses uses one place. Rotate earlier papers out of the active set while preserving their scores, identities and exposure history privately. Synthetic tests do not consume paper places. Keep all older image, workbook, formula and control studies in the archive and identify any measure without a current rerun.

Freeze eligibility, versions, limits, case order and scoring before opening the new targets. Draw the 20 papers once without replacement from the complete eligible, previously unseen pool. Exclude earlier sources and repackaged copies. Save the seed, pool digest and chosen order privately. Use the same input bytes and criteria for each version. Include all 20 in the first-pass denominator, including timeouts, failures and unscorable papers. Do not draw replacements. Keep previously seen cases, additional analyses and post-review recoveries out of the first-pass result.

## Verify the report before publication

Run these checks in a checkout with Python 3.12. The first command verifies the archived scores and the fixed report. The second checks the public release panels. The third tests rejection of missing rows, altered denominators, extra version columns and inconsistent repeated results.

~~~sh
python benchmarks/check_scores.py
python benchmarks/v0.7/check.py
python benchmarks/matrix_tests.py
~~~

To reproduce the fixed tables, write the HTML to a new file and export to a new directory. The optional browser export uses Playwright and Chrome.

~~~sh
python benchmarks/release_matrix.py v0.7 --render fixed-preview.html
node benchmarks/export.cjs fixed-preview.html fixed-preview
~~~

For a new release, start from the complete list of IDs and case counts. Preserve prior counts, change only the current-version measurements and verify the external component pins. Check the rendered percentages, denominators, links and image dimensions. Inspect each figure at reading size. Register the reviewed version and checksum last. The public checks compare aggregate artifacts. An independent rerun of the source-level assessment requires the retained private evidence.
