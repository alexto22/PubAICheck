# Keep the same four benchmark figures across releases

For release reports only. Keep scoring keys and past results out of blind review contexts. The [approved matrix](../assets/benchmarks/matrix-v0.5.csv) preserves the original counts, labels, order and denominators. The first three figures cover 11 sets, 24 measures and 2,782 cases. The last figure reuses cases from sets 06 and 08. Never pool these rows into a single accuracy score.

1. [Published workbooks](../assets/benchmarks/workbooks.png) covers five trials. Sets 01–03 used successive development builds. Only set 04 tested the full v0.5 workflow. Keep the original blind result, including the partial match. Label later runs on known workbooks as regression tests. Report new blind sets separately.
2. [Detection capabilities](../assets/benchmarks/recovery.png) covers nine recovery measures. Keep all misses and ties. Crop recovery requires correct alignment. An alert alone earns no credit.
3. [Control alerts](../assets/benchmarks/controls.png) preserves ten measures before manual review. Keep initial and fresh fields separate. Shared artwork can trigger a match.
4. [Competitor comparison](../assets/benchmarks/external.png) covers six rows using the same inputs for both versions, PubBug and the Metascience ordered matcher. Keep the 405 intact targets separate from the 27 gaps. The two subsets partition the 405. The 270 unlabeled targets and 270 unrelated rows come from set 08. Retain the pinned components, budgets and scoring rules in the [release methods](https://github.com/alexto22/PubpeerCheck/blob/main/BENCHMARKS.md). Show new tools, changed settings and exploratory tests separately.

## Add a release column

Use a new CSV with the exact id and cases columns from the approved matrix. Append version headers such as v0.6, newest first. Carry forward every previously added column unchanged. Enter integer counts. Leave untested cells empty. Keep zeros for measured zeros only. Store the reviewed input and its supporting run records with each release. Before publication, compare every historical column with its last published file. Keep new datasets and metric changes in a separate, explicitly versioned supplement.

From the skill root, validate the baseline with the first command. Use the second to preview new scores. Omit --columns to reproduce the approved figures.

~~~sh
python3 scripts/benchmark_matrix.py
python3 scripts/benchmark_matrix.py --columns next.csv --html matrix.html
~~~

In the GitHub checkout, run the following checks. The optional export uses Node and Playwright. Set CHROME_PATH for a local Chrome executable. The approved images used Chrome on macOS with system fonts.

~~~sh
python3 benchmarks/check_scores.py
node benchmarks/export.cjs matrix.html new-figures
~~~

Inspect all four images before publication. Preserve the white background, thin horizontal rules, left alignment, bold names, italic definitions and counts, one decimal place and original set numbers. Highlight a sole best result in blue for the newest version or gray for another column. Leave ties and unranked rows white. Keep the newest version on the left, expand the table for added columns and retain v0.5 and v0.4. Use the same four figures in the release summary. Archive each release separately. Keep the approved files and their independent checksum intact.
