"""Offline HTML review queue with stable evidence IDs and a separate decision ledger."""

import json
from collections import Counter
from html import escape

from priorities import ORDER, label, make_queue, short_context, tier


def advice(test):
    if "RNG" in test or "stream" in test:
        return "Check declared simulation, imputation, jitter, bootstrap and example data. Replay the original sequence in an independent process."
    if "registration" in test or "plane" in test:
        return "Check shared controls, inset, serial sections, overlays, text, scale bars and channel reuse. Confirm against original pixels."
    if "reporting" in test:
        return "Read the original typography. Verify units, rounding, model, tails, degrees of freedom and multiplicity."
    if "overlap" in test:
        return "Check common source, subset export, shared libraries, lane splitting, channel mapping and sample identities."
    if "blot" in test:
        return "Check true lane boundaries, disclosure and uncropped scans."
    return "Trace to raw values. Check labels, derived columns, units, paired data, shared controls and repeated exports."


def worklist(out, groups, lookup):
    """Make a navigation view. No external scripts, requests or saved decisions."""

    def e(v):
        return escape(str(v))

    import re

    def shorten(text):
        return re.sub(r"^(?:.*[/\\\\])", "", str(text).split("::", 1)[0]) + (
            ("  ·  " + str(text).split("::", 1)[1]) if "::" in str(text) else ""
        )

    elements = [
        """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'">
<title>Review groups</title><style>
*{box-sizing:border-box} body{max-width:1080px;margin:0 auto;padding:28px;color:#172c41;font:16px/1.46 system-ui}
h1{letter-spacing:-.9px;line-height:1.1;margin:13px 0 6px}h3{margin:8px 0}p{margin:6px 0 14px}
a,small,strong{color:#036764} small{font-weight:600} .toolbar{position:sticky;top:0;background:white;z-index:2;padding:14px 0 12px;display:flex;gap:10px;flex-wrap:wrap}
input,select{padding:10px 13px;font:inherit;border:1px solid #aabcc3;border-radius:6px;max-width:100%}
input{flex:1;min-width:185px}summary{cursor:pointer;padding:17px 0;line-height:1.5}summary b{font-size:18px}
details{border-top:1px solid #c9d7dd;overflow-wrap:anywhere}details[open]{padding-bottom:20px}
.hint{color:#78521a}.secondary{color:#476074;font-size:14px}.value{background:#fff1aa;padding:2px 6px;margin-right:5px;display:inline-block}
img{width:100%;height:auto}pre{white-space:pre-wrap;background:#f3f6f7;padding:14px;font-size:14px}
#count{padding:5px 0 14px}.ids{font:13px/1.6 monospace;word-break:break-all}.none{padding:30px 0;font-weight:600}
</style><body><small>SCIENTIFIC FORENSICS &nbsp; / &nbsp; PRIVATE WORKLIST</small>
<h1>Which measurements need checking?</h1>
<p>Each row previews the first check in a group. Open it to see the other locations. Confirm group labels and expected reuse in the original files.</p>
<a href="index.html">All machine observations</a> &nbsp; · &nbsp; <a href="queue.json">Grouped JSON</a> &nbsp; · &nbsp; <a href="audit.json">Inputs and coverage</a>
<div class="toolbar"><select id="filter" aria-label="Inspection category"><option value="">All inspection categories</option>"""
    ]
    if (out / "prism-map.html").is_file():
        elements[0] = elements[0].replace(
            '<div class="toolbar">',
            ' &nbsp; · &nbsp; <a href="prism-map.html">Prism graph links</a><div class="toolbar">',
        )
    for i, k in enumerate(ORDER):
        elements.append(f'<option value="{i}">{e(k)}</option>')
    elements.append(
        '</select><input id="find" type="search" aria-label="Find a signal" placeholder="Search file, group, marker, cell or ID"></div><div id="count" role="status"></div>'
    )
    for g in groups:
        h = lookup[g["ids"][0]]
        locations = h["locations"]
        f = "   ↔   ".join(shorten(k) for k in locations[:2])
        if len(locations) > 2:
            f += "  + " + str(len(locations) - 2) + " more"
        hint = g.get("nearby_text_unverified")
        values = h["details"].get("first_values", []) or h["details"].get("first_a", [])
        elements.append(
            f'<details class="item" data-tier="{ORDER.index(g["queue"])}"><summary><b>{e(g["first"])}</b><br><span class="secondary">{e(f)}</span>'
        )
        if hint:
            elements.append(
                '<br><span class="hint">Check nearby labels · ' + e(hint) + "</span>"
            )
        elements.append(
            "<br><small>"
            + e(g["queue"])
            + " &nbsp; / &nbsp; "
            + str(len(g["ids"]))
            + " observation"
            + ("s" if len(g["ids"]) != 1 else "")
            + "</small></summary>"
        )
        if values:
            elements.append(
                "<p>First values in this comparison</p>"
                + "".join('<span class="value">' + e(v) + "</span>" for v in values[:8])
            )
        elements.append(
            "<p>"
            + e(advice(h["test"]))
            + '</p><div class="ids">'
            + e(", ".join(g["ids"]))
            + "</div>"
        )
        if h.get("image"):
            elements.append(
                '<img loading="lazy" alt="Registration evidence" src="'
                + e(h["image"])
                + '">'
            )
        elements.append(
            '<p class="secondary">First observation in this group. Check each ID before grouping decisions.</p>'
        )
        if len(g["ids"]) > 1:
            elements.append(
                "<details><summary>Show each location in this group</summary>"
            )
            for identity in g["ids"]:
                member = lookup[identity]
                evidence = member["details"]
                excerpt = " · ".join(shorten(v) for v in member["locations"])
                detail = short_context(member) or str(evidence.get("rule", ""))
                elements.append(
                    "<p><b>"
                    + e(identity)
                    + "</b> "
                    + e(label(member))
                    + "<br>"
                    + e(excerpt)
                    + '<br><span class="hint">'
                    + e(detail)
                    + "</span></p>"
                )
            elements.append("</details>")
        elements.append(
            "<pre>"
            + e(
                json.dumps(
                    dict(
                        id=h["id"],
                        test=h["test"],
                        locations=locations,
                        details=h["details"],
                    ),
                    ensure_ascii=False,
                    indent=2,
                )
            )
            + "</pre>"
        )
        elements.append("</details>")
    elements.append("""<p id="nothing" class="none">No matching groups. Check source coverage and filters.</p>
<script>
const list=Array.from(document.querySelectorAll('details.item'),el=>[el,el.textContent.toLowerCase()]);
const q=document.getElementById('find'), f=document.getElementById('filter');
function change(){let n=0; const words=q.value.toLowerCase().trim().split(/\\s+/);
for(const [el,s] of list){el.hidden=(f.value!==''&&el.dataset.tier!==f.value)||words.some(w=>!s.includes(w));n+=!el.hidden;}
document.getElementById('count').textContent=n+' of '+list.length+' groups shown';
document.getElementById('nothing').hidden=Boolean(n);}
f.onchange=q.oninput=change;change();
</script></body></html>""")
    (out / "worklist.html").write_text("".join(elements))


