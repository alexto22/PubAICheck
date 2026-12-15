"""Run explicitly named, isolated study screens. Keep unavailable studies in scope."""

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path

from issues import require
from priorities import ORDER
from verify import sha, verify

ROOT = Path(__file__).resolve().parent


def allowed(item, base):
    files = item["files"]
    require(isinstance(files, list), "List explicit files only")
    sources = []
    for f in files:
        path = base / f
        require(
            not path.is_symlink() and path.is_file(),
            "Expected a regular file " + str(path),
        )
        sources.append(path.resolve())
    require(len(set(sources)) == len(sources), "Duplicate path in " + item["id"])
    return sorted(sources)


def process(item, folder, base, resume, *, verify_only=False):
    i = item["id"]
    row = dict(
        id=i,
        title=item["title"],
        record=item["record"],
        availability=item["availability"],
        mode=item.get("mode", "full"),
        files=len(item["files"]),
        stage="no files supplied",
        eligible_images=None,
        table_inputs=None,
        groups=None,
        primary_groups=None,
        signals=None,
        unreviewed=None,
        gaps=None,
    )
    if not item["files"]:
        return row
    dest = folder / i
    try:
        files = allowed(item, base)
        if dest.exists():
            require(
                resume and dest.is_dir() and not dest.is_symlink(),
                "Never replace existing records",
            )
        else:
            require(not verify_only, "Missing study. Run batch to complete.")
            command = [
                str(ROOT / "run"),
                *map(str, files),
                "--mode",
                row["mode"],
                "--out",
                str(dest),
            ]
            for name in (
                "max_images",
                "pages",
                "max_evidence",
                "timeout",
                "explore_offset",
            ):
                if name in item:
                    command.extend(["--" + name.replace("_", "-"), str(item[name])])
            if "prism_tables" in item:
                command.extend(["--prism-tables", item["prism_tables"]])
            if item.get("channels"):
                command.append("--channels")
            r = subprocess.run(command, text=True, capture_output=True)
            log = folder / (i + ".log")
            with log.open("a" if resume else "x") as f:
                f.write(json.dumps(command) + "\n" + r.stdout + "\n" + r.stderr + "\n")
            require(r.returncode == 0, "Screen failed. See " + log.name)
        errors, warnings, counts = verify(dest)
        require(not errors, " ".join(errors))
        d = json.loads((dest / "audit.json").read_text())
        require(
            set(d["inputs"]) == set(map(str, files)),
            "Scanned files differ from manifest",
        )
        require(d["args"]["mode"] == row["mode"], "Mode differs from manifest")
        require(
            d["args"].get("prism_tables", "all") == item.get("prism_tables", "all"),
            "Prism table filter mismatch",
        )
        q = json.loads((dest / "queue.json").read_text())
        require(
            Counter(i for g in q for i in g["ids"])
            == Counter(h["id"] for h in d["signals"]),
            "Missing or duplicated queue IDs",
        )
        cov = d["coverage"]
        excluded = cov.get("selection", {}).get("unsupported", [])
        manual = set(excluded) | {
            k
            for k, v in d["inputs"].items()
            if v.get("role", "").startswith("hash only")
        }
        require(
            all(v.get("sha256") for v in d["inputs"].values()),
            "One or more sources not hashed",
        )
        require(
            all(
                d["args"].get(k) == item[k]
                for k in (
                    "pages",
                    "max_images",
                    "max_evidence",
                    "channels",
                    "timeout",
                    "explore_offset",
                )
                if k in item
            ),
            "Settings differ from manifest",
        )
        row.update(
            hash_only=len(manual),
            stage="hash only"
            if len(manual) == len(files)
            else "scan with limits"
            if d["gaps"] or manual
            else "scan finished",
            signals=len(d["signals"]),
            groups=len(q),
            primary_groups=sum(g["queue"] == ORDER[0] for g in q),
            gaps=len(d["gaps"]),
            unreviewed=counts.get("unreviewed", 0),
            warnings=warnings,
            eligible_images=cov.get("vision", {}).get("feature_eligible", 0),
            table_inputs=cov.get("selection", {}).get("eligible_table_inputs", 0),
            audit_sha256=sha(dest / "audit.json"),
            unsupported=len(excluded),
        )
    except (
        OSError,
        ValueError,
        KeyError,
        AttributeError,
        TypeError,
        subprocess.SubprocessError,
    ) as e:
        row.update(stage="check required", error=str(e))
    return row


