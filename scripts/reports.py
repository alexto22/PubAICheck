"""Offline HTML review queue with stable evidence IDs and a separate decision ledger."""

import json
from collections import Counter
from html import escape

from priorities import ORDER, label, make_queue, short_context, tier
from workbench import worklist
from verify import counted


def advice(test):
    if "RNG" in test or "stream" in test:
        return "Check declared simulation, imputation, jitter, bootstrap and example data. Replay the original sequence in an independent process."
    if "registration" in test or "plane" in test:
        return "Check shared controls, inset, serial sections, overlays, text, scale bars and channel reuse. Confirm against original pixels."
    if test.startswith("model /"):
        return "Verify row membership, external validation and the exact result cited. Treat a training diagnostic separately."
    if "reporting" in test:
        return "Read the original typography. Verify units, rounding, model, tails, degrees of freedom and multiplicity."
    if "overlap" in test:
        return "Check common source, subset export, shared libraries, lane splitting, channel mapping and sample identities."
    if "blot" in test:
        return "Check true lane boundaries, disclosure and uncropped scans."
    return "Trace to raw values. Check labels, derived columns, units, paired data, shared controls and repeated exports."


def publish(out, d, screening=None):
    def esc(x):
        return escape(str(x))

    def pretty(x):
        return (
            "<pre>"
            + esc(json.dumps(x, ensure_ascii=False, indent=2, default=str))
            + "</pre>"
        )

    total = " · ".join(
        (
            counted(len(d["inputs"]), "file"),
            counted(len(d["signals"]), "screening observation"),
            counted(len(d["gaps"]), "recorded limitation"),
        )
    )
    if d.get("args", {}).get("demo") is True:
        total = "Synthetic demonstration · " + total
    cnt = Counter(h["test"] for h in d["signals"])
    queue = make_queue(d)
    (out / "queue.json").write_text(json.dumps(queue, indent=2))
    lookup = {h["id"]: h for h in d["signals"]}
    worklist(out, queue, lookup, d, screening or {}, advice)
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
        + total
        + "\n\n"
        + "Group related signals. Record reporting errors, unresolved causes, possible fabrication and possible falsification separately in the linked review. No automatic attribution of intent. Start with worklist.html. Review index.html and audit.json before interpretation.\n\n"
        + "## Where to start\n\n"
        + "\n".join(f"- {k} · {counted(totals[k], 'review group')}" for k in ORDER)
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
<header><small>PubpeerCheck &nbsp; / &nbsp; LOCAL REVIEW</small><h1>Evidence queue</h1>"""
    sections = [
        head,
        total + "</header>",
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
