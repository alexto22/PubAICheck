"""Render a private, offline evidence worklist. Never save a review decision from HTML."""

import json
import math
import re
from collections import Counter
from html import escape
from statistics import fmean, pstdev

from priorities import ORDER, label, short_context, review_priority

LEVELS = ("High-confidence match", "Suspicious lead", "Informational")

HEAD = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'; form-action 'none'">
<title>PubAICheck · Evidence review</title>
<style>
:root{--ink:#142b40;--muted:#506376;--accent:#00675e;--line:#d5dfe5;--pale:#eef6f5;--amber:#7d4b12}
*{box-sizing:border-box}body{margin:0 auto;padding:0 32px 50px;max-width:1160px;background:#fff;color:var(--ink);font:16px/1.48 system-ui,sans-serif;overflow-wrap:anywhere}
nav,footer,.tools,.tabs,summary,.banner{display:flex;align-items:center;gap:12px}nav,footer{justify-content:space-between;flex-wrap:wrap}
nav{padding:22px 0;border-bottom:1px solid var(--line)}.brand{font-size:20px;font-weight:720;letter-spacing:-.75px}
.brand b{color:var(--accent)}.brand span{font-size:12px;letter-spacing:0;color:var(--muted);font-weight:500;margin-left:8px}
nav a,footer a{margin-right:15px;font-size:14px}a{color:var(--accent);font-weight:600;text-underline-offset:3px}
h1,h2,h3,p{margin:0}h1{font-size:clamp(27px,3vw,36px);letter-spacing:-1.1px;line-height:1.15;margin:22px 0 7px}h2{font-size:20px;margin:12px 0 8px}
.lead{color:var(--muted);max-width:84ch}strong{font-weight:650}.mono,.value,.id{font-variant-numeric:tabular-nums}
.metrics{display:grid;grid-template-columns:repeat(4,1fr);border:1px solid var(--line);border-radius:12px;margin:20px 0 14px}
.metric{padding:14px 19px;min-width:0}.metric+.metric{border-left:1px solid var(--line)}
.metric strong{font-size:25px;line-height:1.3;display:block}.metric small,small{font-size:13px;color:var(--muted)}
.note{color:var(--amber);background:#fff7e7;border-radius:8px;padding:11px 15px;margin:12px 0}
.context{background:var(--pale);border-radius:8px;padding:12px 15px;margin:12px 0}
.banner{font-size:14px;justify-content:space-between;flex-wrap:wrap}
aside>summary{font-size:15px;font-weight:610;color:var(--accent);padding:8px 0}
details>summary{list-style:none;cursor:pointer;justify-content:space-between}summary::-webkit-details-marker{display:none}
summary:after{content:"+";color:var(--muted);font-size:21px;font-weight:400;flex-shrink:0}details[open]>summary:after{content:"−"}
details[open]>summary{color:var(--accent)}details[open]>summary,summary:hover{background:#f7fafb}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}td,th{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top;font-size:14px}
th{color:var(--muted)}.panel{max-height:400px;overflow:auto}.panel li{margin-top:8px}
.toolbar{background:white;position:sticky;top:0;z-index:2;padding:12px 0 8px;border-bottom:1px solid var(--line)}
.tools{flex-wrap:wrap}input,select,button{background:white;border:1px solid #bbcbd4;color:var(--ink);padding:9px 12px;border-radius:8px;font:inherit;max-width:100%}
input{flex:1;min-width:195px}button{cursor:pointer}button:hover{background:#edf6f7}button:focus-visible,summary:focus-visible,input:focus-visible,select:focus-visible,a:focus-visible{outline:3px solid #418cd0;outline-offset:2px}
.tabs{flex-wrap:wrap;gap:6px;margin-bottom:10px}.tabs button{font-size:14px;font-weight:600;padding:6px 11px;border:1px solid transparent}
.tabs button[aria-pressed=true]{color:white;background:var(--accent)}
#count{color:var(--muted);font-size:14px;padding:9px 0 0}
.item{border-bottom:1px solid var(--line);scroll-margin-top:165px}.item>summary{padding:15px 4px}.summary{flex:1;min-width:0}
.label{font-size:18px;font-weight:650;letter-spacing:-.18px;line-height:1.34;display:block;margin:3px 0}
.where,.muted{color:var(--muted);font-size:14px}.eyebrow{color:var(--accent);font-size:12px;font-weight:700;letter-spacing:.05em;text-transform:uppercase}
.id{font:12px ui-monospace,monospace;color:var(--muted);margin-left:8px;letter-spacing:0}
.body{padding:0 4px 17px;display:grid;gap:10px}.body>*{min-width:0}
.body p{max-width:88ch}.cue{font-size:14px;color:var(--amber)}
.value{padding:10px 13px;border-radius:7px;background:var(--pale);display:block;white-space:pre-wrap}
pre,code{font:13px/1.5 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}
pre{padding:14px;border-radius:6px;background:#f3f7fa;max-height:390px;overflow:auto}
.body details>summary{font-size:14px;font-weight:630;color:var(--accent);border-top:1px solid var(--line);padding-top:6px}
.profiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(340px,100%),1fr));gap:16px}
.profiles h3{font-size:16px;margin:0 0 6px}.profiles svg{display:block}img,svg{width:100%;height:auto}figure{margin:0;max-width:900px}figcaption{color:var(--muted);font-size:14px}
footer{margin-top:30px;color:var(--muted);font-size:14px}.row{padding:12px 0;border-bottom:1px solid #e3eaed}
#nothing{padding:30px 0}
.row{scroll-margin-top:185px}.row:target,.item:target>summary{background:#edf7f6;box-shadow:inset 3px 0 var(--accent);padding-left:12px}
.anchor{font-size:13px;font-weight:580;display:inline-block}
.jump{margin-left:12px} [hidden]{display:none!important}
@media(max-width:700px){body{padding:0 16px 26px}nav{padding:14px 0;gap:6px}.toolbar{position:static}.metrics{grid-template-columns:1fr 1fr}.metric:nth-child(3){border-left:none}.metric:nth-child(n+3){border-top:1px solid var(--line)}.metric{padding:11px}.label{font-size:16px}.tabs button{padding:6px 9px}.tools{gap:7px}select{flex:1;font-size:14px}table,tbody,tr{display:block}thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}td{display:grid;grid-template-columns:minmax(95px,35%) minmax(0,1fr);gap:10px;font-size:14px;padding:6px 4px;border:none}td:before{content:attr(data-title);color:var(--muted);font-weight:600}tr{border-bottom:1px solid var(--line);padding:6px 0}.panel{max-height:340px}svg text{font-size:21px}svg polyline{stroke-width:2.6}.id{margin-left:4px}.tools button{font-size:14px}}
@media print{.toolbar,nav a,footer a{display:none}details{break-inside:avoid}.panel,pre{max-height:none}}
</style></head><body>"""
END = r"""
<p id="nothing" hidden>No matching groups. Clear the filters and check the coverage details above.</p></main>
<footer><span>Private review · Decisions stay in the linked review file.</span><div>
<a href="review.json">Decision ledger</a><a href="queue.json">Group index</a><a href="checksums.json">Checksums</a></div></footer>
<script>
const cards = Array.from(document.querySelectorAll('details.item'), el => [el,el.textContent.toLowerCase()]);
const search=document.querySelector('#find'), select=document.querySelector('#filter');
const buttons=Array.from(document.querySelectorAll('.tabs button'));
const priority=document.querySelector('#priority');
let chosen='';
function show(){
 let count=0;
 const words=search.value.trim().toLowerCase().split(/\s+/);
 for(const [el,s] of cards){
  const level=priority.value;
  const outside=level==='focus' ? (!search.value.trim() && el.dataset.level==='2') :
     (level!=='' && el.dataset.level!==level);
  el.hidden=outside||(chosen && chosen!==el.dataset.kind)||(select.value!=='' && el.dataset.tier!==select.value)||words.some(w=>!s.includes(w));
  if(!el.hidden) count++;
 }
 const total=document.querySelector('#count');
 total.textContent=count+' of '+cards.length+(cards.length===1?' review group shown':' review groups shown');
 if(priority.value==='focus' && search.value.trim())total.append(' · Searching all priorities');
 if(count>0 && search.value.trim()){
  const el=cards.find(([c])=>!c.hidden)[0];
  const row=Array.from(el.querySelectorAll('.row[id]')).find(v=>words.every(w=>v.textContent.toLowerCase().includes(w)));
  const jump=document.createElement('a');
  jump.className='jump'; jump.href='#'+(row||el).id;
  jump.textContent='Open '+(row||el).id;
  jump.onclick=()=>{if(location.hash===jump.hash) visit()};
  total.append(jump);
 }
 document.querySelector('#nothing').hidden=Boolean(count);
 buttons.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.kind===chosen)));
}
buttons.forEach(b=>b.onclick=()=>{chosen=b.dataset.kind;select.value='';show()});
document.querySelector('#clear').onclick=()=>{chosen=search.value=select.value='';priority.value='focus';show();search.focus()};
search.oninput=select.onchange=priority.onchange=show;
function visit(){
 const id=location.hash.slice(1);
 if(!/^E[0-9]+$/.test(id))return;
 const node=document.getElementById(id);
 if(!node)return;
 const card=node.closest('details.item');
 if(!card)return;
 if(card.hidden){chosen=search.value=select.value=priority.value='';show()}
 for(let el=node;el;el=el.parentElement)if(el.tagName==='DETAILS')el.open=true;
 requestAnimationFrame(()=>node.scrollIntoView({block:'start'}));
}
window.addEventListener('hashchange',visit);
search.addEventListener('keydown',e=>{if(e.key==='Enter')document.querySelector('.jump')?.click()});
show();
visit();
</script></body></html>"""


def e(x):
    return escape(str(x))


def short(x):
    value = str(x)
    first, *rest = value.split("::", 1)
    return re.sub(r"^.*[/\\]", "", first) + (" · " + rest[0] if rest else "")


def fmt(value):
    if value is None:
        return "unresolved"
    if isinstance(value, float):
        return f"{value:.5g}"
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return " to ".join(map(fmt, value))
    return str(value)


def category(h):
    t = h["test"]
    if t.startswith("reporting /"):
        return "Statistics"
    if t.startswith("curve /"):
        return "Curves"
    if t.startswith("model /"):
        return "Models"
    if t.startswith("formula /"):
        return "Formulas"
    if any(
        k in t.lower()
        for k in ("image", "registration", "blot", "plane", "vector path")
    ):
        return "Images"
    return "Measurements"


def table(headers, rows):
    return (
        '<div class="panel"><table><thead><tr>'
        + "".join("<th>" + e(h) + "</th>" for h in headers)
        + "</tr></thead><tbody>"
        + "".join(
            "<tr>"
            + "".join(
                '<td data-title="' + e(k) + '">' + e(v) + "</td>"
                for k, v in zip(headers, row, strict=True)
            )
            + "</tr>"
            for row in rows
        )
        + "</tbody></table></div>"
    )


def profile_plot(series, title, corr, index_name):
    norm = []
    for values in series:
        mean = fmean(values)
        sd = pstdev(values)
        if not sd:
            return ""
        norm.append([(v - mean) / sd for v in values])
    scale = max(1, math.ceil(max(abs(v) for vals in norm for v in vals)))
    n = len(norm[0])
    plot = [
        "<div><h3>" + e(title) + " · r = " + e(fmt(corr)) + "</h3>",
        '<svg viewBox="0 0 490 262" role="img" aria-label="'
        + e(title)
        + ' in increasing axis order. A above B.">',
        '<rect x="0" y="0" width="490" height="234" fill="#f4f8fa" rx="8"/>',
    ]
    for baseline, name, color, values in zip(
        (59, 173), ("A", "B"), ("#00746b", "#3456a6"), norm, strict=True
    ):
        pts = " ".join(
            f"{62 + 411 * j / (n - 1):.2f},{baseline - 43 * v / scale:.2f}"
            for j, v in enumerate(values)
        )
        plot.append(
            f'<path d="M62 {baseline}h411" stroke="#b9c7d0"/><polyline fill="none" points="{pts}" stroke="{color}" stroke-width="1.8" stroke-linejoin="round"/>'
        )
        plot.append(
            f'<text x="9" y="{baseline + 5}" fill="{color}" font-size="18" font-weight="bold">{name}</text>'
        )
        for z in (scale, 0, -scale):
            plot.append(
                f'<text x="53" y="{baseline - 43 * z / scale + 5}" text-anchor="end" fill="#506376" font-size="15">{z}</text>'
            )
    plot.append(
        f'<g font-size="15" fill="#506376"><text x="62" y="254">1</text><text x="263" y="254" text-anchor="middle">{index_name}</text><text x="473" y="254" text-anchor="end">{n}</text></g></svg></div>'
    )
    return "".join(plot)


def profile_svg(p):
    if not p.get("second_differences"):
        return ""
    plot = ['<figure><div class="profiles">']
    if p.get("aligned_levels"):
        plot.append(
            profile_plot(
                p["aligned_levels"], "Aligned measurements", p["raw_r"], "Point index"
            )
        )
    plot.append(
        profile_plot(
            p["second_differences"],
            "Changes in slope",
            p["second_r"],
            "Second difference index",
        )
    )
    plot.append(
        "</div><figcaption>A and B follow the listed source order. Each series is centered and divided by its population SD. Each panel uses a common scale for A and B. The grid runs in increasing order · "
        + e(p["grid"])
        + ".</figcaption></figure>"
    )
    return "".join(plot)


def display_locations(hit):
    if hit.get("review_block"):
        name = short(hit["locations"][0].split("::", 1)[0])
        return [name + " · " + x for x in hit["review_block"]["ranges"]]
    details = hit["details"]
    if (
        hit["test"].startswith("table / cross_sheet")
        and details.get("sheet_a")
        and details.get("sheet_b")
        and len(hit["locations"]) >= 2
    ):
        names = []
        for path, side in zip(hit["locations"][:2], "ab", strict=True):
            col = details.get("col_" + side)
            names.append(
                short(path).split(" · ")[0]
                + " · "
                + str(details["sheet_" + side])
                + (" · " + str(col) if col else "")
            )
        return names
    return [short(x) for x in hit["locations"]]


def equation(a, offset, trend=None):
    def term(v):
        return (" − " if v < 0 else " + ") + fmt(abs(v))

    return (
        "B ≈ "
        + fmt(a)
        + " × A"
        + (term(trend) + " × x" if trend is not None else "")
        + term(offset)
    )


def block_lead(h):
    block = h["review_block"]
    kind = block.get("kind")
    lines = []
    for i, address in enumerate(display_locations(h)):
        line = e(address)
        if kind == "flat":
            line += " · " + e(block["values"][i]) + " in every row"
        lines.append(line)
    html = ['<p>' + "<br>".join(lines) + "</p>"]
    if kind == "segments":
        coords = " ↔ ".join(e(x) for x in block["coordinates"])
        html.append("<p>The neighboring coordinates match throughout this range. "
                    + coords + ".</p>"
                    + f'<p>The {len(block["members"]):,} separate intervals cover {block["marked"]:,} positions. '
                    'The count above includes every position between the first and last intervals. '
                    'Check whether the two series share a reference or control.</p>')
    elif kind == "differences":
        html.append("<p>Second column minus first column</p><ul>")
        for difference, n in block["frequencies"]:
            html.append(f"<li>{difference} in {n:,} " + ("row" if n == 1 else "rows") + "</li>")
        html.append("</ul>")
    elif kind == "flat":
        html.append("<p>The differences stay fixed because each column contains one value. Check whether these are settings or measurements.</p>")
    elif block.get("permuted"):
        html.append("<p>The rows match as a set, including repeated rows. Check whether one table is a sorted copy of the other.</p>")
    else:
        html.append("<p>Check whether the labels describe separate measurements or a shared source.</p>")
    children = block["members"][1:]
    links = " · ".join(f'<a href="table-context.html#{e(key)}">{e(key)}</a>' for key in children)
    html.append(f'<details><summary>Original checks ({len(block["members"]):,})</summary>'
                f'<p>{e(h["id"])} appears here. Open each linked record for its original cells.</p>'
                f'<div class="panel">{links}</div></details>')
    return "".join(html)


def lead(h, screen):
    if h.get("review_block"):
        return block_lead(h)
    d = h["details"]
    parts = []
    if h["test"] == "short ordered column match":
        gap = d["skipped_position_1_based"]
        positions = (f"Position {gap} differs." if gap else "Every position matches.")
        return (
            '<div class="value">Matched sequence · '
            + e(", ".join(format(v, ".12g") for v in d["first_values"]))
            + '</div><p>' + positions
            + " The comparison uses the value frequencies in " + e(d["target_span"])
            + f'. Raw P = {d["p"]:.4g}. Adjustment factor {d["comparisons"]:,}. '
            + f'Additional overlapping checks in the technical record · {len(d["other_windows"])}.</p>'
            + '<p>Review only. Time trends, ranks or common experimental design can invalidate the shuffle model.</p>'
        )
    if "subset_index" in d:
        r = screen["interspersed"][d["subset_index"]]
        parts.append(
            "<p>Selected positions only. "
            + e(r["common_offset_matches"])
            + " share a common offset. "
            + e(r["source_n"] - r["n"])
            + " other cells are outside this subset. Confirm plotting use and legitimate randomization.</p>"
        )
        parts.append(
            "<p>MT19937 uniform, seed 5489. Compatible with MATLAB default rand. The software is not identifiable from these values. Scale "
            + e(r["scale"])
            + ".</p>"
        )
        parts.append(
            table(
                ["Position in range", "Draw", "Offset", "Observed", "Replayed"],
                [
                    (i + 1, z, b, format(v, ".12g"), format(u, ".12g"))
                    for i, z, b, v, u in zip(
                        r["positions"][:24],
                        r["draws"],
                        r["offsets"],
                        r["observed"],
                        r["predicted"],
                    )
                ],
            )
        )
        parts.append(
            "<p>" + e(r["range_limit"]) + " The full subset is in screening.json.</p>"
        )
    if "agreement_index" in d:
        rec = screen["agreement"]["checks"][d["agreement_index"]]
        if "shared_tail" in rec:
            parts.append(
                table(
                    [
                        "Count values",
                        "Measurement prefix",
                        "Matching tail",
                        "Other range",
                    ],
                    [
                        [
                            short(rec["count"]["cells"]),
                            short(rec["prefix_range"]),
                            short(rec["tail_range"]),
                            short(rec["reference_range"]),
                        ]
                    ],
                )
            )
            parts.append(
                "<p>Count sum "
                + e(rec["expected_if_linked"])
                + " · "
                + e(rec["entries"])
                + " values · "
                + e(rec["shared_tail"])
                + " repeat · "
                + e(rec["intervening_blank_or_nonnumeric_rows"])
                + " intervening blank or nonnumeric rows.</p>"
            )
        else:
            parts.append(
                table(
                    ["Group", "Reported", "Computed", "Compatible source groups"],
                    [
                        (
                            k,
                            str(rec["reported"][k]),
                            str(rec["observed"][k]),
                            ", ".join(rec["feasible"][k]),
                        )
                        for k in rec["reported"]
                    ],
                )
            )
        parts.append("<p>" + e(rec["interpretation"]) + "</p>")
    if "replay_index" in d:
        r = screen["replays"][d["replay_index"]]
        parts.append(
            '<p class="context"><strong>'
            + e(r["role"])
            + "</strong> · "
            + e(r["generator"])
            + " · seed "
            + e(r["seed"])
            + " · first draw "
            + e(r["draw_offset"])
            + " (zero-based)</p>"
        )
        if r.get("heading"):
            parts.append(
                "<p>Nearby heading to confirm · "
                + e(r.get("header_cell") or "")
                + " "
                + e(r["heading"])
                + "</p>"
            )
        desc = "Fitted on these observations. "
        if r["mode"] == "unordered":
            desc += "Values matched by rank. Publication order was not reproduced. "
        if r["trend"]:
            desc += "A polynomial trend was fitted along with the draws. "
        if r.get("extension"):
            more = r["extension"]
            desc += (
                "The fixed fit reproduces "
                + str(more["matched"])
                + " of "
                + str(more["n"])
                + " entries across the source range. Check all exceptions. "
            )
        if r["generator"] == "MT19937.ziggurat256":
            desc += "The local normal reference agrees with the published MATLAB example at printed precision. Confirm the software independently. "
        if r.get("scientific_below"):
            desc += (
                "The fitted export rule uses "
                + str(r["significant"])
                + " significant digits below 0.001 in magnitude. "
            )
        if 19900101 <= r["seed"] <= 20261231:
            desc += "A date-shaped seed does not date the experiment or the file. "
        if r["seed"] == 5489 and r["generator"] == "numpy.RandomState.uniform":
            desc += "The values are compatible with MATLAB default rand. They do not identify the software. "
        if r["mode"] == "clipped":
            desc += (
                str(r["fit_n"])
                + " interior values support the fit. The remaining positions agree only after clipping at "
                + str(r["clipping"])
                + ". Check saturation and limits of detection. "
            )
        if r["mode"] == "interleaved":
            desc += "The model uses every second draw. Verify interleaved output and paired columns. "
        if r["mode"] in ("covariate", "logcovariate") and r.get("covariate_column"):
            from openpyxl.utils import get_column_letter

            desc += (
                "Check the assumed explanatory values in column "
                + get_column_letter(r["covariate_column"])
                + ". "
            )
        if r.get("alternatives"):
            desc += "Multiple stream alignments fit these same observations. The generator history is not uniquely identified. "
        if "@word" in r["generator"]:
            desc += (
                "The search first consumed "
                + r["generator"].split("@word")[-1]
                + " 32-bit words. The prior operation is unknown. "
            )
        if r["plot"]:
            desc += "These are vector coordinates. Verify the axis, scale, clipping, marker identity and plotting jitter. "
        if r["n"] < 8:
            desc += "Short sequence. Require independent support before interpreting. "
        parts.append(
            "<p>"
            + e(desc)
            + "Check the original measurements and any disclosed simulation or normalization.</p>"
        )
        pred = str(r["intercept"]) + " + " + str(r["scale"]) + " × draw"
        if r["trend"]:
            pred += " + trend " + str(r["trend"])
        if r["mode"] in ("lognormal", "logcovariate"):
            pred = "exp(" + pred + ")"
        if r["mode"] == "logit":
            pred = "logistic(" + pred + ")"
        if r["mode"] == "clipped":
            pred = "clip(" + pred + ", " + str(r["clipping"]) + ")"
        if r["decimals"] is not None:
            pred += " · rounded to " + str(r["decimals"]) + " decimal places"
        parts.append('<p class="mono">' + e(pred) + "</p>")
        parts.append(
            table(
                ["Draw", "Observed", "Replayed", "Difference"],
                [
                    (a, format(b, ".12g"), format(c, ".12g"), fmt(b - c))
                    for a, b, c in zip(r["draws"][:24], r["observed"], r["predicted"])
                ],
            )
        )
        if r["n"] > 24:
            parts.append(
                "<p>First 24 shown. All observations are in screening.json.</p>"
            )
        if r["preceding"] or r["remaining"]:
            parts.append(
                "<p>In the source range "
                + e(short(r["context"]))
                + ", "
                + e(r["preceding"])
                + " entries precede the match and "
                + e(r["remaining"])
                + " follow it.</p>"
            )
        for rep in r["repeated_prefix"]:
            parts.append(
                "<p><strong>"
                + e(short(rep["again"]))
                + "</strong> repeats "
                + e(short(rep["first"]))
                + ". These repeats add no independent draws.</p>"
            )
        parts.append(
            "<p>Moving the stream forward one draw with the fitted coefficients held fixed matches "
            + e(r["shifted_matches"])
            + " of "
            + e(r["n"])
            + ".</p>"
        )
    if h["test"].startswith("model /"):
        parts.append(
            table(
                ["Source line", "Code as released"],
                [(v["location"], v["statement"]) for v in d["steps"]],
            )
        )
        if d.get("holdout_context"):
            parts.append(
                "<p><strong>The code also evaluates a held-out partition.</strong> Check which score the paper reported.</p>"
            )
            parts.append(
                table(
                    ["Other evaluation", "Code as released"],
                    [(v["location"], v["statement"]) for v in d["holdout_context"]],
                )
            )
        parts.append(
            '<p class="muted">Source order only. Verify executed cells, row identity and which result the authors reported.</p>'
        )
    if d.get("excerpt"):
        parts.append('<p class="value">' + e(d["excerpt"]) + "</p>")
    if d.get("table"):
        info = d["table"]
        parts.append(
            table(
                ["Source column", "Header", "Value"],
                [
                    [v["column"], v["header"], v["value"]]
                    for v in info["columns"].values()
                ],
            )
        )
        parts.append('<p class="muted">' + e(info["note"]) + "</p>")
    if d.get("alternatives"):
        rows = []
        for tail, a in d["alternatives"].items():
            rows.append(
                (
                    {"upper": "Upper", "lower": "Lower", "two": "Two-sided"}[tail],
                    fmt(a.get("p_at_printed_stat")),
                    fmt(a.get("possible_p")),
                    "Changes decision"
                    if a.get("decision_reversal")
                    else "No clear reversal",
                )
            )
        parts.append(
            table(
                ["Tail", "Calculated P", "Allowing for rounding", "At α = 0.05"], rows
            )
        )
        parts.append(
            '<p class="muted">The decision check uses P &lt; 0.05. Verify the study’s prespecified threshold.</p>'
        )
    elif "possible" in d and "reported" in d:
        parts.append(
            table(
                ["Calculated range", "Printed range with rounding"],
                [[fmt(d["possible"]), fmt(d["reported"])]],
            )
        )
    elif "mean_range" in d:
        parts.append(
            f"<p>Across {d['n_pairs']} rows, mean Welch P is {fmt(d['mean_p'])}. With rounding the mean is bounded by {fmt(d['mean_range'])}.</p>"
        )
    elif "min_total" in d:
        parts.append(
            f"<p>Minimum required total {e(d['min_total'])} · maximum allowed total {e(d['max_total'])}.</p>"
        )
    if h["test"].startswith("formula /"):
        rows = [r for r in screen.get("formulas") or [] if r.get("signal") == h["id"]]
        parts.append(
            table(
                ["Cell", "Stored expression or value", "Check"],
                [
                    (
                        r["cell"],
                        r.get("formula") or r.get("stored_value"),
                        r.get("storage")
                        or (
                            "Shared formula expanded from " + r["shared_formula_origin"]
                            if r.get("shared_formula_origin")
                            else "Neighbours imply " + r["projected_formula"]
                            if r.get("projected_formula")
                            else "Formula only. Verify the cache."
                        ),
                    )
                    for r in rows
                ],
            )
        )
    if "pair_index" in d:
        pair = screen["profiles"]["pairs"][d["pair_index"]]
        parts.append(
            table(
                [
                    "Raw r",
                    "First difference r",
                    "Second difference r",
                    "Other pairs · median |r₂|",
                ],
                [
                    [fmt(d[k]) for k in ("raw_r", "first_r", "second_r")]
                    + [
                        str(d["other_pairs"])
                        + " · "
                        + fmt(d["sibling_median_abs_second_r"])
                    ]
                ],
            )
        )
        parts.append(profile_svg(pair))
        if pair.get("distinct_profiles"):
            unique = pair["distinct_profiles"]
            parts.append(
                "<p>After collapsing exact repeats of both axis and readings, "
                + e(unique["profile_count"])
                + " distinct curves remain. The other "
                + e(unique["other_pairs"])
                + " distinct pairs have median absolute second-difference correlation "
                + e(fmt(unique["sibling_median_abs_second_r"]))
                + ".</p>"
            )
        fits = []
        if pair.get("slope") is not None and pair.get("intercept") is not None:
            fits.append(
                [
                    "Levels only",
                    equation(pair["slope"], pair["intercept"]),
                    fmt(pair["max_error"]),
                ]
            )
        model = pair.get("with_axis")
        if model:
            fits.append(
                [
                    "Allow a linear trend in x",
                    equation(model["multiplier"], model["intercept"], model["trend"]),
                    fmt(model["max_error"]),
                ]
            )
        if fits:
            parts.append(
                table(
                    ["Fit", "Approximate relationship", "Largest absolute residual"],
                    fits,
                )
            )
            parts.append(
                '<p class="muted">x is the common axis. The trend model fits successive changes and recovers a level offset. Residuals use full precision on the same points used for fitting. This is an exploratory reconstruction.</p>'
            )
        parts.append(
            "<p>Moving one curve by one point gives second-difference correlations of "
            + e(fmt(pair["shifted_second_r"][0]))
            + " and "
            + e(fmt(pair["shifted_second_r"][1]))
            + ". The common axis runs from "
            + e(fmt(pair["overlap"][0]))
            + " to "
            + e(fmt(pair["overlap"][1]))
            + ".</p>"
        )
    if d.get("curve_pair_indices"):
        links = d["curve_pair_indices"]
        parts.append(
            f"<p>{len(links)} curve comparison"
            + ("s" if len(links) > 1 else "")
            + " linked to this observation. The same ranges count once in the worklist.</p>"
        )
        pairs = screen["profiles"]["pairs"]
        parts.append(
            table(
                ["Ranges", "Points", "Grid", "Raw r", "Second difference r"],
                [
                    [
                        " ↔ ".join(
                            short(screen["profiles"]["curves"][pairs[k][v]]["range"])
                            for v in ("a", "b")
                        ),
                        pairs[k]["n"],
                        pairs[k]["grid"],
                        fmt(pairs[k]["raw_r"]),
                        fmt(pairs[k]["second_r"]),
                    ]
                    for k in links[:5]
                ],
            )
        )
    if d.get("aligned_windows"):
        parts.extend(
            '<p class="value">' + e(window_text(x)) + "</p>"
            for x in d["aligned_windows"][:2]
        )
    if d.get("first_values") or d.get("first_a"):
        values = d.get("first_values") or d.get("first_a")
        parts.append(
            '<p class="value">First values &nbsp; '
            + e(" · ".join(str(v) for v in values[:8]))
            + "</p>"
        )
    if d.get("occurrences", 0) > 2 and h["test"].startswith("reporting /"):
        parts.append(
            table(
                ["All matching locations"],
                [[short(location)] for location in h["locations"]],
            )
        )
    if d.get("condition"):
        parts.append("<p>" + e(d["condition"]) + "</p>")
    return "".join(parts)


def window_text(x):
    if x["same_length_pairs"] == 0:
        return "No eligible comparison at this position in " + short(x["source"]) + "."
    return f"{x['equal_pairs']} of {x['same_length_pairs']} pairs agree across {x['length']} aligned values in {short(x['source'])}. Descriptive count only."


def scope(data, screen):
    cov = data["coverage"]
    publication = cov.get("publication")
    parts = []
    if publication:
        parts.append(
            '<section class="note"><strong>Verify publication status · '
            + e(" · ".join(publication["ids"].values()))
            + "</strong>"
            + "".join("<p>" + e(v) + "</p>" for v in publication["status"])
            + "</section>"
        )
    rep = cov.get("reporting", {})
    formula = cov.get("formulas", {})
    curves = cov.get("curves", {})
    context = (screen.get("text") or {}).get("context", [])
    records = (screen.get("text") or {}).get("records", [])
    conditional = [r for r in records if r["status"] in ("context", "unchecked")]
    if not any((rep, formula, curves, context, data["gaps"])):
        return "".join(parts)
    parts.append("<aside><details><summary>Coverage, context and limits</summary>")
    rows = [
        [
            "Statistical statements",
            str(len(records)),
            f"{len(conditional)} pending context or unavailable",
        ],
        [
            "Formula expressions",
            str(sum(s.get("inspected", 0) for s in formula.get("sheets", {}).values())),
            "No recalculation, macros or external links",
        ],
        [
            "Curve pairs",
            str(curves.get("compared", 0)),
            f"{curves.get('interpolated', 0)} interpolated · {curves.get('not_aligned', 0)} could not be aligned",
        ],
    ]
    exact = cov.get("ordered numbers", {})
    discovery = cov.get("generator discovery", {})
    if exact:
        rows.append(
            [
                "Exact generator windows",
                str(exact.get("windows", 0)),
                str(exact.get("streams", 0)) + " stream and offset combinations",
            ]
        )
    if discovery:
        scope = list(discovery.get("sources", {}).values())
        rows.append(
            [
                "Additional sequence search",
                str(sum(s["sampled"] for s in scope))
                + " / "
                + str(sum(s["positions"] for s in scope)),
                (
                    "Disabled"
                    if discovery.get("disabled")
                    else str(sum(s["groups"] for s in scope))
                    + " header groups · "
                    + str(sum(s["plot_axes"] for s in scope))
                    + " plot axes · "
                    + str(discovery.get("replays", 0))
                    + " replays. Check eligibility per source in audit.json."
                ),
            ]
        )
    extra = discovery.get("seed anchors", {})
    if extra:
        rows.append(
            [
                "Additional seed grid",
                str(extra["seed_count"]) + " seeds",
                str(extra["positions"])
                + " twelve-value windows at offset zero. "
                + str(len(extra["engines"]))
                + " streams per seed.",
            ]
        )
    controls = discovery.get("decoys", {})
    if controls:
        rows.append(
            [
                "Control grids",
                str(controls["completed"]) + " / " + str(controls["requested"]),
                str(controls["replay_count"])
                + " replays, "
                + str(controls["subset_count"])
                + " subsets. "
                + controls["method"],
            ]
        )
    model = cov.get("model code", {})
    if model.get("files"):
        rows.append(
            ["Python scripts and cells", str(model.get("sections", 0)), model["scope"]]
        )
    parts.append(table(["Check", "Examined", "Scope"], rows))
    if data["gaps"]:
        parts.append(
            "<h2>Coverage limits</h2>"
            + table(
                ["Step", "Source", "Reason"],
                [(g["check"], short(g["source"]), g["reason"]) for g in data["gaps"]],
            )
        )
    if conditional:
        parts.append(
            "<h2>Verify the assumptions</h2>"
            + table(
                ["Source", "Extracted text", "Reason"],
                [
                    (
                        short(r["source"]) + " · " + r["location"],
                        r["excerpt"],
                        r.get("reason") or r["condition"],
                    )
                    for r in conditional
                ],
            )
        )
    if context:
        parts.append(
            "<h2>Potential explanations in the source</h2><p class='muted'>Check whether each passage actually concerns the measurement under review.</p>"
            + table(
                ["Cue", "Source", "Excerpt"],
                [
                    (
                        c["kind"],
                        short(c["source"]) + " · " + c["location"],
                        c["excerpt"],
                    )
                    for c in context
                ],
            )
        )
    language = (screen.get("text") or {}).get("language", [])
    if language:
        parts.append(
            "<h2>Check the original wording</h2><p class='muted'>Verify terminology, quotations and extraction. A phrase alone cannot establish authorship or how a document was written. These passages do not create review groups.</p>"
            + table(
                ["Cue", "Source", "Excerpt"],
                [
                    (
                        c["kind"],
                        short(c["source"]) + " · " + c["location"],
                        c["excerpt"],
                    )
                    for c in language
                ],
            )
        )
    if cov.get("duplication context"):
        parts.append(
            "<h2>How often do whole ranges repeat?</h2><p class='muted'>Exact matches among eligible equal-length runs within each file and orientation.</p>"
            + table(
                ["Source", "Orientation", "Runs", "Equal pairs", "Eligible pairs"],
                [
                    (
                        short(q["source"]),
                        q["orientation"],
                        q["eligible_runs"],
                        q["equal_pairs"],
                        q["same_length_pairs"],
                    )
                    for q in cov["duplication context"]
                ],
            )
        )
    parts.append(
        '<p class="context">Zero comparisons means that no eligible comparison ran. <a href="screening.json">Open the full calculations</a></p></details></aside>'
    )
    return "".join(parts)


def original(hit):
    return {key: val for key, val in hit.items() if key != "review_block"}


def worklist(out, groups, lookup, data, screen, advice):
    # Preserve queue.json and all IDs. A weak first member must never hide
    # another lead grouped on the same sheet.
    priorities = {key: review_priority(h) for key, h in lookup.items()}
    groups = [
        dict(g, ids=sorted(g["ids"], key=lambda key: priorities[key][0]))
        for g in groups
    ]
    groups.sort(key=lambda g: priorities[g["ids"][0]][0])
    levels = Counter(priorities[g["ids"][0]][0] for g in groups)
    types = Counter(category(lookup[g["ids"][0]]) for g in groups)
    parts = [
        HEAD,
        '<nav><div class="brand">PubAI<b>Check</b> <span>Scan engine '
        + e(data.get("skill_version", ""))
        + '</span></div><div><a href="index.html">All observations</a><a href="audit.json">Sources</a><a href="screening.json">Calculations</a></div></nav>',
    ]
    if data.get("args", {}).get("demo"):
        parts.append(
            '<p class="note"><strong>Synthetic example</strong> · All inputs were generated for demonstration.</p>'
        )
    parts.append(
        '<h1>Which results need a closer look?</h1><p class="lead">Open a group to check its source and calculation. A match can have an ordinary explanation. Verify each claim before drawing a conclusion.</p>'
    )
    parts.append('<section class="metrics" aria-label="Scan overview">')
    for n, title in [
        (len(data["inputs"]), "Source file"),
        (len(groups), "Review group"),
        (types["Statistics"], "Statistical group"),
        (len(data["gaps"]), "Coverage limit"),
    ]:
        if n != 1:
            title += "s"
        parts.append(
            f'<div class="metric"><strong>{n}</strong><small>{title}</small></div>'
        )
    parts.append("</section>")
    table = data.get("coverage", {}).get("table_review", {})
    if table and table["before"] > table["active"]:
        parts.append(
            f'<p class="note">Review {table["active"]:,} of {table["before"]:,} original alerts here. '
            f'<a href="table-context.html">See the other {table["before"]-table["active"]:,} records</a> '
            'and why they were linked or saved as context.</p>'
        )
    parts.append(scope(data, screen))
    parts.append(
        '<main><p>Priority reflects the strongest match in each group. Search includes informational groups by default. '
        'Confidence applies to the match only.</p><div class="toolbar"><div class="tabs" role="group" aria-label="Filter by evidence type"><button data-kind="" aria-pressed="true">All types</button>'
    )
    for kind in (
        "Measurements",
        "Images",
        "Formulas",
        "Curves",
        "Statistics",
        "Models",
    ):
        if types[kind]:
            parts.append(
                f'<button data-kind="{kind}" aria-pressed="false">{kind} · {types[kind]}</button>'
            )
    parts.append(
        '</div><div class="tools"><input type="search" id="find" aria-label="Find evidence" placeholder="Search by file, cell, label or evidence ID"><select id="filter" aria-label="Inspection category"><option value="">All inspection categories</option>'
    )
    parts.extend(f'<option value="{i}">{e(v)}</option>' for i, v in enumerate(ORDER))
    parts.append(
        '</select><select id="priority" aria-label="Review priority">'
        f'<option value="focus">Review first ({levels[0]+levels[1]})</option>'
        '<option value="">All priorities</option>'
        + "".join(f'<option value="{i}">{v} ({levels[i]})</option>' for i,v in enumerate(LEVELS))
        + '</select><button id="clear">Reset</button></div><div id="count" role="status"></div></div>'
    )
    for g in groups:
        h = lookup[g["ids"][0]]
        loc = display_locations(h)
        names = "   ↔   ".join(loc[:2])
        if len(loc) > 2:
            names += f"  + {len(loc) - 2} more"
        n = len(g["ids"])
        level, reason = priorities[h["id"]]
        parts.append(
            f'<details class="item" data-level="{level}" data-tier="{ORDER.index(g["queue"])}" data-kind="{category(h)}" id="{e(h["id"])}"><summary><span class="summary">'
        )
        parts.append(
            '<span class="eyebrow">'
            + e(LEVELS[level] + " · " + category(h))
            + '</span><span class="id">'
            + e(h["id"])
            + (f" · {n} observations" if n > 1 else "")
            + "</span>"
        )
        parts.append(
            '<span class="label">'
            + e(label(h))
            + '</span><span class="where">'
            + e(names)
            + "</span>"
        )
        if not h.get("review_block") and short_context(h):
            parts.append(
                '<br><span class="cue">Check nearby labels · '
                + e(short_context(h))
                + "</span>"
            )
        parts.append('</span></summary><div class="body">')
        parts.append('<div class="value">' + e(reason) + '</div>')
        parts.append(
            '<div><a class="anchor" href="#'
            + e(h["id"])
            + '">Link to '
            + e(h["id"])
            + "</a></div>"
        )
        parts.append(lead(h, screen))
        if not h.get("review_block") and not h["details"].get("condition"):
            parts.append("<p>" + e(advice(h["test"])) + "</p>")
        if h.get("image"):
            parts.append(
                '<img loading="lazy" alt="Registered image comparison" src="'
                + e(h["image"])
                + '">'
            )
        if n > 1:
            parts.append(
                f"<details><summary>Check all {n} observations before grouping decisions</summary>"
            )
            for member in g["ids"]:
                row = lookup[member]
                member_level, why = priorities[member]
                detail = "" if row.get("review_block") else short_context(row) or row["details"].get("rule", "")
                anchor = ' id="' + e(member) + '"' if member != h["id"] else ""
                parts.append(
                    '<div class="row"'
                    + anchor
                    + '><strong><a href="#'
                    + e(member)
                    + '">'
                    + e(member)
                    + "</a> · "
                    + e(label(row))
                    + "</strong><br>"
                    + e(LEVELS[member_level] + " · " + why) + "<br>"
                    + e(" · ".join(display_locations(row)))
                    + '<br><span class="cue">'
                    + e(detail)
                    + "</span>"
                )
                if member != h["id"]:
                    parts.append(lead(row, screen))
                    if row.get("image"):
                        parts.append('<img loading="lazy" alt="Image comparison" src="' + e(row["image"]) + '">')
                    parts.append("<details><summary>Technical record · " + e(member)
                                 + "</summary><pre>" + e(json.dumps(original(row), ensure_ascii=False, indent=2))
                                 + "</pre></details>")
                parts.append("</div>")
            parts.append("</details>")
        parts.append(
            "<details><summary>Technical record · "
            + e(h["id"])
            + "</summary><pre>"
            + e(json.dumps(original(h), ensure_ascii=False, indent=2))
            + "</pre></details></div></details>"
        )
    parts.append(END)
    (out / "worklist.html").write_text("".join(parts), encoding="utf-8")