def output(out, record):
    def e(x):
        return escape(str(x)) if x is not None else "—"

    rows = record["studies"]
    h = [
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Study coverage</title><style>body{font:16px/1.45 system-ui;margin:28px auto;max-width:1280px;padding:0 22px;color:#1a3548}
h1{letter-spacing:-.8px} small,a{color:#006865} main{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}
th{text-align:left;background:#edf2f3}td,th{vertical-align:top;padding:12px 10px;border-bottom:1px solid #d1dade}
td:nth-child(2){min-width:240px;max-width:430px}td:nth-child(3){min-width:190px}td:nth-child(n+4){text-align:center}
input{padding:9px;width:min(440px,90%);margin-bottom:20px;font:inherit}p{max-width:85ch}.err{color:#8d3b1d}</style>
<small>SCIENTIFIC FORENSICS &nbsp; / &nbsp; PRIVATE INVENTORY</small><h1>Which materials were screened?</h1>"""
    ]
    h.append(
        "<p>"
        + e(len(rows))
        + " study records. "
        + e(sum("audit_sha256" in r for r in rows))
        + " scans passed file checks. The counts refer to machine observations before human review. A dash means there was no usable run. Read the stated limits before interpreting any zero.</p>"
    )
    h.append(
        '<input id="search" type="search" aria-label="Filter studies" placeholder="Search title, DOI, ID or access notes"><main><table><thead><tr><th>ID</th><th>Study</th><th>Scope and access</th><th>Files</th><th>Image pairs¹</th><th>Table inputs</th><th>Groups</th><th>Alerts</th><th>Limits</th></tr></thead><tbody>'
    )
    for r in rows:
        ident = e(r["id"])
        link = (
            ('<a href="' + ident + '/worklist.html">' + ident + "</a>")
            if "audit_sha256" in r
            else ident
        )
        h.append(
            "<tr><td>"
            + link
            + "</td><td><strong>"
            + e(r["title"])
            + "</strong><br><small>"
            + e(r["record"])
            + "</small></td><td>"
            + e(r["stage"])
            + (
                " · " + e(r["hash_only"]) + " hash only"
                if r.get("hash_only") and r["hash_only"] < r["files"]
                else ""
            )
            + "<br>"
            + e(r["availability"])
            + (
                '<br><span class="err">' + e(r["error"]) + "</span>"
                if "error" in r
                else ""
            )
            + "</td>"
        )
        h.extend(
            "<td>" + e(r[k]) + "</td>"
            for k in (
                "files",
                "eligible_images",
                "table_inputs",
                "groups",
                "signals",
                "gaps",
            )
        )
        h.append("</tr>")
    h.append(
        """</tbody></table></main><p>¹ Feature-eligible preview pairs include comparisons within a view. Embedded images, page renders and distinct experiments can overlap. These are inspection counts only.</p><script>document.getElementById("search").oninput=function(){for(const row of document.querySelectorAll('tbody tr'))row.hidden=!row.textContent.toLowerCase().includes(this.value.toLowerCase())}</script></html>"""
    )
    for name, data in [
        ("inventory.json", json.dumps(record, indent=2)),
        ("inventory.html", "".join(h)),
    ]:
        tmp = out / (name + ".new")
        with tmp.open("x") as f:
            f.write(data + "\n")
        tmp.replace(out / name)


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--jobs", type=int, choices=[1, 2], default=1)
    p.add_argument(
        "--resume",
        action="store_true",
        help="Reverify completed studies, run only missing ones under the same frozen plan",
    )
    a = p.parse_args()
    try:
        require(
            a.plan.is_file() and not a.plan.is_symlink() and not a.out.is_symlink(),
            "Invalid plan or output",
        )
        folder = a.out.resolve()
        base = a.plan.resolve().parent
        digest = sha(a.plan)
        plan = json.loads(a.plan.read_text())
        cases = plan["studies"]
        seen = set()
        require(1 <= len(cases) <= 500, "Use 1 to 500 study entries")
        for c in cases:
            require(
                set(c)
                <= {
                    "id",
                    "record",
                    "title",
                    "availability",
                    "files",
                    "mode",
                    "channels",
                    "prism_tables",
                    "pages",
                    "max_images",
                    "max_evidence",
                    "timeout",
                    "explore_offset",
                },
                "Unknown study key",
            )
            require(
                c.get("prism_tables", "all") in ("inputs", "all", "versions"),
                "Unknown Prism filter",
            )
            key = c["id"].lower()
            require(
                re.fullmatch("[a-z0-9][a-z0-9_-]{0,55}", key) and key not in seen,
                "Use unique simple study identifiers",
            )
            seen.add(key)
            require(
                c.get("mode", "full") in ("full", "deep", "quick")
                and isinstance(c["files"], list),
                "Invalid mode or file list",
            )
            require(
                all(
                    isinstance(c[k], str) and c[k].strip()
                    for k in ("record", "title", "availability")
                ),
                "Need title, source and coverage note",
            )
            require(
                all(
                    isinstance(f, str) and folder not in (base / f).resolve().parents
                    for f in c["files"]
                ),
                "Do not scan batch outputs",
            )
            require(
                type(c.get("channels", False)) is bool, "Use true or false for channels"
            )
            for option in (
                "pages",
                "max_images",
                "max_evidence",
                "timeout",
                "explore_offset",
            ):
                if option in c:
                    require(
                        type(c[option]) is int
                        and c[option] >= (-1 if option == "explore_offset" else 1),
                        "Invalid limit for " + option,
                    )
        marker = folder / "batch-plan.json"
        if a.resume:
            require(
                marker.is_file()
                and json.loads(marker.read_text())
                == dict(sha256=digest, base=str(base)),
                "Cannot resume a different plan or base",
            )
        else:
            folder.mkdir(parents=True)
            marker.write_text(json.dumps(dict(sha256=digest, base=str(base))))
        rows = []
        with ThreadPoolExecutor(max_workers=a.jobs) as pool:
            for r in pool.map(lambda c: process(c, folder, base, a.resume), cases):
                rows.append(r)
                print(r["id"], r["stage"], r.get("signals"), flush=True)
        require(sha(a.plan) == digest, "The plan changed during the run")
        output(
            folder,
            dict(plan_sha256=digest, script_sha256=sha(Path(__file__)), studies=rows),
        )
        if any(r["stage"] == "check required" for r in rows):
            sys.exit(1)
    except (KeyError, ValueError, TypeError, OSError, AttributeError) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
