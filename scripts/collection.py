"""Recheck a frozen study set and compile a private index of reviewed evidence."""

import argparse
import json
import os
import re
import tempfile
from html import escape
from pathlib import Path
from urllib.parse import quote, urlsplit

from batch import process
from issues import require, validate
from counterevidence import summary
from priorities import reader_items
from verify import review_rows, seal, sha


def read(p):
    return json.loads(p.read_text())


def build(plan, base, decisions, complete=False):
    plan = plan.resolve()
    base = base.resolve()
    signature = sha(plan)
    doc = read(plan)
    items = doc["studies"]
    invpath = base / "inventory.json"
    invsha = sha(invpath)
    inv = read(invpath)
    require(
        read(base / "batch-plan.json") == dict(sha256=signature, base=str(plan.parent))
        and inv["plan_sha256"] == signature,
        "Wrong batch plan, folder or inventory",
    )
    ids = [i["id"] for i in items]
    require(
        1 <= len(ids) <= 500
        and len(set(k.lower() for k in ids)) == len(ids)
        and all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,55}", k) for k in ids),
        "Unusable batch IDs",
    )
    require(ids == [i["id"] for i in inv["studies"]], "Missing or reordered study")
    require(set(decisions) <= set(ids), "Unknown study in review")
    results = []
    findings = []
    questions = []
    bindings = {}
    for item, prev in zip(items, inv["studies"], strict=True):
        k = item["id"]
        scan = base / k
        row = process(item, base, plan.parent, True, verify_only=True)
        require("error" not in row, k + " needs checking. " + str(row.get("error", "")))
        for name, value in row.items():
            if name not in ("warnings", "unreviewed"):
                require(
                    value == prev.get(name), k + " differs from inventory in " + name
                )
        usable = bool(row["files"]) and row["stage"] != "hash only"
        row.update(
            usable=usable,
            reviewed_issues=None,
            manual_pending=None,
            findings=None,
            questions=None,
        )
        if complete:
            require(usable, k + " lacks a screenable file")
        if not row["files"]:
            require(
                k not in decisions, "Cannot attach decisions without a scanned source"
            )
            results.append(row)
            continue
        require(
            (scan / "audit.json").is_file() and not scan.is_symlink(),
            "Missing or linked study " + k,
        )
        from reader_access import require_reader
        require_reader(read(scan / "audit.json"), read(decisions[k]) if k in decisions else None)
        row["review_sha256"] = sha(scan / "review.json")
        path = decisions.get(k)
        if path is not None:
            require(
                not path.is_symlink() and base not in path.resolve().parents,
                "Store issue files separately",
            )
            digest = sha(path)
            obj = read(path)
            require(
                obj["version"] == 2 and read(scan / "audit.json")["version"] == "2.0",
                "Use version 2 reviews",
            )
            ledger = review_rows(scan, path)
            validate(path, row["audit_sha256"], ledger, complete)
            bindings[k] = dict(path=str(path.resolve()), sha256=digest)
            main, ask = reader_items(obj, ledger, path.parent)
            for target, group in [(findings, main), (questions, ask)]:
                for case in group:
                    target.append(
                        dict(
                            study=k,
                            id=case["id"],
                            location=case["location"],
                            headline=case["decision"]["headline"],
                            observation=case["observation"],
                            countercheck=summary(case),
                            why=case["decision"]["why"],
                            limits=case["limits"],
                            resolution=case["resolution"],
                            sources=[
                                dict(record=q["record"], locator=q["locator"])
                                for q in case["sources"].values()
                            ],
                        )
                    )
            byid = {r["id"]: r["status"].strip().lower() for r in ledger}
            row["unreviewed"] = sum(s == "unreviewed" for s in byid.values())
            row["manual_pending"] = sum(
                not i["signals"] and i.get("disposition", "unreviewed") == "unreviewed"
                for i in obj["issues"]
            )
            row["reviewed_issues"] = sum(
                (
                    all(byid[s] != "unreviewed" for s in i["signals"])
                    if i["signals"]
                    else i.get("disposition", "unreviewed") != "unreviewed"
                )
                for i in obj["issues"]
            )
            row.update(findings=len(main), questions=len(ask))
            require(sha(path) == digest, "Review changed while reading")
        elif complete and row["signals"]:
            raise ValueError(k + " has no linked issue file")
        if complete:
            require(
                not row["unreviewed"] and not row["manual_pending"],
                k + " has pending decisions",
            )
        require(
            sha(scan / "review.json") == row["review_sha256"],
            k + " ledger changed while reading",
        )
        row.pop("warnings", None)
        results.append(row)
    require(
        sha(plan) == signature and sha(invpath) == invsha,
        "Inputs changed while reading",
    )
    totals = dict(
        planned=len(results),
        screened=sum(r["usable"] for r in results),
        unavailable=sum(not r["files"] for r in results),
        hash_only=sum(r["stage"] == "hash only" for r in results),
        reviews=len(bindings),
        findings=len(findings),
        questions=len(questions),
        pending=sum(r["unreviewed"] or 0 for r in results),
        manual_pending=sum(r["manual_pending"] or 0 for r in results),
        limits=sum(r["gaps"] or 0 for r in results),
    )
    return dict(
        plan=str(plan),
        batch=str(base),
        plan_sha256=signature,
        inventory_sha256=invsha,
        decisions=bindings,
        studies=results,
        totals=totals,
        findings=findings,
        questions=questions,
    )


