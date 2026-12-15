"""Trace native Prism links conservatively. Never execute or update a project."""

import hashlib
import json
import re
from collections import defaultdict
from pathlib import PurePosixPath


def safe_uid(item):
    if isinstance(item, dict):
        item = item.get("uid")
    if isinstance(item, str) and re.fullmatch(r"[A-Za-z0-9_\-]{1,120}", item):
        return item
    return None


def mapping(z, name):
    issues = []
    by_id = defaultdict(list)
    views = defaultdict(list)
    tables = defaultdict(list)
    datasets = defaultdict(list)
    graphs = []
    analyses = []

    def parse(path):
        data = z.read(path)
        if len(data) > 10_000_000:
            issues.append("Large metadata member omitted " + path)
            return {}
        try:
            j = json.loads(data)
            if isinstance(j, dict):
                return j
        except (ValueError, UnicodeError, RecursionError):
            pass
        issues.append("Unreadable metadata " + path)
        return {}

    declared = set()
    members = z.namelist()
    if "document.json" in members:
        sheets = parse("document.json").get("sheets", {})
        if isinstance(sheets, dict):
            declared = {safe_uid(u) for u in (sheets.get("data") or [])} - {None}
    if not declared:
        issues.append("No declared input sheets. Inspect CSV roles manually.")
    for path in members:
        if not path.endswith(".json"):
            continue
        if not re.fullmatch(
            r"(?:data/sheets/[^/]+|graphs/[^/]+|analyses/[^/]+)/sheet\.json|analyses/[^/]+/result_sheets/[^/]+\.json",
            path,
        ):
            continue
        j = parse(path)
        uid = safe_uid(j)
        key = PurePosixPath(path)
        if not uid or (
            uid != key.parts[-2] if key.name == "sheet.json" else uid != key.stem
        ):
            issues.append("Ambiguous identifier " + path)
            continue
        info = dict(uid=uid, title=str(j.get("title", "")), member=path)
        if path.startswith("data/"):
            t = j.get("table", {})
            table = safe_uid(t)
            if not table or not isinstance(t, dict):
                issues.append("Missing table " + path)
                continue
            info.update(
                table=table, layout=t.get("format"), declared_input=uid in declared
            )
            by_id[uid].append(table)
            tables[table].append(info)
            for u in [t.get("xDataSet"), *(t.get("dataSets") or [])]:
                if safe_uid(u):
                    datasets[safe_uid(u)].append(uid)
        elif path.startswith("graphs/"):
            graphs.append(
                dict(
                    **info, series=[safe_uid(u) for u in (j.get("inputDataSets") or [])]
                )
            )
        elif key.name == "sheet.json":
            analyses.append(
                dict(
                    **info,
                    kind=j.get("analysisClass"),
                    calculated=j.get("isCalculated"),
                    inputs=[safe_uid(u) for u in (j.get("inputSheets") or [])],
                    series=[
                        dict(
                            uid=safe_uid(u),
                            title=str(u.get("title", "")),
                            column=u.get("idx"),
                        )
                        for u in (j.get("inputDataSets") or [])
                        if isinstance(u, dict)
                    ],
                    results=[safe_uid(u) for u in (j.get("resultSheets") or [])],
                )
            )
        else:
            target = safe_uid(j.get("dataSheet"))
            if target:
                views[(key.parts[1], uid)].append((target, str(j.get("name", ""))))
    input_links = defaultdict(list)
    output_links = defaultdict(list)
    graph_links = defaultdict(set)
    for a in analyses:
        a["result_tables"] = []
        for u in a["inputs"]:
            if u in by_id:
                input_links[u].append(a["uid"])
            else:
                issues.append("Unresolved input " + str(u) + " for " + a["uid"])
        for rid in a["results"]:
            candidates = views.get((a["uid"], rid), [])
            if len(candidates) != 1:
                issues.append("Unresolved result " + str(rid) + " for " + a["uid"])
                continue
            sheet, label = candidates[0]
            ref = dict(
                analysis=a["uid"],
                view=rid,
                sheet=sheet,
                title=label,
                calculated=a["calculated"],
                tables=by_id.get(sheet, []),
            )
            if len(ref["tables"]) != 1:
                issues.append("Unresolved result sheet " + sheet)
            a["result_tables"].append(ref)
            output_links[sheet].append(ref)
    for g in graphs:
        links = []
        for u in g["series"]:
            targets = sorted(set(datasets.get(u, [])))
            links.append(dict(series=u, sheets=targets))
            if len(targets) == 1:
                graph_links[targets[0]].add(g["uid"])
            else:
                issues.append("Unresolved or ambiguous series in " + g["uid"])
        g["links"] = links
    found = set()
    rows = []
    for key in members:
        if not key.lower().endswith(".csv"):
            continue
        m = re.fullmatch(r"data/tables/([^/]+)/data\.csv", key)
        table = m[1] if m else None
        if table:
            found.add(table)
        row = dict(
            path=key,
            sha256=hashlib.sha256(z.read(key)).hexdigest(),
            table=table,
            role="unclassified",
            sheets=tables.get(table, []),
        )
        if len(row["sheets"]) == 1:
            sheet = row["sheets"][0]
            u = sheet["uid"]
            row.update(
                input_to=input_links.get(u, []),
                output_of=output_links.get(u, []),
                graph_ids=sorted(graph_links.get(u, set())),
            )
            if row["output_of"] and (row["input_to"] or sheet["declared_input"]):
                row["role"] = "result also used as input"
            elif row["output_of"] and len(row["output_of"]) == 1 and declared:
                row["role"] = "stored result"
            elif sheet["declared_input"] or row["input_to"]:
                row["role"] = "input sheet"
        if row["role"] == "unclassified":
            issues.append("Confirm role of " + key)
        rows.append(row)
    for table in sorted(set(tables) - found):
        issues.append("Missing CSV for " + table)
    return dict(
        file=name,
        tables=rows,
        analyses=analyses,
        graphs=graphs,
        limitations=sorted(set(issues)),
        scope="Saved links and isCalculated flags only. No recalculation, identity, exclusion check or proof of graph provenance. Confirm series labels and exported version separately.",
    )


