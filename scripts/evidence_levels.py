"""Index the numerical evidence in six verified stage ledgers.

Each row points back to its stage record. Counts represent overlapping leads,
never independent studies. A matched value means agreement at the recorded
tolerance under the fitted rule, not reproduction of a raw observation.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

STAGES = ("audit", "sweep", "patterns", "extensions", "approximate", "fields")
REPORT = "numerical-evidence.json"
ALL = "all compared values within tolerance"
PART = "partial value agreement"
ORDER = "ordering only"
PROFILE = "profile, difference or contrast"
FIT = "model or resemblance only"
UNKNOWN = "matched value count unavailable"
UNCLEAR = "inconsistent counts, inspect the original"


def integer(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= 12:
        return int(value)
    return None


def classify(kind, n, matched, *, stage="", exceptions=None):
    """Never infer a full match from correlation, ordering, or missing counts."""
    label = str(kind or "").strip().lower()
    total, hit = integer(n), integer(matched)
    if label in {"ordering only", "monotone order", "rank only", "rank agreement"}:
        return ORDER
    if any(term in label for term in ("fluctuation", "filtered", "map difference",
                                      "replicate contrast", "local affine profile", "repeated shape", "detrended")):
        return PROFILE
    if stage in ("approximate", "extensions") or label in {
            "approximate only", "paired resemblance", "rounded response fit",
            "conditional rounded fit", "unit interval grid"}:
        return FIT
    if total is None or hit is None:
        return UNKNOWN
    if total <= 0 or not 0 <= hit <= total:
        return UNCLEAR
    if exceptions and hit == total:
        return UNCLEAR
    if hit == 0:
        return FIT
    return ALL if hit == total else PART


def record(stage, index, item):
    if stage == "audit":
        data = item["details"]
        label = item["test"]
        if "generator" not in data and not re.search(r"generator|RNG|stream|replay", label, re.I):
            return None
    else:
        data = item
        label = item.get("kind") or item.get("grade") or item.get("method") or ""
    n = integer(data.get("n", data.get("length")))
    m = integer(data.get("matched", data.get("count")))
    level = classify(label, n, m, stage=stage, exceptions=data.get("exceptions"))
    result = dict(stage=stage, index=index, kind=label, evidence=level, compared=n,
                  matched=m, context=bool(data.get("context")), grade_only=level in (ORDER, PROFILE, FIT))
    # Keep counts for an approximate fit visible without calling it a replay.
    if m is not None and n and 0 <= m <= n:
        result["not_matched"] = n - m
    for k in ("exception_cells", "withheld", "withheld_matched", "withheld_cells",
              "shared_draws", "sample_cells", "transform", "stride", "adjusted_p", "assumption",
              "possible_header", "linked_groups", "group_checks", "alternative_boundaries"):
        if k in data:
            result[k] = data[k]
    if data.get("stream_checks"):
        result["stream_checks"] = [
            {k:r[k] for k in ("transform", "withheld", "withheld_cells", "adjusted_p",
                              "shared_draws", "assumption") if k in r}
            for r in data["stream_checks"]]
    if data.get("prefix_checks"):
        result["prefix_checks"] = [
            {k: h[k] for k in ("withheld", "withheld_matched", "withheld_cells", "exception_cells")}
            for h in data["prefix_checks"]]
    return result


def index(root):
    """Bind each row to the exact stage document and coverage file."""
    blob = (root / "coverage.json").read_bytes()
    coverage = json.loads(blob)
    if set(coverage) != set(STAGES):
        raise ValueError("Expected exactly the six stage records")
    pinned = {}
    rows = []
    for stage in STAGES:
        meta = coverage[stage]
        path = root / stage
        name = stage + ".json"
        ledger = (path / "checksums.json").read_bytes()
        body = (path / name).read_bytes()
        if (meta["state"] != "verified" or sha256(ledger).hexdigest() != meta["checksum"]
                or sha256(body).hexdigest() != json.loads(ledger)[name]):
            raise ValueError("Unverified or changed stage " + stage)
        pinned[stage] = sha256(body).hexdigest()
        data = json.loads(body)
        items = data["signals" if stage == "audit" else "records"]
        if meta["raw"] != len(items):
            raise ValueError("Inconsistent stage count " + stage)
        for i, item in enumerate(items):
            row = record(stage, i, item)
            if row is not None:
                rows.append(row)
    return dict(coverage_sha256=sha256(blob).hexdigest(), ledgers=pinned,
                interpretation="Counts refer to overlapping leads. Check the original cells, "
                               "exceptions, fitted rule and tolerance. Indices start at zero.",
                counts=dict(Counter(r["evidence"] for r in rows)), records=rows)


def save(root):
    doc = index(root)
    with (root / REPORT).open("x", encoding="utf-8", newline="\n") as out:
        json.dump(doc, out, ensure_ascii=False, allow_nan=False, indent=1)
    return doc


def check(root):
    if index(root) != json.loads((root / REPORT).read_bytes()):
        raise ValueError("The evidence index differs from the verified ledgers")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("investigation", type=Path)
    args = parser.parse_args()
    check(args.investigation)
    print("Numerical index agrees with all six saved ledgers. Verify original inputs separately.")