def recheck(data):
    now = build(
        Path(data["plan"]),
        Path(data["batch"]),
        {k: Path(q["path"]) for k, q in data["decisions"].items()},
    )
    require(
        now == data,
        "The collection, issue files or ledger have changed. Create a fresh report.",
    )


def render(data, folder):
    recheck(data)
    def esc(t):
        return "—" if t is None else escape(str(t), quote=True)

    def link(path, name):
        u = quote(os.path.relpath(path, folder), safe="/")
        return '<a href="' + u + '">' + esc(name) + "</a>"

    def record(value):
        if value.startswith("https://") and urlsplit(value).hostname:
            return (
                '<a href="' + esc(value) + '" rel="noreferrer">' + esc(value) + "</a>"
            )
        return esc(value)

    b = Path(data["batch"])
    n = data["totals"]
    out = [
        """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'"><title>Reviewed evidence and coverage</title>
    <style>body{color:#173349;font:17px/1.48 system-ui;max-width:1180px;margin:36px auto;padding:0 22px}h1,h2,h3{line-height:1.15}h1{font-size:clamp(27px,4vw,38px);letter-spacing:-.7px}article{max-width:850px;padding:17px 0;border-top:1px solid #ced9dc}article p{margin:.45em 0}article h3{margin:.5em 0;font-size:22px}small,details{font-size:14px;color:#506275}p{max-width:90ch}small,summary,td,details{overflow-wrap:anywhere}small,a,summary{color:#006865}summary{cursor:pointer}section{overflow:auto}table{border-collapse:collapse;min-width:930px;font-size:14px;width:100%}td,th{text-align:left;padding:11px 7px;vertical-align:top;border-bottom:1px solid #c2d2d9}th{background:#f1f5f7}td:nth-child(2){width:34%}td:nth-child(3){width:28%}td:nth-child(n+4){text-align:center}input{font:inherit;width:min(400px,90%);padding:9px;margin-bottom:14px}strong{color:#153454}a:focus-visible,summary:focus-visible{outline:2px solid #ad420f}</style></head><body><small>PubAICheck &nbsp; / &nbsp; PRIVATE REVIEW</small><h1>What the records show</h1>"""
    ]
    for title, items in [
        ("Findings", data["findings"]),
        ("Questions that could affect the result", data["questions"]),
    ]:
        if not items:
            continue
        out.append("<h2>" + title + "</h2>")
        for c in items:
            out.extend(
                [
                    "<article><small>"
                    + esc(c["study"])
                    + " &nbsp; / &nbsp; "
                    + esc(c["location"])
                    + "</small><h3>"
                    + esc(c["headline"])
                    + "</h3>"
                ]
            )
            for key in ["observation", "limits", "why"]:
                out.append("<p>" + esc(c[key]) + "</p>")
            out.append("<details><summary>Check the sources</summary>")
            out.append("<p>" + esc(c["countercheck"]) + "</p>")
            for ref in c["sources"]:
                out.append(
                    "<p>" + record(ref["record"]) + " · " + esc(ref["locator"]) + "</p>"
                )
            out.append("</details></article>")
    if not data["findings"] and not data["questions"]:
        out.append(
            "<p>No reviewed issue met the reporting criteria. Check coverage and pending decisions before interpreting this result.</p>"
        )
    out.append(
        "<h2>Coverage</h2><p>{screened} of {planned} entries had files for screening. Entries without files numbered {unavailable}. A further {hash_only} had only file hashes. Linked reviews cover {reviews} entries.</p>".format(
            **n
        )
    )
    out.append(
        "<p>{pending} machine observations and {manual_pending} manual observations await decisions. The runs recorded {limits} limitations. A dash means unavailable. Zero findings does not mean a paper is free of errors. No determination of intent is made here.</p>".format(
            **n
        )
    )
    out.append(
        '<input type="search" aria-label="Filter coverage" placeholder="Search titles, names, IDs or access notes"><section><table><thead><tr><th>ID</th><th>Record</th><th>Available material</th><th>Findings</th><th>Open questions</th><th>Pending alerts</th><th>Limits</th></tr></thead><tbody>'
    )
    for r in data["studies"]:
        key = r["id"]
        first = link(b / key / "worklist.html", key) if r["files"] else esc(key)
        out.append(
            "<tr><td>"
            + first
            + "</td><td><strong>"
            + esc(r["title"])
            + "</strong><br><small>"
            + record(r["record"])
            + "</small></td><td>"
            + esc(r["availability"])
            + "<br><small>"
            + esc(r["stage"])
            + "</small></td>"
        )
        out.extend(
            "<td>" + esc(r[k]) + "</td>"
            for k in ("findings", "questions", "unreviewed", "gaps")
        )
        out.append("</tr>")
    out.append(
        """</tbody></table></section><p>Study links open the original screening queue before review. The same underlying issue can trigger several alerts. Counts do not measure reliability.</p><script>document.querySelector('input').oninput=function(){for(const r of document.querySelectorAll('tbody tr'))r.hidden=!r.textContent.toLowerCase().includes(this.value.toLowerCase())}</script></body></html>"""
    )
    return "".join(out)


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("batch", type=Path)
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--issues", action="append", default=[], metavar="ID=FILE")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument(
        "--complete",
        action="store_true",
        help="Require usable files for all entries and dispositions for all observations",
    )
    a = p.parse_args()
    try:
        mapped = {}
        for item in a.issues:
            k, sep, path = item.partition("=")
            require(sep and path and k not in mapped, "Provide ID=FILE once per study")
            mapped[k] = Path(path)
        out = a.out.resolve()
        require(
            not a.out.is_symlink()
            and not out.exists()
            and a.batch.resolve() not in out.parents,
            "Use a fresh output outside the batch",
        )
        doc = build(a.plan, a.batch, mapped, a.complete)
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            stage = Path(tmp) / "report"
            stage.mkdir()
            (stage / "index.html").write_text(render(doc, out), encoding="utf-8")
            (stage / "collection.json").write_text(json.dumps(doc, indent=2) + "\n")
            seal(stage)
            require(not out.exists() and not out.is_symlink(), "Target now exists")
            stage.rename(out)
        print(json.dumps(doc["totals"]))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
