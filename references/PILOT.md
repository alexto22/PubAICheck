# Keep exploratory fits separate from source-level replays

The optional extensions pass reads pinned visible spreadsheet or text blocks.
It uses the existing 27 default seeds and 5489 with NumPy RandomState normal
and uniform draws starting at zero. It searches 36,000 windows at most and
stops at 200 records. The original passes retain their budgets. The extra pass
costs additional time. Use extensions.json for addresses, coefficients, errors,
one-draw shifts and neighboring seeds. Run verify.py on its directory to repeat
the computation. Keep original absolute paths and the same dependencies.

* Ordered runs have 12–64 values. A single reader-visible empty position may
  separate runs of at least five. Hidden cells and text cannot bridge a gap.
  Cached empty cells do not establish why a value is absent. Never impute one.
* Sorted searches compare whole runs and sliding lengths 16, 24, 32, 48 and
  64 where they fit. The cells list follows rank, not acquisition order.
  first and last bound the tested window within range. Sorting destroys order
  information. Nested hits for the same generator and seed are folded.
* The existing 0.9995 fluctuation threshold nominates affine fits only. It
  has no probability interpretation here. For a short ordered run below the
  existing relative span limit of 1e-10, test all references directly. Require
  eight distinct values. Check feasibility of a common slope and intercept
  by intersecting all pairwise slope intervals. Use the observed decimal grid
  or a 16-significant-digit export bin, whichever is wider, plus one floating
  point spacing for arithmetic. This is a sensitivity model, not a known export
  rule. Report the centered intercept relative to base. Check the original
  precision before interpreting. Controls are shape correlations, not proofs.
* For rectangular blocks of up to 4,096 values, 12 or more rows and 2–64
  columns, test both traversal orders. Also test removal of a regular first
  axis when at least two columns remain. Require each column to pass the
  correlation screen. Fit each column separately and inspect every residual.
  All values participate in fitting. Independent verification needs new data.
* Optional --trials N permutes each extracted vector or matrix rows using a
  fixed seed of zero. This diagnoses order sensitivity in the added pass only.
  Whole-vector sorted hits survive permutations by design. Duplicated and
  overlapping blocks are dependent. Use independent negative packets through
  the whole driver to assess alert burden. Do not report a global P value.
* For failed native template checks at unit scale, repeat the same detail,
  shift and tile tests after Gaussian smoothing (5 by 5, sigma 1 pixel).
  Require the native 0.974 intensity gate and reject new matches with the
  existing native layout warning. Original alerts remain visible. The filter
  cannot identify acquisition history or decide whether reuse is legitimate.

## Verify registrations outside shared artwork

A cross-image registration with weak background support gets an independent
check on its aligned eight-bit previews. We mask common sharp outlines with
a five-pixel margin. This is a contrast mask, not a semantic classifier.
We only reject a proposed transform when both residual image fields vary,
at least half the overlap remains, absolute whole-field and high-pass
correlations are below 0.30, and no informative tile or overlapping texture
window supports the match at 0.68. The latter is the existing registration
correlation gate. The lower cutoff conservatively retains uncertain matches.
Interpolation can attenuate edges, so a common edge needs half-scale local
contrast in one plane and quarter-scale in both. At least 64 edge pixels,
4,096 overlap pixels and 256 valid pixels per local test bound small-sample
decisions. The noise check uses 32-pixel windows every 16 pixels. These
settings were developed with synthetic images. Recheck other resolutions,
heavy compression and very small local matches manually.

Inspect audit.json under coverage.vision.outline_checks for the first 200
rejected transforms, their geometry and residual support. The total counts
transforms, and can include several hypotheses per pair. A different
registration may still pass. A rejected proposal cannot rule out local
reuse, and a retained alert cannot establish a common acquisition.

## Check accidental numerical leads across the workflow

Run python scripts/null_workbooks.py NEW_FOLDER --trials 60 --jobs 1.
One independent simulated workbook is one trial. A single RNG lead at any
checked stage counts as a positive workbook. This includes preliminary
fits. The exact one-sided 95% binomial upper limit applies only to the
specified eight-sheet synthetic distribution and executed budgets. Report
coverage limitations. Do not transfer this rate to larger searches or
papers. Report sorting, correlated data, coarse rounding and legitimate
simulations separately. Never use global significance language for an
individual lead. An independent reviewer must still check original values,
labels and plausible explanations before escalation.