def publish(out, d):
    def esc(x):
        return escape(str(x))

    def pretty(x):
        return (
            "<pre>"
            + esc(json.dumps(x, ensure_ascii=False, indent=2, default=str))
            + "</pre>"
        )

    cnt = Counter(h["test"] for h in d["signals"])
    queue = make_queue(d)
    (out / "queue.json").write_text(json.dumps(queue, indent=2))
    lookup = {h["id"]: h for h in d["signals"]}
    worklist(out, queue, lookup)
    hits = [lookup[i] for g in queue for i in g["ids"]]
    totals = Counter(g["queue"] for g in queue)
    ledger = [
        dict(
            id=h["id"],
            status="unreviewed",
            claim="",
            verification="",
            alternative="",
            impact="",
            resolution="",
        )
        for h in d["signals"]
    ]
    (out / "review.json").write_text(json.dumps(ledger, indent=2))
    (out / "summary.md").write_text(
        "# Scientific integrity screen\n\n"
        + f"{len(d['inputs'])} files · {len(hits)} screening observations · {len(d['gaps'])} recorded limitations\n\n"
        + "Group related signals. Record reporting errors, unresolved causes, possible fabrication and possible falsification separately in the linked review. No automatic attribution of intent. Start with worklist.html. Review index.html and audit.json before interpretation.\n\n"
        + "## Where to start\n\n"
        + "\n".join(f"- {k} · {totals[k]} review groups" for k in ORDER)
        + "\n\nReview groups help navigate overlapping hits. They are not independent findings. See queue.json.\n\n"
        + "\n".join(f"- {k} — {v}" for k, v in cnt.items())
        + "\n\n## Limitations\n\n"
        + "\n".join("- " + str(g) for g in d["gaps"])
    )
    head = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Scientific integrity screen</title><style>
