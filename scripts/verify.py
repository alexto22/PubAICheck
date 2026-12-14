"""Verify local run outputs and optional human decisions. Never change evidence."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path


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


def verify(out, complete=False):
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
        warnings.append(f"{len(d['gaps'])} coverage limitations. See audit.json.")
    signals = {x["id"]: x for x in d["signals"]}
    if len(signals) != len(d["signals"]):
        errors.append("Duplicate signal IDs")
    tables = None
    for key, h in signals.items():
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
    ledger = json.loads((out / "review.json").read_text())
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--complete",
        action="store_true",
        help="require all signals to have documented dispositions",
    )
    a = parser.parse_args()
    errors, warnings, counts = verify(a.out.resolve(), a.complete)
    print(json.dumps(dict(errors=errors, warnings=warnings, ledger=counts), indent=2))
    sys.exit(1 if errors else 0)