def index(meta):
    projects = [m["prism_links"] for m in meta.values() if "prism_links" in m]
    if not projects:
        return {}
    common = defaultdict(list)
    for p in projects:
        for r in p["tables"]:
            if r.get("sha256"):
                common[r["sha256"]].append(
                    dict(project=p["file"], path=r["path"], role=r["role"])
                )
    return dict(
        projects=projects,
        identical_csv={k: v for k, v in common.items() if len(v) > 1},
        note="Byte-identical CSV contents can recur in project copies, empty templates and saved results. Check the experiment before interpreting reuse.",
    )


def show(index, file):
    from html import escape

    def e(x):
        return escape(str(x))

    lines = [
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Saved Prism links</title><style>
body{font:16px/1.5 system-ui;margin:32px auto;max-width:1160px;padding:0 18px;color:#183247}b,small,a{color:#006964}p{max-width:86ch}
input,select{font:inherit;padding:8px 14px;max-width:90%;margin-bottom:8px}
main{overflow:auto}table{width:100%;border-collapse:collapse;font-size:14px}th,td{padding:10px;text-align:left;border-bottom:1px solid #d4dfe3;vertical-align:top}
td:first-child{min-width:185px}td:nth-child(3){min-width:200px}th{background:#f2f5f5}.off{color:#a44320;font-weight:bold}summary{cursor:pointer}
</style><small>SCIENTIFIC FORENSICS &nbsp; / &nbsp; PRIVATE WORKLIST</small>
<h1>Which table does this graph use?</h1>
<p>These are saved project links. A saved calculation can be out of date. A false calculation flag is a reason to reopen a copy and check it in Prism. A true flag cannot authenticate a result. Compare the actual export.</p>
<p>Text below graph names comes from saved byte fragments. It may include hidden or unused labels. Verify the exported graph. See endpoint_check in the JSON for exact row-to-column comparisons, cell addresses and limits.</p>
<p><a href="prism-map.json">Full IDs and limitations</a> &nbsp; · &nbsp; <a href="worklist.html">Return to review</a></p>
<input type="search" id="q" size="42" aria-label="Search links" placeholder="Project, table, sheet or graph">
<select id="role" aria-label="Filter role"><option value="">All roles</option><option>input sheet</option><option>stored result</option><option>result also used as input</option><option>unclassified</option></select>
<p id="n" role="status"></p><main><table><thead><tr><th>Project / CSV table</th><th>Saved role</th><th>Data sheet</th><th>Linked analysis or result</th><th>Graph</th><th>CSV copies</th></tr></thead><tbody>"""
    ]
    for p in index["projects"]:
        g = {v["uid"]: v for v in p["graphs"]}
        a = {v["uid"]: v for v in p["analyses"]}
        for r in p["tables"]:
            labels = "<br>".join(e(t["title"]) for t in r["sheets"])
            analyses = []
            for k in r.get("input_to", []):
                analyses.append("Input to " + e(a[k]["title"]))
            for v in r.get("output_of", []):
                parent = a[v["analysis"]]
                ids = {k for k in parent["inputs"]}
                origins = [
                    e(t["table"][:8])
                    for t in p["tables"]
                    if t.get("table") and any(s["uid"] in ids for s in t["sheets"])
                ]
                flag = (
                    '<span class="off">Calculated = false</span>'
                    if v["calculated"] is False
                    else "Calculated = true"
                    if v["calculated"] is True
                    else "Flag absent"
                )
                analyses.append(
                    "From "
                    + (", ".join(origins) or "unresolved input")
                    + "<br>"
                    + e(parent["title"])
                    + "<br>"
                    + flag
                )
            graphs = "<br>".join(
                e(g[k]["title"])
                + "<br><small>"
                + " · ".join(e(t["text"][:-1]) for t in g[k].get("text_fragments", []))
                + "</small>"
                for k in r.get("graph_ids", [])
            )
            copies = index["identical_csv"].get(r["sha256"], [])
            data = [
                e(PurePosixPath(p["file"]).name)
                + "<br><small>"
                + e((r["table"] or r["path"])[:8])
                + "</small>",
                e(r["role"])
                + (
                    ""
                    if r.get("selected_for_scan")
                    else "<br><small>Grouped version</small>"
                    if r.get("represented_by")
                    else "<br><small>Inventory only</small>"
                ),
                labels or "—",
                "<br>".join(analyses) or "—",
                graphs or "—",
                str(len(copies) or 1),
            ]
            lines.append(
                '<tr data-role="'
                + e(r["role"])
                + '">'
                + "".join("<td>" + v + "</td>" for v in data)
                + "</tr>"
            )
    lines.append("""</tbody></table></main><p>CSV copies count byte-identical members including this one. A dash indicates no resolved link. See JSON for missing or ambiguous links, full paths and any unclassified tables.</p>
<script>let q=document.getElementById("q"),r=document.getElementById("role");function filter(){let n=0;for(let v of document.querySelectorAll('tbody tr')){v.hidden=(r.value!==""&&r.value!==v.dataset.role)||!v.textContent.toLowerCase().includes(q.value.toLowerCase());if(!v.hidden)n++}document.getElementById("n").textContent=n+" tables shown"}q.oninput=r.onchange=filter;filter()</script></html>""")
    file.write_text("".join(lines))
