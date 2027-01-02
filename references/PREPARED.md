# Check prepared evidence

For an individual paper, use this alongside the ordinary scanner. First save the independent observations required by [AI review](AI-REVIEW.md). Review the whole reader packet for both image reuse and numerical discrepancies. Preserve that first pass even if the scanner is silent.

## Prepare the inputs

Save a private JSON file outside the cleared reader directory. Record exact source locations and transcribe printed values before calculating anything. Use native pixels from the original images. Check small or rotated labels against a high-resolution rendering of the original PDF. Keep the rendering and source page traceable. Record omissions. This example uses fictional inputs.

```json
{
  "images": [
    ["a.png", "Figure 1 A", "field", 0, 0, 240, 180],
    ["b.png", "Figure 2 B", "field", 0, 0, 240, 180]
  ],
  "numbers": [
    ["Table 1", "parts", "baseline", [20, 9, 11]],
    ["Results", "dimension", "peak signal", ["amplitude", "mV"]],
    ["Figure 3 y", "dimension", "peak signal", ["amplitude", "μV"]]
  ],
  "linked": [
    ["Results", "count", "categories", [3]],
    ["Figure 4", "items", "categories", ["A", "B", "C"]]
  ],
  "samples": {"0": ["control", 20], "1": ["control", 21]},
  "figures": ["a.png", "b.png"],
  "supplements": ["supplement.pdf"],
  "coverage": "Identify all sections examined and anything unreadable."
}
```

Use paths relative to the reader directory. Use an empty list for images or numbers when unavailable. Omit figures and supplements together if no full-figure comparison applies. The command compares each listed complete figure to each page of the listed supplements. It does not search for missing files.

For images supply the file, panel label, type (field, band, well or other) and integer left, top, right, bottom coordinates. Right and bottom are exclusive. Separate individual microscopy fields and wells. Keep the lanes of each experimental group together per protein. Include comparable fields across figures and supplements. Map sample sizes to zero-based panel indices only when explicitly printed. A shared control may be appropriate.

Each numerical row holds location, kind, group and data. Reuse a group only for the same population, quantity and context. Keep IDs, categories and binary codes separate from continuous measurements. Include repeated claims, treatment doses, graph endpoints, axis signs, complete plotted lists and independent calibration details. Check the extracted values against their sources.

| numbers kind | Data |
| --- | --- |
| measure | [value, unit] |
| dimension | [property, printed unit] |
| parts | [printed total, component, component, ...] for a complete breakdown |
| percent | [count, denominator, printed percent] |
| axis or series | At least three linear tick values in visual order or ordered times in a single series |
| range | [lower, upper] |
| table | [a, b, c, d, P] for a complete 2 by 2 table in row order |
| column | [xlsx file, sheet, column letter, role, first row, last row]. Only the role measurement enters duplicate testing. Use id, category or binary otherwise. |

| linked kind | Data |
| --- | --- |
| count, items or parts | [reported count], a complete list of distinct category labels, or component values **without** a total |
| unit | [printed unit]. Include the property in the group name. |
| axis | At least three equally spaced linear tick labels in order |
| repeat and span | [frequency, unit] in Hz, kHz, MHz or GHz and [left, right, full intervals, unit] in ns, us or ps for the same periodic signal |
| massdose | [amount, mass unit, body mass, mass unit] in kg, g, mg, ug or ng |
| lanes | [list of labels, independently counted visible lanes] |

## Run and reconcile

```sh
./scripts/prepared /case/reader /case/records.json /case/prepared.json
```

On Windows use the skill environment's Python with scripts/prepared.py and the same three arguments. Use a new output outside the reader directory. Preserve the input hashes. Exit 2 signals gaps. Check all gap fields and any omitted comparisons in counts. Pair search can be expensive. Under a time limit, charge all scanner stages to the same paper budget. Report any unfinished work.

Review active and secondary pairs as lists of zero-based indices into hits. Secondary pairs have support confined to small corners of both fields, often printed annotations. Check these when a corner could contain real data. Weak proposals are unconfirmed. For numbers and linked, use the row indices in their respective input lists. Extra checks compare printed sample sizes around matched fields, unit prefixes and full figures against PDF pages. A unit change may be a valid conversion. Verify the magnitude and the source.

Resolve each first-pass concern and each meaningful scanner lead against original evidence. Record the location, relation, supporting details, contrary evidence, source of discovery and decision. Keep AI-only findings when independently supported. A scanner miss is a reason to investigate coverage. Separate a missing input from a rejected match or absent rule. For a new detector, test the underlying relationship on a documented example, unrelated controls and previously detected cases. Keep development tests separate from the original results.

## Review extended candidates in v0.27

The same prepared command runs these checks automatically. Supply the following where available, using only cleared reader inputs. Record missing material in coverage.

- Add an optional "article" with the relative path to a UTF-8 or BOM-marked UTF-16 text extract. Preserve the article or PDF page reference. This enables mouse dose denominator and repeated response-rate checks. In linked, use rows such as ["Methods treatment", "massdose", "agent A", [2, "mg", 20, "g"]]. Different drugs can have different doses.
- Add optional "charts" as a list of relative figure paths. These need no supplementary PDF. Charts, figures and panel source images are checked for repeated colored bars. Compare axis ranges, error bars and normalized controls. Identical heights alone cannot establish reuse.
- For lane counts, start the band label and linked location with the same panel ID, for example "3d". Use ["3d loading control", "lanes", "series A", [["0","1","2","3","4","5"], 6]]. Check the reported peak positions against each lane. A mismatch alone cannot tell which label is incorrect.
- For adjacent current axes, use numbers rows with locations "3a" and "3b", kind "dimension" and values ["current","mA"] or ["current","A"]. Include a "3a y" axis row with printed ticks. Compare measurement conditions before inferring a prefix error.
- For timing, use a figure name such as Fig3.png, linked ["Results F3","repeat","pulse",[250,"MHz"]] and numbers ["3a ns","axis","delay",[-8,0,8]]. Manually count intervals. A panel can be misidentified or half-spacing can be measured.
- For a rendered supplemental well, use derived/name-3.png for page 3, with the whole uncropped page and a single corresponding PDF in supplements for high resolution verification. Keep the mapping in coverage.

If article decoding fails, the other results are saved with an article gap. Fewer than three ticks produce a numberGaps entry because spacing cannot be checked. Two endpoints can still supply a span. Exit code 2 indicates partial coverage. Inspect the output before retrying.

Read extended.leads, extended.counts and extended.gaps. Use zero-based image indices. For strip and well matches rotate the second crop counterclockwise by the reported angle. For verified well links the angle goes from first to second. For shifted fields the reverse flag swaps source and target. Verify interior features independently of annotations. Review candidates in groups, check all distinct pairs, and explicitly list any remaining coverage gaps. Do not present candidate counts as verified findings. Keep the first-pass record and give the evidence for decisions on uncertain matches.
