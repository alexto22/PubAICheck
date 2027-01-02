# Write the concern in plain English

Use this after the evidence review. In a blind audit, seal findings before reading examples. Keep examples, notices and prior explanations outside the blind packet. Apply these principles in the reader’s language. Keep the original speaker and the degree of certainty.

Start with [the spoken examples and checks](VOICE.md). Follow the full worked example there for the opening, explanation and limits. It takes precedence over earlier examples for wording. Keep the source check and exact scientific names in the explanation even when you simplify the opening. Read [the editing exercises](PRACTICE.md) before drafting. Use [the source comparisons](SOURCES.md) as reference only. The title must identify the issue, the exhibit must let the reader check it, and the close must say what remains unknown or what would resolve it. When two groups have the same count, repeat the group name. When a subtotal belongs to a larger total, say so explicitly. Never suggest a specific mistake solely because records are missing.

Start with the first finding. Add a linked guide only when navigation needs it. Check the displayed page numbers against the viewer and test every link. Inspect label margins at reading size, especially where adjacent panels meet. Use flexible lengths. Do not repeat the headline as a closing sentence.

## Start where the reader is looking

Imagine a colleague has the paper open. Show them the one thing they can point to. Name the two groups, the value or detail that differs, and the conclusion that depends on it. Speak naturally in connected sentences. Skip scripted exchanges, invented speakers, unanswered questions and stock endings. Keep useful technical terms. Explain what they measure in the sentence where they matter.

1. Read the observation, the countercheck, the limits and the consequence together. Decide what remains unresolved. Put that concern in the headline. A correct calculation can coexist with an unsupported conclusion. Put the successful check in the body. If the evidence resolves the concern, lead with the resolution. If nothing qualifies, report coverage and gaps.
2. Use the subtitle to locate the evidence or add the comparison. In the first two sentences, give the exact figure, group or cells and one detail another reader can check. For a count, say what was counted. For a percentage, give the denominator. For an estimate, say where you read it.
3. Explain why it matters in one concrete sentence. If two explanations still fit, give the ordinary alternative beside the concern. Never infer intent. Separate what changed in the data from what changed in a label or interpretation.
4. In private, identify the smallest record that would settle the question. Keep requests out of public reader copy. Preserve independent findings and order them by consequence. Do not turn a missing input into an accusation.
5. Show one comparison per exhibit. Keep the original and any marked or transformed view together. Preserve labels, axes, scale, orientation, colours and surrounding context. For tables, include headers, row numbers, exceptions and the total checked. For code, give the version, exact inputs and observed output. Reopen each saved page, check that the marks support the words, and remove orphan captions.

## Before handing it over

Run the page-by-page checks in [VOICE.md](VOICE.md) after drafting. Use log2, e.g. log2 fold change, when the font does not support subscripts. Prefer plain digits for numbered scales. Check for missing glyphs and clipped or repeated lines in the rendered output. The optional source excerpts are background only. All necessary writing guidance is bundled.

Read the titles alone. Could someone tell what needs attention without the paragraphs? Read each page aloud once. Replace jargon, vague pronouns and repeated conclusions. Can a colleague locate the evidence and tell how far it goes? If the title could still sound reassuring while the last sentence raises the main problem, rewrite it.

Compare with [worked examples](EXAMPLES.md) and [NoFake’s three bilingual examples](NOFAKE.md). Do not import case facts. When using an issues JSON file, run the local Python interpreter on `scripts/check_report_titles.py path/to/issues.json` from the skill root before export. Review every warning in context. The script catches common English wording patterns only. It never changes a finding or a verdict. For other formats and languages apply the same checks by hand.
