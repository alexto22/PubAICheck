# Evidence slides

Use the [three-page sample report](../assets/sample-report.pdf) as the default reference for audit PDFs after the evidence review. Match its proportions. Use the [writing guide](report-writing/GUIDE.md) for wording. State the finding in the headline. Use a short factual subtitle to identify the groups, time points or check. Avoid questions in both lines. Show the evidence, then explain what the reader can and cannot conclude. Put detailed checks last when needed. Adapt the number of pages to the case. The dimensions below apply to the widescreen slide template. Keep the sample separate from case evidence and blind review packets.

**Reader access is required.** Follow [the evidence boundary](../SKILL.md#reader-only-evidence) before using any example.

Make a local PDF, individual 1920 × 1080 PNGs and a ZIP of the PNGs. Use the audience's language. Link the PDF and ZIP and preview key checked slides inline where possible. Keep the technical audit, decision ledger and reproducible calculations alongside the deck, outside sealed scan outputs.

## Evidence and audience

- Use only reviewed findings. Group dependent hits. Lead with the clearest discrepancy that affects interpretation. State what agrees, what conflicts, and what could explain it. A difference alone cannot establish fabrication or intent. Keep unresolved coverage visible even if no candidate survives review.
- Respect the requested audience. Restrict claims and exhibits to materials a reader can access. Separate checks using the article alone from those requiring supplements or source data. Label any assumed availability. Exclude private history, correspondence, internal analyses and findings that depend on them. Recompute from eligible inputs.
- If a cover is needed, give the main finding, scope and key limitation. For each material issue use a single slide or split dense evidence across slides. Use a teal panel and evidence label, then a navy finding on one or two lines, keeping a question and its answer together and an italic teal statement giving context. Show the actual panel or source excerpt at left and a compact comparison or calculation at right. Identify the population, denominator, units, time, method and assumptions as applicable. Distinguish exact values from visual estimates and sensitivity checks. Use the reviewed consequence as the last line in bold teal. A statement is enough. Follow [the short report style](SHORT-REPORTS.md). Cite the figure and precise source location, including cells when useful. Avoid accusations and risk badges.
- Preserve original colours, aspect ratio, axes, labels, scale bars and relevant annotations. Never synthesize evidence. If there is no suitable graphic, use a wider evidence table or a short quotation. Avoid invented examples in the delivered deck.

## Clarity check

Write for someone seeing the figure for the first time. Lead with the concrete puzzle in everyday words. Name the group and point to the line colour, row or column. Give the two numbers in the same units. Show how to get from one to the other. If the difference depends on a condition, put it next to the comparison. Say whether the issue changes the main result, its exact size or only its reporting. Distinguish a missing observation from an observed negative outcome. Use plain explanations before terminology. Exclude methods-only questions from the entire deck, including appendices. Include a numerical conflict only when it bears on the underlying data or their representation. Keep the source footer for verification.

Read the slide without the footer. Can someone identify what to look at, why it seems surprising and what would settle it? Rewrite until the answer is yes. Avoid making the reader decode statistics, audit labels or abbreviations to understand the headline.

## Reusable local layout

Use `scripts/evidence_slides.py` with the [PubpeerCheck reporting environment](MAINTENANCE.md). Keep the case-specific builder in the case analysis folder. Import the helper from the installed skill via PYTHONPATH. Supply a new output directory. No case data belongs in the skill.

    from evidence_slides import Deck, nav
    deck = Deck(output_directory, document_title)
    deck.cover(label, title, subtitle, scope)
    deck.head(panel_and_sources, finding)
    deck.pic(source_pdf, crop, 40, 108, 450, page=1)
    deck.txt(520, 130, comparison_heading, 18, 'B', nav, w=400)
    deck.table(520, 175, [160, 120, 120], rows, hi=highlight_rows)
    deck.txt(520, 335, explanation, 16, w=400)
    deck.foot(takeaway, source_locator)
    deck.save()

Repeat head through foot per issue. Rows include a header at index zero. Crop is (left, top, right, bottom) in an aspect-preserving preview 800 pixels wide, or None for the entire source. Use explicit line breaks. Keep cover title, subtitle and scope to two lines each. Use one line for citations and custom Deck.head headings. With scripts/present, supply a continuous headline. Long headlines wrap across two lines. The exporter breaks after a question or balances a statement across both lines. Fit content by editing or splitting. Pass fonts=[regular, bold, italic] with local TrueType paths if needed.

For other tools, use a white 960 × 540 page, 40 pt margins and Arial. Use navy #102B44 at 31 pt bold for headings, teal #006865 at 12 pt for evidence labels and 18 pt bold for the takeaway. Body text is 15–17 pt #213B50. Use thin #B6C8CF table rules, right-aligned numbers and restrained #A44320 highlights. Place the italic 11 pt #506678 source line and page number at the bottom.

Reopen the saved PDF and inspect every PNG at reading size. Check table alignment, glyphs, overlaps, panel crops and source numbers against originals. Verify ZIP contents and audience boundaries. Fix and re-export before delivery.

## Default result presentation for individual findings

Use the concise visual structure of a scientific evidence post. Lead with a specific observation in one or two sentences. Name the panel, exact count or transformation, groups and time. Put the annotated original on the left and aligned original rows or a reproducible calculation on the right. Mark only the relevant feature with a fine orange circle or outline. Highlight corresponding values in pale yellow, keeping context rows, group headings, order, units and source coordinates visible. Use a white background, dark text and a short source footer. Label every crop, reformatting, estimate and added annotation. Never make a calculation look like an original worksheet. Link directly to the source. Do not reproduce social media UI, speculate about motives or repeat an allegation as fact.

One material point per slide, even for linked issues. Show the published reading beside the proposed alternative, with the best countercheck and the remaining limit. Separate explained reuse, confirmed errors, unresolved discrepancies, possible invention and possible misrepresentation. State the impact separately. Give brief chat takeaways plus the PDF for follow-up explanations. Keep detector details in the technical record.

## Layouts for individual findings

Start on the first finding. Skip a generic title slide. When an orientation page is necessary, give the answer there. Put a different issue on its own page even if both came from one article. A frequent reader question is “How do you know?” Answer it on the page. A claim about a reversed group needs both group names and the independent anchor visible before any proposed relabelling. Place uncertainty alongside the observation. Avoid general accusations or vague adjectives.

Use the layout helpers for source-based slides. Coordinates for excerpt are native image pixels, distinct from pic's legacy 800-pixel coordinates. Keep text and table values outside the screenshot. Label added marks and any reformatted or rounded contents.

    deck.head(article_and_panel, observation)
    deck.excerpt(png, native_box, 40, 145, 335, circles=[(cx, cy, rx, ry)])
    deck.grid(405, 165, widths, labelled_rows, highlight={(1, 1), (2, 1)})
    deck.takeaway(takeaway, [(label, publisher_url), (sheet_and_cells, data_url)])

A normalized overlay needs the original crops, group names, transformation and unaligned areas. A numerical match needs original row order, headers, values, exceptions, precision and independent units. Give a reference comparison if appropriate. For a generator, distinguish model fitting from predictions and show a failed control. Do not imply a probability of misconduct.

### Quality gate

Can a new reader identify the exact two things being compared, see the marked evidence, explain why the distinction matters and name the record needed to decide? Check the PDF and all separate images for crop fidelity, aspect, supported characters and legibility. Test links and extract digits to catch transcription errors. Keep caveats on the same page. Source links must survive when a PNG is detached through visible authors, year and exact locator. Use a neutral public comment only if requested. See the [draft template](../assets/comment.md).

## Make a deck without writing a Python script

Use the reviewed issues (JSON schema version 2) and the original scan. The first command writes a skeleton with the eligible issues only. It omits unreviewed, cosmetic, explained and internal cases. Set title, ISO date, scope and limitations. Fill in evidence for each page. Keep the main findings ahead of clarifications. A report with no eligible issue contains a scope page only.

```sh
./scripts/present /case/scan --issues /case/issues.json --init-plan /case/layout.json
./scripts/present /case/scan --issues /case/issues.json --plan /case/layout.json --out /case/illustrated
```

For each page adapt [the layout example](../assets/page-example.json). One page supports a single image, two labelled images, a comparison table, or one image and a table. The headline, observation, consequence, countercheck and limits come directly from the reviewed issue. Keep each item short. Never omit a material limitation to fit. Use the Python helper to split dense exhibits. Keep extra explanations in the technical record.

- Image boxes use native pixels. Mark a circle with [centre x, centre y, radius x, radius y] in the cropped image. Declare all annotations in captions. Preserve the original separately. Additional registered exhibits can use file, sha256 and origin from a checked comparison.
- Original inputs must match a scanned hash. Other sources including derived images need a sha256 and explicit origin. File paths are relative to the plan unless absolute. A table can use @B35-style cell references and a sheet name. These are read directly from the workbook without recalculation. Check caches and displayed precision. Other strings are literal. Label derived values and their independent calculation. Each row must contain the same number of entries. Keep widths within 520 points beside an image or 880 alone. Highlight [row,column] uses zero-based indices with the header in row 0.
- Each link uses a sources key with the public URL stored in record. Local reports can omit all links and put a short private locator in the footer. Keep patient and lab identifiers out of public material. If alternate fonts are needed, give the layout a fonts list of three absolute local TrueType paths.
- The launcher checks source integrity, issue selection, rendering and ZIP contents. Review the saved images visually. Keep provenance.json private. It can include local filenames. Nothing is uploaded.
