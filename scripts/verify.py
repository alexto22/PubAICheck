"""Verify local run outputs and optional human decisions. Never change evidence."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path


def counted(n, noun, plural=None):
    return f"{n} {noun if n == 1 else (plural or noun + 's')}"


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def seal(out):
    record = {
        str(p.relative_to(out)): sha(p)
        for p in sorted(out.rglob("*"))
        if p.is_file() and p.name != "review.json"
    }
    (out / "checksums.json").write_text(json.dumps(record, indent=2))


def review_rows(out, issues=None):
    """Apply only explicit, source-linked group decisions to an in-memory copy."""
    ledger = json.loads((out / "review.json").read_text())
    if issues is None:
        return ledger
    obj = json.loads(issues.read_text())
    if obj.get("version") != 2 or not any("disposition" in i for i in obj["issues"]):
        return ledger
    from issues import require, validate
    from priorities import route

    validate(issues, sha(out / "audit.json"), ledger, False)
    byid = {r["id"]: r for r in ledger}
    assigned = set()
    for item in obj["issues"]:
        status = item.get("disposition", "unreviewed")
        if status == "unreviewed":
            continue
        require(
            status
            in (
                "explained",
                "informational",
                "unresolved",
                "verified inconsistency",
                "strong unexplained relationship",
            ),
            "Unknown linked disposition",
        )
        if status == "explained":
            require(
                route(item) == "Explained", "Explanation requires positive evidence"
            )
        if status == "verified inconsistency":
            require(
                item["decision"]["compatibility"] == "conflict"
                and item["decision"]["evidence"] != "lead"
                and item["decision"]["alternative_checked"],
                "A verified conflict needs a replay and countercheck",
            )
        if status == "strong unexplained relationship":
            require(
                item["decision"]["evidence"] != "lead"
                and item["decision"]["compatibility"] != "compatible"
                and item["decision"]["alternative_checked"],
                "A strong relationship needs a replay and countercheck",
            )
        if route(item) == "Main finding":
            require(
                status
                in (
                    "verified inconsistency",
                    "strong unexplained relationship",
                    "unresolved",
                ),
                "The disposition would hide a material finding",
            )
        for signal in item["signals"]:
            require(
                signal not in assigned,
                "Two dispositions for " + signal + ". Link related cases instead.",
            )
            assigned.add(signal)
            old = byid[signal]
            require(
                old["status"].strip().lower() in ("unreviewed", status),
                "Conflicts with an existing review of " + signal,
            )
            if old["status"].strip().lower() == "unreviewed":
                old.update(
                    status=status,
                    claim=item["claim"],
                    verification=item["verification"],
                    alternative=item["decision"]["countercheck"],
                    impact=item["decision"]["why"],
                    resolution=item["resolution"],
                    issue_id=item["id"],
                )
    return ledger


def evidence_links(out, data, manifest, signals):
    """Validate joins as well as bytes. A local checksum is not a signature."""
    required = {"screening.json", "queue.json", "worklist.html"}
    if not required.issubset(manifest):
        raise ValueError("Screening results, queue or worklist missing from checksums")
    q = json.loads((out / "queue.json").read_text())
    if Counter(x for g in q for x in g["ids"]) != Counter(signals.keys()):
        raise ValueError("Queue does not cover each signal exactly once")
    screening = json.loads((out / "screening.json").read_text())
    if "replays" in screening or data.get("skill_version") in ("0.5.0-alpha","0.6.0-pilot", "0.7.0-alpha", "0.8.0-dev", "0.10.0-dev", "0.10.0-alpha", "0.10.1-alpha", "0.11.0-dev"):
        from attest import validate
        validate(data,screening,signals)
    for section in ("text", "formulas", "profiles", "model"):
        if section not in screening or (
            screening[section] is None
            and not any(g["check"] == section + " screening" for g in data["gaps"])
        ):
            raise ValueError("Missing screening section " + section)
    observed = Counter()

    def bind(row, kind, location):
        key = row["signal"]
        evidence = signals[key]
        if evidence["test"] != kind or location not in evidence["locations"]:
            raise ValueError("Incorrect signal link " + str(key))
        observed[key] += 1
        return evidence["details"]

    for r in (screening.get("text") or {}).get("records", []):
        if (r["status"] == "review") != ("signal" in r):
            raise ValueError("Unexpected statistics review status")
        if r.get("signal"):
            d = bind(r, "reporting / " + r["kind"], r["source"] + " · " + r["location"])
            if not d.get("review_only") or d["excerpt"].split() != r["excerpt"].split():
                raise ValueError("Inconsistent reporting excerpt")
    for r in screening.get("formulas") or []:
        if r["kind"] == "decimal conversion":
            if "signal" in r:
                raise ValueError("Decimal conversion became a review item")
        else:
            bind(r, "formula / " + r["kind"], r["source"] + "!" + r["cell"])
    for r in screening.get("model") or []:
        d = bind(
            r, "model / " + r["kind"], r["source"] + " · " + r["steps"][0]["location"]
        )
        if (
            d["steps"] != r["steps"]
            or d.get("holdout_context") != r.get("holdout_context")
            or not d["review_only"]
        ):
            raise ValueError("Inconsistent code evidence")
    profile = screening.get("profiles") or {}
    curves = profile.get("curves", [])
    pairs = profile.get("pairs", [])
    for number, r in enumerate(pairs):
        a, b = r["a"], r["b"]
        if not 0 <= a < b < len(curves):
            raise ValueError("Unknown curve")
        ranges = [curves[k]["range"] for k in (a, b)]
        if r.get("signal"):
            d = bind(r, "curve / shared fluctuations", ranges[0])
            if (
                r.get("linked_to")
                or not r["candidate"]
                or d["pair_index"] != number
                or signals[r["signal"]]["locations"] != ranges
                or d["second_r"] != r["second_r"]
                or d.get("with_axis") != r.get("with_axis")
            ):
                raise ValueError("Inconsistent curve comparison")
        for key in r.get("linked_to", []):
            hit = signals[key]
            from priorities import range_pair

            observed_ranges = range_pair(hit) or hit["locations"]
            if number not in hit["details"]["curve_pair_indices"] or not set(
                ranges
            ).issubset(observed_ranges):
                raise ValueError("Inconsistent linked curve")
    for key, item in signals.items():
        if item["test"].startswith(("curve /", "reporting /", "model /", "formula /")):
            if observed[key] != item["details"].get("occurrences", 1):
                raise ValueError("Unaccounted evidence for " + key)
    # Grouped ranges still carry their own aligned-window denominators.
    # Verify their links even though only the parent needs a review decision.
    linked = [h for h in data.get("observations", []) if "routing" in h]
    for item in [*signals.values(), *linked]:
        for window in item["details"].get("aligned_windows", []):
            original = profile["aligned_windows"][window["index"]]
            if any(original[k] != v for k, v in window.items() if k != "index"):
                raise ValueError("Inconsistent aligned-window denominator")
    if data["coverage"].get("publication", {}).get("ids") != screening.get(
        "publication", {}
    ).get("ids"):
        raise ValueError("Inconsistent publication identifier")


def verify(out, complete=False, issues=None):
    errors = []
    warnings = []
    manifest = json.loads((out / "checksums.json").read_text())
    if "audit.json" not in manifest:
        raise ValueError("audit record missing from checksums")
    for item, digest in manifest.items():
        p = (out / item).resolve()
        if out not in p.parents or not p.is_file() or sha(p) != digest:
            errors.append("Missing or changed output " + item)
    if errors:
        return errors, warnings, {}
    d = json.loads((out / "audit.json").read_text())
    from reader_access import require_reader

    try:
        require_reader(d, json.loads(issues.read_text()) if issues else None)
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        return [str(exc)], warnings, {}
    for item, meta in d["inputs"].items():
        p = Path(item)
        if not meta.get("sha256"):
            warnings.append("Source not hashed " + item)
        elif not p.is_file() or sha(p) != meta["sha256"]:
            errors.append("Missing or changed source " + item)
    for g in d["gaps"]:
        if g["check"] == "INVALIDATED":
            errors.append("Previously invalidated evidence " + str(g["source"]))
    if d["gaps"]:
        warnings.append(
            counted(len(d["gaps"]), "coverage limitation") + ". See audit.json."
        )
    signals = {x["id"]: x for x in d["signals"]}
    if len(signals) != len(d["signals"]):
        errors.append("Duplicate signal IDs")
    if d.get("skill_version") in ("0.4.0-alpha","0.5.0-alpha","0.6.0-pilot", "0.7.0-alpha", "0.8.0-dev", "0.10.0-dev", "0.10.0-alpha", "0.10.1-alpha", "0.11.0-dev") or "screening.json" in manifest:
        try:
            evidence_links(out, d, manifest, signals)
        except (
            ValueError,
            KeyError,
            IndexError,
            AttributeError,
            TypeError,
            OSError,
        ) as exc:
            errors.append("Evidence links inconsistent. " + str(exc))
    archived = [h for h in d.get("observations", []) if "routing" in h]
    if "table_review" in d.get("coverage", {}) or archived:
        from table_review import validate
        try:
            validate(d, archived)
            if archived and "table-context.html" not in manifest:
                errors.append("Missing table context index")
        except (KeyError, ValueError, TypeError, AttributeError, IndexError) as exc:
            errors.append("Table review mismatch. " + str(exc))
    tables = None
    for h in [*signals.values(), *archived]:
        key = h["id"]
        if h.get("image") and h["image"] not in manifest:
            errors.append("Image absent " + key)
        if h["test"].startswith("table /"):
            try:
                if tables is None:
                    tables = json.loads((out / "tables/scan.json").read_text())
                v = tables
                for k in h["details"]["pointer"].split("#/")[1].split("/"):
                    v = v[int(k)] if isinstance(v, list) else v[k]
                if not isinstance(v, dict):
                    errors.append("Unexpected evidence type " + key)
            except Exception:
                errors.append("Broken evidence pointer " + key)
    try:
        ledger = review_rows(out, issues)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        return ["Linked decisions: " + str(e)], warnings, {}
    if Counter(x["id"] for x in ledger) != Counter(signals.keys()):
        errors.append("Ledger IDs do not match this run")
    counts = Counter()
    for x in ledger:
        s = x["status"].strip().lower()
        counts[s] += 1
        if s not in (
            "unreviewed",
            "explained",
            "informational",
            "unresolved",
            "strong unexplained relationship",
            "verified inconsistency",
        ):
            errors.append("Unknown disposition " + x["id"])
        if s != "unreviewed" and any(
            not str(x.get(k, "")).strip()
            for k in ("claim", "verification", "alternative", "impact", "resolution")
        ):
            errors.append("Incomplete review fields " + x["id"])
    if counts["unreviewed"]:
        (errors if complete else warnings).append("Outstanding decisions")
    if not signals:
        warnings.append("No material extracted as signals. Check eligibility manually.")
    return errors, warnings, dict(counts)


def focused(out, inputs):
    """Verify the files listed by a focused run, and supplied originals by digest."""
    from reader_access import require_source

    for path in inputs or []:
        require_source(path)
    paths = [
        "comparison.json",
        "panels.json",
        "trace.json",
        "reconciliation.json",
        "jats.json",
        "contact.json",
        "collection.json",
        "challenge.json",
        "mapping.json",
        "sweep.json",
        "patterns.json",
        "extensions.json",
        "approximate.json",
        "fields.json",
        "library.json",
    ]
    available = [p for p in paths if (out / p).is_file()]
    if len(available) != 1:
        raise ValueError("Expected one focused manifest")
    key = available[0]
    checks = json.loads((out / "checksums.json").read_text())
    if key not in checks:
        raise ValueError("Focused record missing from checksums")
    for k, h in checks.items():
        t = (out / k).resolve()
        if out not in t.parents or not t.is_file() or sha(t) != h:
            raise ValueError("Missing or changed exhibit " + k)
    doc = json.loads((out / key).read_text())
    if key=="fields.json":
        from fields import compute
        current = compute(Path(doc["source"]["scan"]))
        # Tuples in private data structures are JSON arrays when persisted.
        if inputs or doc != json.loads(json.dumps(current,allow_nan=False)):
            raise ValueError("Field screening could not be reproduced")
        return dict(files_checked=len(checks),records=len(doc["records"]),panels=len(doc["panel_matches"]))
    if key=="approximate.json":
        from approximate import compute
        if inputs or doc != compute(Path(doc["source"]["scan"])):
            raise ValueError("Approximate retrieval changed")
        return dict(files_checked=len(checks), records=len(doc["records"]))
    if key=="extensions.json":
        from extensions import compute
        if inputs or doc != compute(Path(doc["source"]["scan"]), len(doc["shuffled_packets"])):
            raise ValueError("Extension replay differs")
        return dict(files_checked=len(checks), records=len(doc["records"]))
    if key=="patterns.json":
        from patterns import check
        if inputs: raise ValueError("The pattern review checks original records automatically")
        return dict(**check(doc,out), files_checked=len(checks))
    if key=="sweep.json":
        from sweep import check
        if inputs: raise ValueError("The extended review checks original records automatically")
        return dict(**check(doc), files_checked=len(checks))
    if key in ("challenge.json","mapping.json"):
        from challenge import check_files
        check_files(doc,out)
        if inputs and {sha(f) for f in inputs}!=set(doc['inputs'].values()):
            raise ValueError("Additional source list is incomplete")
        return dict(errors=[],warnings=[],files_checked=len(checks),originals_checked=len(doc['inputs']))
    if key == "collection.json":
        if inputs:
            raise ValueError(
                "Collection reports recheck all original paths automatically"
            )
        from collection import recheck

        recheck(doc)
        return dict(
            errors=[],
            warnings=[],
            files_checked=len(checks),
            records=len(doc["studies"]),
            pending=doc["totals"]["pending"],
        )
    if key == "library.json":
        need = set(doc["inputs"].values())
        for item in doc["studies"]:
            data = item.get("lookup", {}).get("article")
            if data and checks.get(data["file"]) != data["sha256"]:
                raise ValueError("Saved article absent or inconsistent")
        if "plan.json" not in checks:
            raise ValueError("Missing library plan")
        studies = json.loads((out / "plan.json").read_text())["studies"]
        if len(studies) != len(doc["studies"]):
            raise ValueError("Incomplete library plan")
        for entry, study in zip(studies, doc["studies"]):
            article = study.get("lookup", {}).get("article")
            files = [article["file"]] if article else []
            if entry["id"] != study["id"] or entry["files"] != files:
                raise ValueError("Source mapping changed in the batch plan")
    elif key == "comparison.json":
        need = {doc[c]["sha256"] for c in ("A", "B")}
    elif key == "contact.json":
        need = {r["sha256"] for r in doc["runs"]}
        if not inputs:
            inputs = [Path(r["run"]) / "audit.json" for r in doc["runs"]]
        for r in doc["items"]:
            f = Path(r["path"]).resolve()
            if Path(r["run"]).resolve() not in f.parents or sha(f) != r["sha256"]:
                raise ValueError("Changed preview source")
    elif key == "jats.json":
        need = {doc["source_sha256"]}
    elif key == "trace.json":
        need = set(doc["inputs"].values())
    elif key == "panels.json":
        need = {v["sha256"] for v in doc["sources"].values()}
    else:
        need = {doc["plan_sha256"]}
    if inputs and {sha(f) for f in inputs} != need:
        raise ValueError("Original input hashes differ or incomplete selection")
    warnings = (
        []
        if inputs or not need
        else [
            "Focused outputs checked without original inputs. Use --source for each original."
        ]
    )
    return dict(
        errors=[],
        warnings=warnings,
        files_checked=len(checks),
        unique_sources_checked=len(need) if inputs else 0,
    )


if __name__ == "__main__":
    import os

    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--complete",
        action="store_true",
        help="require all signals to have documented dispositions",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--issues", type=Path, help="validate linked issue file outside the run"
    )
    group.add_argument(
        "--init-issues", type=Path, help="create a new linked review outside the run"
    )
    parser.add_argument(
        "--brief",
        type=Path,
        help="write a new private reader brief for linked v2 decisions",
    )
    parser.add_argument(
        "--reader",
        type=Path,
        help="write a short private draft from eligible reviewed cases only",
    )
    parser.add_argument(
        "--source",
        type=Path,
        action="append",
        default=[],
        help="Recheck a focused original file or reconciliation plan. Repeat for each file.",
    )
    parser.add_argument(
        "--export-ledger",
        type=Path,
        help="Save combined human decisions to a new private file outside the run",
    )
    a = parser.parse_args()
    if a.export_ledger and not a.issues:
        parser.error("--export-ledger requires --issues")
    if not (a.out / "audit.json").exists():
        if a.issues or a.init_issues or a.reader or a.brief or a.complete:
            parser.error("Linked reviews apply to broad audit runs only")
        try:
            print(json.dumps(focused(a.out.resolve(), a.source), indent=2))
        except (ValueError, OSError, TypeError, KeyError) as e:
            print(json.dumps(dict(errors=[str(e)], warnings=[]), indent=2))
            sys.exit(1)
        sys.exit(0)
    if a.source:
        parser.error("Broad scans recheck the original source paths automatically")
    if (a.reader or a.brief) and not a.issues:
        parser.error("--reader and --brief require --issues")
    errors, warnings, counts = verify(a.out.resolve(), a.complete, a.issues)
    result = dict(errors=errors, warnings=warnings, ledger=counts)
    if not errors and (a.issues or a.init_issues):
        from issues import validate

        path = (a.issues or a.init_issues).resolve()
        try:
            if a.out.resolve() in path.parents:
                raise ValueError("Keep linked reviews outside sealed outputs")
            digest = sha(a.out / "audit.json")
            if a.init_issues:
                version = (
                    2
                    if json.loads((a.out / "audit.json").read_text()).get("version")
                    == "2.0"
                    else 1
                )
                template = Path(__file__).resolve().parents[1] / (
                    "assets/issue-v2.json" if version == 2 else "assets/issue.json"
                )
                obj = dict(
                    version=version,
                    audit_sha256=digest,
                    issues=[json.loads(template.read_text())],
                )
                with path.open("x") as f:
                    json.dump(obj, f, indent=2)
                result["template"] = str(path)
            else:
                ledger = review_rows(a.out.resolve(), path)
                result["issues"] = validate(path, digest, ledger, a.complete)
                obj = json.loads(path.read_text())
                run = json.loads((a.out / "audit.json").read_text())
                if run.get("version") == "2.0" and obj["version"] != 2:
                    raise ValueError("Version 2 scans require version 2 issues")
                if a.reader:
                    from reader_access import require_reader

                    require_reader(run, obj)
                for dest in (a.reader, a.brief, a.export_ledger):
                    if dest and (
                        dest.exists()
                        or dest.is_symlink()
                        or a.out.resolve() in dest.resolve().parents
                    ):
                        raise ValueError(
                            "Choose a fresh output outside the sealed scan"
                        )
                if a.reader and a.brief and a.reader.resolve() == a.brief.resolve():
                    raise ValueError("Provide distinct outputs")
                dests = [q.resolve() for q in (a.reader, a.brief, a.export_ledger) if q]
                if len(dests) != len(set(dests)):
                    raise ValueError("Provide different output files")
                if obj["version"] == 2:
                    if a.export_ledger:
                        with a.export_ledger.open("x") as f:
                            json.dump(
                                dict(
                                    audit_sha256=digest,
                                    issues_sha256=sha(path),
                                    decisions=ledger,
                                ),
                                f,
                                indent=2,
                            )
                    from priorities import route, write_brief

                    result["report_sections"] = dict(
                        Counter(route(i) for i in obj["issues"])
                    )
                    demo = run.get("args", {}).get("demo") is True
                    if a.brief:
                        if a.out.resolve() in a.brief.resolve().parents:
                            raise ValueError("Keep the brief outside the sealed run")
                        write_brief(obj, a.brief, ledger, demo=demo)
                    if a.reader:
                        from priorities import reader_report

                        reader_report(obj, a.reader, ledger, run["gaps"], demo=demo, folder=path.parent)
                elif a.brief or a.reader or a.export_ledger:
                    raise ValueError(
                        "Reader briefs need a version 2 review. Preserve the legacy file separately."
                    )
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            errors.append("Linked review: " + str(e))
    print(json.dumps(result, indent=2))
    sys.exit(1 if errors else 0)