body{margin:40px auto;padding:0 4%;max-width:1060px;background:#f6f8fa;color:#16324a;font:16px/1.5 system-ui}
header{border-top:5px solid #00776c;padding:14px 0}h1{letter-spacing:-1px;margin:5px 0} small,a{color:#00675d}
aside{background:#fff3df;padding:14px;border-left:4px solid #a50} details{border:1px solid #dae2e7;background:white;border-radius:7px;margin:9px 0;padding:12px;overflow-wrap:anywhere}
summary{cursor:pointer}pre{font-size:13px;white-space:pre-wrap;background:#f2f6f9;padding:10px}img{width:100%}
button{background:#e2efee;border:1px solid #adcac7;color:#164343;padding:6px 10px;margin:2px 4px 3px 0;border-radius:5px;cursor:pointer}
button:hover,button:focus{background:#cde4e0}input{margin-top:12px;padding:12px;width:95%;font:inherit}b{color:#00776c}p{max-width:88ch}</style>
<header><small>SCIENTIFIC FORENSICS &nbsp; / &nbsp; LOCAL REVIEW</small><h1>Evidence queue</h1>"""
    sections = [
        head,
        f"{len(d['inputs'])} files &nbsp; · &nbsp; {len(hits)} screening observations &nbsp; · &nbsp; {len(d['gaps'])} limitations</header>",
        "<aside>Observations include routine summaries and can overlap. Neither their count nor an empty screen establishes research integrity. Verify the source and claim. Record the mechanism, evidence of creation, evidence of alteration and impact separately. Use scripts/check with --init-issues outside this run.</aside>",
        '<p><a href="worklist.html"><b>Open grouped worklist</b></a> &nbsp; · &nbsp; <a href="audit.json">Machine record</a> &nbsp; <a href="review.json">Decision ledger</a></p>',
    ]
    if (out / "tables/scan.json").exists():
        sections.append(
            '<a href="tables/scan.json">Detailed table evidence</a> · <a href="prefilter.json">Filter context</a>'
            if (out / "prefilter.json").exists()
            else '<a href="tables/scan.json">Partial table output</a>'
        )
    for title, key in [
        ("Limitations", "gaps"),
        ("Coverage", "coverage"),
        ("Source inventory", "inputs"),
        ("File aliases", "staged_aliases"),
        ("Parameters", "args"),
    ]:
        sections.append(
            "<details><summary>" + title + "</summary>" + pretty(d[key]) + "</details>"
        )
    sections += [
        "<h2>Where to start</h2><p>Open the original measurements first. A match in a shared reference, a unit conversion or a disclosed simulation can be expected. Each group still needs review.</p>",
        "<p>"
        + " · ".join(esc(k) + " (" + str(totals[k]) + ")" for k in ORDER)
        + "</p>",
        '<p><a href="queue.json">Grouped review index</a> · Counts describe navigation groups, not independent findings.</p>',
        "<h2>Review by check</h2>",
        '<div><button data-key="">All</button>'
        + "".join(
            '<button data-key="'
            + esc(k)
            + '">'
            + esc(k.replace("_", " "))
            + " · "
            + str(v)
            + "</button>"
            for k, v in cnt.items()
        )
        + "</div>",
        '<input type="search" id="q" placeholder="Filter by test, source or evidence ID" aria-label="Filter evidence">',
    ]
    if len(hits) > 1500:
        sections.append(
            "<p>Preview limited to 1,500 signals. All records are in audit.json.</p>"
        )
    for h in hits[:1500]:
        sections.append(
            '<details class="hit"><summary><b>'
            + h["id"]
            + "</b> &nbsp; "
            + esc(label(h))
            + " <small>"
            + esc(ORDER[tier(h)])
            + " · "
            + esc(h["test"])
            + "</small>"
            + (
                "<br><small>Nearby text, verify in source · "
                + esc(short_context(h))
                + "</small>"
                if short_context(h)
                else ""
            )
            + "<br><small>"
            + esc(" · ".join(map(str, h["locations"])))
            + "</small></summary>"
        )
        if h["image"]:
            sections.append(
                f'<img loading="lazy" alt="Aligned source and target" src="{h["image"]}">'
            )
        sections.append(
            pretty(h["details"]) + "<p>" + advice(h["test"]) + "</p></details>"
        )
    sections.append(
        """<script>const q=document.querySelector('#q');document.querySelectorAll('button').forEach(btn=>btn.onclick=()=>{q.value=btn.dataset.key;q.oninput()});q.oninput=function(){for(let el of document.querySelectorAll('.hit'))el.hidden=!el.textContent.toLowerCase().includes(this.value.toLowerCase())}</script></html>"""
    )
    (out / "index.html").write_text("".join(sections))
