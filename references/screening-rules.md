# Treat screening matches as leads for review

These checks have synthetic regression coverage. Their real-world sensitivity and false-alert rates remain unknown. Keep the original signal IDs and review the original source. Never infer intent, authorship or the probability of fabrication from a match.

## Short repeats require order evidence across different columns

The audit compares contiguous numeric spans of at least five cells in different columns of the same table. It searches both aligned and displaced windows of four, five, six or eight cells using stored numeric values and values rounded to three, two or one decimal places. Six further patterns each allow a single differing interior position in eight cells. A word must have at least four distinct retained values and cannot be monotone. A single shared value never qualifies.

The conditional null holds the earlier column fixed and shuffles the later span without replacement. For each retained position, multiply the remaining count of the requested value by the reciprocal of the remaining span length. Use counts at the tested precision. For a skipped position, integrate over its value by leaving it out of the word. Requiring an actual difference there makes the check conservative.

Count every possible pair of starts across eligible columns for each width, skipped position and precision before checking the observed words. Multiply the conditional probability by that total across scanned tables and by two to reserve half the review threshold for the separate stream checks. Report leads at adjusted P ≤ 0.05. The technical record includes the target span, counts, adjustment factor, precision and related overlapping comparisons. The lowest adjusted P supplies the lead for overlapping windows on the same column pair and displacement.

The search retains at most 30,000 numeric cells in whole spans, 12 prior starts per word, 50,000 candidate comparisons and 100 resulting groups. Read the short column matches section of audit coverage for omissions. Short, mixed or heavily repeated columns can escape this check.

## Embedded streams use separate fitting and checking positions

Open fields/streams.html for cell locations, model parameters and shared draws. The separate fields.json ledger retains the full search scope and other model families.

The fields stage checks contiguous values and every second, third or fourth cell. It uses the existing statistical reference index and a supplementary index for Python Random.normalvariate, Python Random.random and NumPy PCG64DXSM normal and uniform draws. The supplementary index uses 256 starting offsets for each common initializer. Its lookup can miss approximate shapes. It does not exhaust all possible algorithms or initializers.

The first eight values select and fit up to four reference prefixes per sign and transformation. Check the original scale, natural logs for positive data and successive differences. Predict the next twelve transformed values without refitting. For increments, nine source cells define the first eight differences. Inspect sample_cells for the actual positions because the displayed enclosing range can contain intervening cells. Tolerance and decimal places are on the transformed scale.

The conditional null shuffles the twelve check values given the fitting prefix and check multiset. Each prediction must match its own check value and admit no different value in that multiset. With tie counts m, the probability of the matching order equals the product of m! divided by 12!. Multiply by 4,096 candidate windows × three transformations × two signs × four selected references × two families. Keep adjusted P ≤ 0.05. Inspect embedded_streams in scope for truncation. Inspect stream_checks on existing records as well as standalone results, shared_draws for reused reference positions and overlapping_checks for repeated windows. Reuse supplies no independent confirmation. A shared reference can reflect simulation or an intentional common input.

Both calculations condition on the source ranges being appropriate for the stated shuffle model. Time trends, common design, ordering, dependence and selection of ranges after seeing data can invalidate that assumption. The adjustment covers these two new search families only. It provides no error guarantee across other detectors, papers or exploratory reruns. Neither score estimates the chance of an accidental single-number match. A rounding summary alone remains informational.

## Local image proposals require independent checks of texture

The field pass tests individual grayscale band candidates, separate RGB planes and local fields. It uses a low-frequency cosine hash to shortlist horizontal reflections and quarter turns. It checks intensity-normalized detail against shifted alignments on a 64 × 64 grid. It masks long straight rules and requires distributed texture. Bands also need texture agreement inside their dark cores. Check original resolution and confirm that the match survives outside annotations and common controls.

Read images.local_detail for proposal counts, skipped views, rejection reasons and up to 120 example decisions. The supplemental pass admits 32 views per kind per figure and 1,200 verification attempts per kind. Nearby views and repeated geometric alignments may share a panel group. Coordinates and transforms remain in panel_matches. A shared plane in a multichannel composite may be expected. Check images.context, acquisition labels, magnification and figure captions. Coordinates describe candidate windows, not pixel masks.

## Linked groups can support short sequences

Open fields/groups.html to review adjacent columns together. This implementation draws on the grouped searches, replicate checks and image review methods in [Audit Science](https://github.com/marcusbuffett/science-audit/tree/6d42d389aeefb50b8745a056ef9b52bcaf88a88b). PubAICheck uses its own search limits and verification rules.

For two adjacent columns starting on the same row, check 5–15 nonmonotone values against common statistical streams. Four cells fit each positive linear transformation. At least six further cells must match across the pair. Only one range may have a mismatch, at most one after fitting and only in a range of at least twelve values. Check successive draws with gaps of 0–64, adjacent phases of strides 2–12 or successive common seeds starting at offset zero. Draw positions must be disjoint within a shared stream. Three ordered numeric entries across adjacent columns of equal length can also suggest a header. Inspect every proposed exclusion against the original. This search has no calibrated probability. Multiple partner links may describe one sequence.

Shorter groups can also reach six check cells through a contiguous sequence of three six-cell columns or six five-cell columns with the same seed, using sequential draws without gaps or successive interleaved phases. Each group must match in full. When a full range and a header-excluded variant use the same ending draws, the full range retains the variant under alternative_boundaries.

The separate shared-pattern check groups aligned columns of 8–96 values by rank and rounded normalized shape of the last seven values. It requires three distinct scales, a nonmonotone ending, maximum residual at most 1e-8 of the range and earlier disagreement with the fitted map. Check for formulas, calibration and normalization. This observation supplies no seed attribution. See scope.linked_groups and scope.shared_tails for limits. Repeated columns with matching coordinate headers and absent final digits receive context cues in the review queue. The underlying evidence stays available.

## A second image search checks regions independently of the hash shortlist

Inspect images.regional_detail for proposals, skipped views, reasons and sample decisions. The search uses contours, panel boundaries and isolated bands. Per kind it admits up to 32 views per image and 192 overall, considers eight orientations and verifies up to 160 proposals using interior detail. Up to 32 failed texture checks per kind can receive an additional translation check on the common area. Displacements use the 64 × 64 comparison grid. Bands must also share surrounding fine texture. Review shared composite channels in images.context. A matching region may represent a legitimate common control.

## Interrupted runs require a fresh verification

Read coverage.json for running, awaiting verification, failed or verified stages. A surviving fields/unverified-partial.json records candidate matches and input provenance only. Do not promote it to a verified result. It disappears when the final ledger is ready to seal. Source checks, final verification and the existing stage limits still apply. The numerical index requires all six verified ledgers.

## Western blot rows in v0.16

The scanner checks short grayscale rows in the full figure, including stacked rows with a shared border. It compares lane order, local contrast, edges, shifts, reflections and small differences in scale. Two matching neighboring lanes must preserve spacing and order for a combined lead. The reported coordinates cover the supported span. Check the original full strip, background, adjacent lanes, labels, exposure, processing and possible shared controls before interpreting a match. A similar band shape alone does not demonstrate reuse.

The supplemental search accepts up to 80 regions per figure and 200 per scan, checks up to 240 candidate alignments and adds at most five leads. It skips figures above 12 megapixels. Inspect images.blot_rows and the image coverage gaps for limits. Existing field, strip and lane checks run separately. The measurements describe selected matches and are not significance tests.
