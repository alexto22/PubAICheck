"""Freeze an answer-free claim ledger, replay reported coordinates and retain disconfirming evidence."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import numpy as np

from attest import numeric_key, table_ref, formula
from linkage import coord
from read_series import read, require, sha
from reader_access import require_source
from trace import references
from verify import seal, verify

FIELDS = [
    "id",
    "file",
    "location",
    "claim",
    "outcome",
    "unit",
    "groups",
    "shared_or_derived",
    "disconfirming_check",
]


def permitted(p):
    p = Path(p)
    require(p.is_file() and not p.is_symlink(), "Use original unlinked files")
    require_source(p.resolve())
    return p.resolve()


def rows(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def packet(reader, access, claims):
    require(
        reader.is_dir() and not reader.is_symlink(), "Use an isolated reader directory"
    )
    access = permitted(access)
    claims = permitted(claims)
    reader = reader.resolve()
    require(not any(p.is_symlink() for p in reader.rglob("*")), "Remove linked inputs")
    src = {
        str(p.relative_to(reader)): p
        for p in reader.rglob("*")
        if p.is_file() and p.name != ".DS_Store"
    }
    require(0 < len(src) <= 500, "Use 1 to 500 reader files")
    entries = rows(access)
    require(
        len(entries) == len(src) and {e["File"] for e in entries} == set(src),
        "Access list must cover each reader file once by relative name",
    )
    inventory = {}
    for e in entries:
        p = permitted(src[e["File"]])
        state = e["Access status"].casefold().strip()
        require_source(p, state)
        require(
            e["Eligible"].strip().lower() == "yes" and state in {"public", "simulated"},
            "Access must be public or clearly labelled simulated",
        )
        link = e["Public URL or simulated packet"].strip()
        require(
            link and e["Version"].strip() and e["Access date"].strip(),
            "Missing URL or simulated packet, date or version",
        )
        if state == "public":
            require(
                link.startswith("https://") or link.startswith("http://"),
                "Provide public source URLs",
            )
            require_source(link, state)
        inventory[str(p)] = sha(p)
    notes = rows(claims)
    require(
        0 < len(notes) <= 500 and len({r["id"] for r in notes}) == len(notes),
        "Include 1–500 claims with unique IDs",
    )
    for r in notes:
        require(
            set(r) == set(FIELDS)
            and all(v and v.strip() for v in r.values())
            and r["file"] in src,
            "Use the complete pre-review claim fields and select an eligible file",
        )
    return dict(
        kind="pre-review",
        reader=inventory,
        access=entries,
        claims=notes,
        inputs={**inventory, str(access): sha(access), str(claims): sha(claims)},
        scope="Checks the packet and its hashes. A reviewer must confirm access and blinding. The timestamp is local, not a trusted time service.",
    )


def linked(lock, record):
    lock = Path(lock).resolve()
    doc = json.loads((lock / "challenge.json").read_text())
    check_files(doc, lock)
    require(
        doc["kind"] == "pre-review"
        and doc["reader"] == {k: v["sha256"] for k, v in record["inputs"].items()},
        "Scan and frozen reader files differ",
    )
    require(doc["utc"] < record["utc"], "Ledger was created after the scan finished")
    return doc


def check_files(doc, root):
    check = json.loads((root / "checksums.json").read_text())
    target = "mapping.json" if doc["kind"] == "mapping" else "challenge.json"
    require(
        target in check
        and all(
            root in (root / k).resolve().parents and sha(root / k) == v
            for k, v in check.items()
        ),
        "The saved record has changed",
    )
    for k, v in doc["inputs"].items():
        require(sha(permitted(k)) == v, "A challenge input has changed")
    if doc["kind"] == "pre-review":
        require(
            all(doc["inputs"].get(k) == v for k, v in doc["reader"].items()),
            "Reader hashes disagree",
        )
    elif doc["kind"] == "recheck":
        require(
            sha(Path(doc["scan"]) / "audit.json") == doc["audit_sha256"],
            "Scanner report changed",
        )
        if doc.get("lock"):
            lock = Path(doc["lock"])
            require(
                sha(lock / "challenge.json") == doc["ledger_sha256"],
                "Claim ledger has changed",
            )
            prior = json.loads((lock / "challenge.json").read_text())
            require(prior["kind"] == "pre-review", "Use a pre-review ledger")
            check_files(prior, lock)


def recheck_record(r, data):
    if r["plot"]:
        return dict(
            status="graphic only",
            reason="Re-extract and calibrate the plotted points independently. Do not treat graphic coordinates as measurements.",
        )
    path, sheet = numeric_key(r["source"], data["inputs"])
    p = permitted(path)
    if p.suffix.lower() not in {".xlsx", ".xlsm", ".csv", ".tsv"}:
        return dict(
            status="unsupported source", reason="Recheck native cells manually."
        )

    def spec(name, ref):
        return dict(id=name, file="src", sheet=sheet, cells=ref)

    specs = [spec("obs", table_ref(r))]
    if r.get("extension"):
        ex = r["extension"]
        specs.append(spec("extent", coord(r["axis"], r["line"], ex["first"], ex["n"])))
    if r["mode"] in ("covariate", "logcovariate"):
        require(r["axis"] == "column", "Non-column covariate not supported")
        specs.append(
            spec(
                "x", coord("column", r.get("covariate_column") or 1, r["first"], r["n"])
            )
        )
    if r["repeated_prefix"]:
        rep = r["repeated_prefix"][0]
        specs.append(
            spec("repeat", coord(r["axis"], r["line"], r["first"] + r["n"], rep["n"]))
        )
    original = read({"src": p}, specs)
    values = {
        k: np.array([z["value"] for z in v["cells"]], float)
        for k, v in original.items()
    }
    y = values["obs"]
    require(
        np.array_equal(y, r["observed"]),
        "Original cells differ from indexed observations",
    )
    x = values.get("x")
    if x is not None:
        require(
            np.array_equal(x, r["covariate"]), "Covariate differs from original cells"
        )
    take = np.asarray(r["draws"], dtype=int)
    seed = r["seed"]
    alternative = seed + 1 if seed < 2147483647 else seed - 1
    length = max(
        int(take.max()) + 2,
        ex["draw_offset"] + ex["n"] + 1 if "extent" in values else 0,
    )
    streams = list(references(r["generator"], [seed, alternative], length))
    require(len(streams) == 2, "Missing reference control")
    z = streams[0][1]
    control = streams[1][1]

    def test(draws):
        calc = formula(r, draws, x)
        error = abs(y - calc)
        return dict(
            matched=int(sum(error <= r["tolerance"])),
            max_abs_error=float(max(error)),
            predicted=calc.tolist(),
        )

    primary = test(z[take])
    same = primary["matched"] == len(y)
    shifted = test(z[take + 1])
    wrong = test(control[take])
    repn = 0
    if "repeat" in values:
        v = values["repeat"]
        repn = int(sum(y[: len(v)] == v))
        require(repn == len(v), "Repeated cells differ")
    natural = test(z[np.sort(take)]) if r["mode"] == "unordered" else None
    extension = None
    if "extent" in values:
        a = values["extent"]
        require(
            np.array_equal(a, ex["observed"]),
            "Changed observations in full-range comparison",
        )
        pred = formula(r, z[ex["draw_offset"] : ex["draw_offset"] + len(a)])
        bad = np.flatnonzero(abs(pred - a) > r["tolerance"]).tolist()
        require(bad == ex["exception_indices"], "Extended comparison did not reproduce")
        extension = dict(
            n=len(a),
            matched=len(a) - len(bad),
            differences=[
                dict(
                    cell=original["extent"]["cells"][i]["address"],
                    observed=float(a[i]),
                    predicted=float(pred[i]),
                )
                for i in bad
            ],
        )
    sourced = len(
        {
            cell["address"]
            for row in original.values()
            for cell in row["cells"]
            if cell["formula"]
        }
    )
    return dict(
        status="reproduced relationship" if same else "failed fixed replay",
        n=len(y),
        primary=primary,
        shifted=shifted,
        other_seed=alternative,
        other=wrong,
        unpermuted=natural,
        repeated_cells=repn,
        formula_cells=sourced,
        version=streams[0][2],
        cells=original,
        extension=extension,
        control_warning=max(shifted["matched"], wrong["matched"]) == len(y),
        interpretation="Same observations used for discovery. The controls neither calibrate a false-positive rate nor establish experimental origin. Check labels, plotting, simulation and formula caches.",
    )


def recheck_subset(r, data):
    name, title = numeric_key(r["source"], data["inputs"])
    path = permitted(name)
    spec = dict(
        id="series",
        file="src",
        sheet=title,
        cells=coord(r["axis"], r["line"], r["first"], r["source_n"]),
    )
    rows = read({"src": path}, [spec])["series"]["cells"]
    v = np.array([row["value"] for row in rows], float)
    pos = np.asarray(r["positions"], int)
    require(np.array_equal(v[pos], r["observed"]), "Changed subset observations")
    offsets = np.asarray(r["offsets"])
    order = np.asarray(r["draws"])

    def trial(seed, shift=0):
        z = np.random.RandomState(seed).random_sample(r["max_draw"] + 1)
        p = offsets + r["scale"] * z[(order + shift) % len(z)]
        return dict(
            matched=int(np.sum(abs(p - v[pos]) <= r["tolerance"])), predicted=p.tolist()
        )

    same = trial(5489)
    shifted = trial(5489, 1)
    wrong = trial(5490)
    return dict(
        status="reproduced subset"
        if same["matched"] == r["n"]
        else "failed fixed replay",
        n=r["n"],
        source_n=len(rows),
        primary=same,
        shifted=shifted,
        other=wrong,
        other_seed=5490,
        addresses=[rows[i]["address"] for i in pos],
        control_warning=max(shifted["matched"], wrong["matched"]) == r["n"],
        unmatched=len(rows) - r["n"],
        interpretation="These are selected, possibly nonconsecutive observations. Varying offsets and choices of subset cost evidence.",
    )


def recheck(scan, lock=None, picks=()):
    scan = scan.resolve()
    errors, warns, _ = verify(scan)
    require(not errors, "Invalid source scan. " + " ".join(errors))
    doc = json.loads((scan / "audit.json").read_text())
    data = json.loads((scan / "screening.json").read_text())
    if lock:
        ledger = linked(lock, doc)
    recs = (data.get("replays") or []) + data.get("interspersed", [])
    require(set(picks) <= {r["signal"] for r in recs}, "Unknown replay ID")
    rows = []
    selected = [r for r in recs if not picks or r["signal"] in picks]
    require(len(selected) <= 50, "Use --signal to recheck at most 50 replays together")
    for r in selected:
        try:
            out = (
                recheck_subset(r, doc)
                if r.get("coverage") == "subset"
                else recheck_record(r, doc)
            )
        except Exception as exc:
            out = dict(status="unverified", reason=f"{type(exc).__name__} {exc}")
        rows.append(
            dict(
                signal=r["signal"],
                location=r["location"],
                generator=r["generator"],
                seed=r["seed"],
                mode=r.get("mode", "subset"),
                **out,
            )
        )
    originals = {
        str(scan / k): sha(scan / k)
        for k in ("audit.json", "screening.json", "checksums.json")
    }
    originals.update(
        {k: v["sha256"] for k, v in doc["inputs"].items() if "sha256" in v}
    )
    if lock:
        originals[str(lock.resolve() / "challenge.json")] = sha(
            lock.resolve() / "challenge.json"
        )
    return dict(
        kind="recheck",
        scan=str(scan),
        audit_sha256=sha(scan / "audit.json"),
        warnings=warns,
        inputs=originals,
        lock=str(lock.resolve()) if lock else None,
        ledger_sha256=sha(lock / "challenge.json") if lock else None,
        claims=ledger["claims"] if lock else [],
        rechecks=rows,
        unselected_replays=len(recs) - len(rows),
        scope="Independent reading of the same public cells and a fixed numerical replay. Review visible evidence for and against every claim separately.",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="mode", required=True)
    freeze = cmd.add_parser(
        "freeze",
        help="Record the eligible reader packet and claim ledger before looking at alerts.",
    )
    for field in ("reader", "access", "claims", "out"):
        freeze.add_argument("--" + field, type=Path, required=True)
    second = cmd.add_parser(
        "recheck",
        help="Reread original values and try disconfirming controls with coefficients fixed.",
    )
    second.add_argument("scan", type=Path)
    second.add_argument("--lock", type=Path)
    second.add_argument("--signal", action="append", default=[])
    second.add_argument("--out", type=Path, required=True)
    a = parser.parse_args()
    try:
        os.umask(0o077)
        require(
            not a.out.is_symlink() and not a.out.exists(), "Use a new output folder"
        )
        dst = a.out.resolve()
        if a.mode == "freeze":
            require(
                a.reader.resolve() not in dst.parents,
                "Keep ledger outside reader files",
            )
            info = packet(a.reader, a.access, a.claims)
        else:
            require(
                a.scan.resolve() not in dst.parents
                and (not a.lock or a.lock.resolve() not in dst.parents),
                "Keep recheck outside the frozen reports",
            )
            info = recheck(a.scan, a.lock, a.signal)
        require(
            all(sha(permitted(k)) == v for k, v in info["inputs"].items()),
            "Changed source during run",
        )
        info.update(
            utc=datetime.now(timezone.utc).isoformat(),
            version="0.10.1-alpha",
            script=sha(Path(__file__)),
        )
        dst.mkdir(parents=True)
        (dst / "challenge.json").write_text(
            json.dumps(info, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        )
        if a.mode == "recheck":
            with (dst / "challenge.csv").open("w", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(
                    [
                        "signal",
                        "candidate",
                        "claim_id",
                        "supporting_evidence",
                        "contrary_evidence",
                        "benign_explanation",
                        "impact",
                        "needed_record",
                        "decision",
                    ]
                )
                for v in info["rechecks"]:
                    writer.writerow([v["signal"], v["status"]] + [""] * 7)
            print(
                "Rechecked",
                len(info["rechecks"]),
                "replays,",
                sum(r["status"].startswith("reproduced ") for r in info["rechecks"]),
                "reproduced. Inspect controls and any exclusions.",
            )
        else:
            print(
                "Recorded",
                len(info["claims"]),
                "claims and",
                len(info["reader"]),
                "reader sources.",
            )
        seal(dst)
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        IndexError,
        AttributeError,
    ) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
