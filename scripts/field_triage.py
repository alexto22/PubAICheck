"""Sort image leads by support across two-dimensional fields without discarding any."""
from html import escape
import json


def graphic_only(item):
    """Conservative display rule for isolated marks on near-white plots."""
    paper = item.get("surrounding_paper") or []
    profiles = item.get("context_profiles") or []
    return (
        item.get("method") == "corresponding field detail"
        and item.get("priority") == "context"
        and len(paper) == len(profiles) == 2
        and all(p is not None and p >= .80 for p in paper)
        and all(p and p["entropy"] < 5 and p["paper"] > .20 for p in profiles)
    )


def panel_worklist(matches):
    """Keep indices into fields.json stable even when a group has several matches."""
    from workbench import HEAD

    groups = {}
    for index, item in enumerate(matches):
        groups.setdefault(item.get("review_group", ("single", index)), []).append((index, item))
    visible, info = [], []
    for rows in groups.values():
        rows.sort(key=lambda pair: graphic_only(pair[1]))
        quiet = graphic_only(rows[0][1])
        body = []
        for index, item in rows:
            reason = ("Small mark on a mostly white field. Check plot symbols and grid lines."
                      if graphic_only(item) else "Check the regions against their source panels.")
            if item.get("review_only"):
                reason = "Review only. " + escape(item["review_note"])
            locations = " ↔ ".join(f"{name} {box}" for name, box in zip(item["labels"], item["regions"]))
            body.append(
                f'<details id="P{index}"><summary>panel_matches/{index} · {escape(item["method"])}</summary>'
                f'<p>{reason}</p><p>{escape(locations)}</p>'
                f'<pre>{escape(json.dumps(item, indent=2, ensure_ascii=False))}</pre></details>'
            )
        first = rows[0][1]
        names = [str(name).replace(chr(92), "/").rsplit("/",1)[-1] for name in first["labels"]]
        subject = escape(" ↔ ".join(names))
        if 'pdf_page' in first:subject+=' page '+str(int(first['pdf_page']))
        methods = escape(", ".join(dict.fromkeys(r["method"] for _,r in rows)))
        count = f"{len(rows)} matches" if len(rows)>1 else "1 match"
        (info if quiet else visible).append(
            '<details class="item"><summary><span class="summary">'
            f'<span class="eyebrow">{count}</span><span class="label">{methods}</span>'
            f'<span class="where">{subject}</span></span></summary><div class="body">'
            + "".join(body) + '</div></details>')
    suffix = "" if len(visible)==1 else "s"
    count = f"{len(matches)} matches" if len(matches)!=1 else "1 match"
    total = f"{len(groups)} groups" if len(groups)!=1 else "1 group"
    return (
        HEAD + '<nav>PubAICheck · Panel review <a href="fields.json">Full field record</a></nav>'
        f'<h1>{len(visible)} panel group{suffix} for review</h1>'
        f'<p>{count} across {total}. Check the source images before interpreting any match. '
        'Earlier context exclusions and coverage limits remain in the full field record.</p>'
        + "".join(visible)
        + f'<details class="note"><summary>Informational · {len(info)} group{"s" if len(info)!=1 else ""}</summary>'
        + "".join(info) + '</details></body></html>'
    )


def rank(item):
    if item.get("time_signal"):
        return {"priority":"first","review_reasons":[item["reason"]]}
    props=item.get('context_profiles',[])
    diagnostics=item.get('alignment',{})
    reason=[]
    # Local texture and band matchers already apply their own evidence gates.
    if item.get("method")!="corresponding field detail":
        return {"priority":"first","review_reasons":[]}
    if len(props)!=2:reason.append('missing background context')
    elif (any(p.get('paper',1)>.08 or p.get('constant',1)>.20 or p.get('flat',1)>.32 for p in props)
        or any(p.get('entropy',0)<6 or p.get('texture',0)<3 for p in props)):
        reason.append('limited texture, diagram or uniform areas')
    scales=diagnostics.get('scales')or []
    if any(s<.8 or s>1.25 for s in scales):reason.append('check for a zoomed inset')
    if item.get('sequence_context')or any(x.get('channels') or x.get('timing') for x in item.get('words',[])):
        reason.append('check shared channels and time points')
    if (item.get('fine')or 0)<.72:reason.append('weaker fine detail')
    return {'priority':'context' if reason else 'first','review_reasons':reason}
