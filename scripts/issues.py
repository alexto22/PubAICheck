"""Human-reviewed issues. No inference of intent or evaluation of source contents."""

import hashlib
import json
from datetime import date
from urllib.parse import urlsplit


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fields(obj, names):
    for name in names.split():
        v = obj[name]
        require(isinstance(v, str) and v.strip(), "Missing text for " + name)


def records(obj, name, nonempty=False):
    v = obj[name]
    require(isinstance(v, list) and (v or not nonempty), "Expected list for " + name)
    return v


def validate(path, digest, ledger, complete):
    data = json.loads(path.read_text())
    require(
        data["version"] in (1, 2) and data["audit_sha256"] == digest,
        "Wrong version or audit hash",
    )
    issues = records(data, "issues")
    ids = set()
    for item in issues:
        fields(item, "id")
        require(item["id"] not in ids, "Duplicate issue ID")
        ids.add(item["id"])
    seen = set()
    signals = {s["id"] for s in ledger}
    checked = {}
    for item in issues:
        fields(item, "claim location observation verification limits resolution")
        if data["version"] == 2:
            require(
                len(item["signals"]) == len(set(item["signals"])),
                "Repeated signal within a single issue",
            )
            if not item["signals"] and complete:
                require(
                    item.get("disposition", "unreviewed") != "unreviewed",
                    "Pending manual review",
                )
        for neighbor in records(item, "related"):
            require(
                neighbor in ids and neighbor != item["id"], "Invalid related issue ID"
            )
        for signal in records(item, "signals"):
            require(signal in signals, "Unknown signal ID")
            seen.add(signal)
        fields(item["impact"], "display estimate conclusion")
        sources = item["sources"]
        require(isinstance(sources, dict) and sources, "Missing evidence sources")
        for key, src in sources.items():
            require(key.strip(), "Empty source ID")
            fields(src, "record locator")
            if data["version"] == 2 and ("local" in src or "sha256" in src):
                fields(src, "local sha256")
                srcpath = path.resolve().parent / src["local"]
                require(
                    not srcpath.is_symlink() and srcpath.is_file(),
                    "Missing or linked source " + str(srcpath),
                )
                srcpath = srcpath.resolve()
                if srcpath not in checked:
                    with srcpath.open("rb") as f:
                        checked[srcpath] = hashlib.file_digest(f, "sha256").hexdigest()
                require(
                    checked[srcpath] == src["sha256"],
                    "Source changed for " + key + " in issue " + item["id"],
                )

        def refs(obj, required):
            for ref in records(obj, "refs", required):
                require(ref in sources, "Dangling source ID")

        for cause in records(item, "causes", True):
            fields(cause, "mechanism support against test")
            state = cause["state"]
            require(
                state in ("unknown", "plausible", "demonstrated", "contradicted"),
                "Invalid cause state",
            )
            refs(cause, state != "unknown")
            if state == "demonstrated":
                fields(cause, "reproduction")
        for name in ("fabrication", "falsification"):
            x = item[name]
            fields(x, "basis")
            require(
                x["state"]
                in ("unassessed", "no evidence identified", "evidence for review"),
                "Invalid evidence assessment",
            )
            refs(x, x["state"] == "evidence for review")
        if data["version"] == 2:
            from priorities import PRESENTATIONS, route

            q = item["decision"]
            fields(q, "headline why countercheck")
            require(
                type(q["alternative_checked"]) is bool,
                "Use true or false for alternative_checked",
            )
            require(q["stake"] in PRESENTATIONS, "Unknown stake")
            require(
                q["evidence"] in ("lead", "reproduced", "corroborated"),
                "Unknown evidence level",
            )
            require(
                q["compatibility"] in ("conflict", "compatible", "uncertain"),
                "Unknown compatibility",
            )
            if q["compatibility"] == "compatible":
                require(
                    q["alternative_checked"],
                    "Test the explanation before marking compatible",
                )
            if q["evidence"] != "lead":
                require(
                    item["verification"].strip().lower()
                    not in ("unknown", "none", "n/a", "pending"),
                    "Describe an independent replay",
                )
            if q["alternative_checked"]:
                require(
                    q["countercheck"].strip().lower()
                    not in ("unknown", "none", "n/a", "pending"),
                    "Describe what you tested and what happened",
                )
            if q["compatibility"] == "compatible" and q["evidence"] != "lead":
                require(
                    any(c["state"] == "demonstrated" for c in item["causes"]),
                    "A compatible explanation needs positive support. Otherwise use uncertain",
                )
            if q.get("challenge") or (complete and q["alternative_checked"] and q["evidence"]!="lead"):
                from counterevidence import validate_check
                validate_check(item,path.parent)
            if route(item) == "Main finding":
                require(
                    all(
                        item[k]["state"] != "unassessed"
                        for k in ("fabrication", "falsification")
                    ),
                    "Assess creation and alteration separately",
                )
                require(
                    q["why"].strip().lower() not in ("none", "unknown", "n/a"),
                    "Identify the consequence for a specific claim",
                )
            if any(
                item[k]["state"] == "evidence for review"
                for k in ("fabrication", "falsification")
            ):
                require(
                    q["evidence"] != "lead"
                    and q["alternative_checked"]
                    and route(item) == "Main finding",
                    "A lead, compatible finding or display issue cannot substantiate an integrity concern",
                )
        d = item["formal_decision"]
        if d is not None:
            fields(d, "body date scope status url")
            date.fromisoformat(d["date"])
            u = urlsplit(d["url"])
            require(
                u.scheme in ("http", "https") and u.hostname,
                "Missing official source URL",
            )
    if complete:
        require(signals == seen, "Signals missing from linked review")
    return len(issues)
