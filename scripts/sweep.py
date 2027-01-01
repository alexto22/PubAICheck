"""Optional second pass for longer sequences, matrices, partial export and filtered profiles."""

import argparse
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
import json
import numpy as np
from openpyxl.utils import range_boundaries, get_column_letter as col
from long_search import (
    run,
    detrended,
    texture_supported,
    forward,
    longest,
    distinct_match,
    schedule,
    rounded,
)
from sweep_inputs import gather
from read_series import sha, require, read
from reader_access import require_reader, require_source
from trace import references
from verify import verify, seal


def pinned(scan):
    scan = scan.resolve()
    errors, warnings, _ = verify(scan)
    require(not errors, "Check the original scan first. " + " ".join(errors))
    audit = json.loads((scan / "audit.json").read_text())
    require_reader(audit)
    require(
        audit.get("skill_version") in ("0.4.0-alpha", "0.5.0-alpha", "0.6.0-pilot", "0.7.0-alpha", "0.8.0-dev", "0.10.0-dev", "0.10.0-alpha", "0.10.1-alpha", "0.11.0-dev"),
        "Use a verified release scan",
    )
    inputs = {k: v["sha256"] for k, v in audit["inputs"].items() if v.get("sha256")}
    # A file explicitly skipped by audit cannot enter downstream checks.
    skipped=[]
    for name,meta in audit['inputs'].items():
        if name in inputs:continue
        limit=audit.get('args',{}).get('max_mb',200)*1000000
        if meta.get('bytes',0)>limit and not Path(name).is_symlink() and Path(name).stat().st_size==meta['bytes']:
            skipped.append(name)
    if skipped:
        warnings=list(warnings)+['Oversized file omitted from follow-up: '+n for n in skipped]
        audit=dict(audit,inputs={k:v for k,v in audit['inputs'].items() if k not in skipped})
    return audit, dict(
        scan=str(scan),
        audit=sha(scan / "audit.json"),
        checksums=sha(scan / "checksums.json"),
        inputs=inputs,
        source_warnings=warnings,
    )


@lru_cache(maxsize=8)
def pair(engine, seed, n):
    return list(
        references(engine, [seed, seed + 1 if seed < 2147483647 else seed - 1], n)
    )


def coords(r):
    left, top, right, bottom = range_boundaries(r["range"])
    require(
        1 <= top <= bottom <= 1048576 and 1 <= left <= right <= 16384, "Invalid block"
    )
    require(
        12 <= r["n"] == (bottom - top + 1) * (right - left + 1) <= 10000,
        "Invalid block dimensions",
    )
    require(r["order"] in ("row-major", "column-major"), "Invalid order")
    if left == right or top == bottom:
        require(
            r["order"] == ("column-major" if left == right else "row-major"),
            "Series orientation changed",
        )
        return [r["range"]]
    require(right - left < 64 and bottom - top < 64, "Matrix size limit")
    return [f"{col(left)}{i}:{col(right)}{i}" for i in range(top, bottom + 1)]


def load_values(rows, inputs):
    """Use the separate explicit cell reader and require all rows for each rectangle."""
    sources = {}
    count = 0
    for r in rows:
        name = r["source"]
        require(name in inputs, "Source outside pinned packet")
        require_source(name)
        sources.setdefault((name, r["sheet"]), set()).update(coords(r))
        count += r["n"]
    require(count <= 240000 and len(rows) <= 200, "Split large sweep evidence")
    data = {}
    for (path, sheet), ranges in sources.items():
        ordered = sorted(ranges)
        for start in range(0, len(ordered), 400):
            specs = [
                dict(id="j" + str(i), file="public", sheet=sheet, cells=v)
                for i, v in enumerate(ordered[start : start + 400])
            ]
            decoded = read({"public": Path(path)}, specs)
            for spec in specs:
                data[path, sheet, spec["cells"]] = decoded[spec["id"]]["cells"]
    for r in rows:
        raw = [data[r["source"], r["sheet"], ref] for ref in coords(r)]
        if r["order"] == "column-major" and len(raw) > 1:
            raw = list(zip(*raw))
        yield [v for line in raw for v in line]


def support(r, cells):
    eng, seed, off = r["generator"], r["seed"], r["draw_offset"]
    limit = next(
        (limit for e, keys, limit in schedule() if e == eng and seed in keys), None
    )
    require(
        limit is not None
        and type(off) is int
        and 0 <= off <= limit
        and r["review_only"],
        "Undeclared sweep reference",
    )
    y = np.asarray([c["value"] for c in cells], float)
    require(len(y) == r["n"] and np.isfinite(y).all(), "Original values incomplete")
    (_, z, version), (alt, control, _) = pair(eng, seed, limit + 10002)
    note = dict(
        alternate_seed=alt,
        version=version,
        formula_cells=sum(int(c["formula"] is not None) for c in cells),
    )
    if r["kind"] == "filtered profile":
        require(len(y) >= 128, "Profile too short")
        fit = detrended(y, z, off)
        near = detrended(y, z, off + 1)
        other = detrended(y, control, off)
        require(
            texture_supported(fit)
            and all(
                abs(fit[k][p] - r["support"][k][p]) <= 1e-9 * max(1, abs(fit[k][p]))
                for k in fit
                for p in ("r", "slope")
            ),
            "Changed filtered support",
        )
        return dict(
            **note,
            shifted=near,
            alternate=other,
            control_warning=texture_supported(near) or texture_supported(other),
            status="filtered relationship only",
            observations=y.tolist(),
        )
    require(r["kind"] == "fixed replay", "Unknown sweep lead")
    pos = r["anchor_index"]
    require(
        type(pos) is int and 0 <= pos <= len(y) - 10 and r["anchor_length"] == 10,
        "Invalid anchor",
    )
    a, b, rule, digits, tol = r["model"]
    mode = rule.removeprefix("absolute ")
    require(
        mode in ("unrounded", "places", "significant")
        and np.isfinite([a, b, tol]).all()
        and b,
        "Invalid model",
    )
    require(
        (mode == "unrounded" and digits is None)
        or (type(digits) is int and 0 <= digits <= 10 and mode != "unrounded"),
        "Invalid export precision",
    )
    anchor = y[pos : pos + 10]
    require(
        tol
        == max(
            10 * float(abs(np.spacing(abs(anchor).max()))),
            float(np.std(anchor)) * 1e-11,
        )
        and 0 < tol <= 1e-5 * np.std(anchor),
        "Incorrect check tolerance",
    )
    offset = off - pos
    ok, p, t = forward(y, z, offset, r["model"])
    require(
        distinct_match(y, ok)
        and int(ok.sum()) == r["matched"]
        and longest(ok) == r["longest"]
        and ok[pos : pos + 10].all(),
        "Replay does not reproduce the recorded range",
    )
    bad = np.flatnonzero(~ok)
    matched = np.flatnonzero(ok)
    negative = np.flatnonzero((a + b * z[t[ok]]) < 0)
    if rule.startswith("absolute "):
        require(len(negative) >= 2 and y.min() >= 0, "Unjustified fold")
    shifted = forward(y, z, offset + 1, r["model"])[0]
    wrong = forward(y, control, offset, r["model"])[0]
    prefix = []
    require(len(r["prefix_check"]) <= 1, "Unexpected extra gaps")
    for g in r["prefix_check"]:
        start, end = g["first_index"], g["end_index"]
        require(
            0 <= start <= end - 4
            and end <= pos
            and t[start] >= 1
            and not ok[start:end].any()
            and ok[end]
            and t[end] - 1 == g["omitted_draw"],
            "Invalid gap history",
        )
        draws = t[start:end] - 1
        expected = rounded(a + b * z[draws], rule, digits)
        require(
            (abs(expected - y[start:end]) <= tol).all(),
            "Additional prefix did not replay",
        )
        prefix.append(
            dict(
                addresses=[c["address"] for c in cells[start:end]],
                draws=draws.tolist(),
                unobserved_prediction=float(
                    rounded(a + b * z[[g["omitted_draw"]]], rule, digits)[0]
                ),
                shifted_matches=int(ok[start:end].sum()),
                other_matches=int(
                    (
                        abs(
                            rounded(a + b * control[draws], rule, digits) - y[start:end]
                        )
                        <= tol
                    ).sum()
                ),
            )
        )
    return dict(
        **note,
        status="verified numerical relationship",
        matched=int(ok.sum()),
        observations=y.tolist(),
        addresses=[c["address"] for c in cells],
        predictions=[float(v) if k >= 0 else None for v, k in zip(p, t)],
        matched_indices=matched.tolist(),
        nonmatching_indices=bad.tolist(),
        reflected_indices=matched[negative].tolist()
        if rule.startswith("absolute ")
        else [],
        shifted=int(shifted[ok].sum()),
        alternate=int(wrong[ok].sum()),
        additional_prefix=prefix,
        control_warning=bool(shifted[ok].all() or wrong[ok].all()),
    )


def compute(scan):
    audit, info = pinned(scan)
    blocks, scope = gather(audit)
    recs = run(blocks, scope)
    selected = []
    points = 0
    for r in sorted(
        recs, key=lambda v: (v["kind"] != "fixed replay", -v.get("matched", 0), -v["n"])
    ):
        if points + r["n"] > 240000 or len(selected) >= 200:
            scope["gaps"].append(
                [r["source"], r["sheet"], "Extended output limit. Split inputs."]
            )
            break
        points += r["n"]
        selected.append(r)
    for i, (r, cells) in enumerate(
        zip(selected, load_values(selected, info["inputs"]), strict=True), 1
    ):
        r["id"] = f"S{i:03d}"
        r["verification"] = support(r, cells)
    for name, h in info["inputs"].items():
        require(sha(Path(name)) == h, "Source changed during scan")
    return dict(
        **info,
        kind="extended review",
        utc=datetime.now(timezone.utc).isoformat(),
        scope=scope,
        records=selected,
        limits="Exploratory search. Overlaps and matrix orders are dependent. Check plotting, simulation, ordinary processing and controls. Filtered profiles describe fluctuations only. No score measures intent or gives a false-positive probability.",
    )


def check(record):
    _, meta = pinned(Path(record["scan"]))
    require(
        all(record[k] == meta[k] for k in ("scan", "audit", "checksums", "inputs")),
        "Links to primary scan changed",
    )
    rows = record["records"]
    for i, (r, values) in enumerate(
        zip(rows, load_values(rows, meta["inputs"]), strict=True), 1
    ):
        require(
            r["id"] == f"S{i:03d}" and r["verification"] == support(r, values),
            "Verification or ID changed",
        )
    return dict(
        errors=[],
        warnings=meta["source_warnings"]
        + [
            str(len(record["scope"]["gaps"]))
            + " extended coverage notes. See sweep.json."
        ],
        originals_checked=len(meta["inputs"]),
    )


def summary(record):
    import html

    def esc(text):
        return (
            html.escape(str(text))
            .replace("\n", " ")
            .replace(chr(96), "&#96;")
            .replace("[", "&#91;")
        )

    lines = [
        "# Extended review of visible numerical tables",
        "",
        record["limits"],
        "",
        f"{len(record['records'])} review records across {record['scope']['blocks']} candidate ranges. Inspect {len(record['scope']['gaps'])} coverage notes and the excluded formats in sweep.json.",
        "",
    ]
    for r in record["records"]:
        z = r["verification"]
        if r["kind"] == "fixed replay":
            head = f"{r['matched']} of {r['n']} values reproduced"
            body = f"The longest uninterrupted run contains {r['longest']} positions. The shifted and alternate references reproduced {z['shifted']} and {z['alternate']} of the selected positions."
            if z["additional_prefix"]:
                body += " A separate partial check is consistent with a skipped reference draw. The raw series does not establish an exclusion."
            if z["reflected_indices"]:
                body += " The fit uses an absolute value. Check sign conventions and processing."
        else:
            head = "Only the high-frequency fluctuations aligned"
            body = f"Third-difference correlations were {r['support']['first']['r']:.8f} in the first 48, {r['support']['last']['r']:.8f} in the last 48 and {r['support']['whole']['r']:.8f} in the whole range."
        lines += [
            f"## {r['id']} · {head}",
            "",
            f"{esc(Path(r['source']).name)} · {esc(r['sheet'])} · {r['range']} · {r['order']}",
            "",
            f"{r['generator']} with seed {r['seed']}, starting at draw {r['draw_offset']} for the selected anchor. {body}",
            "",
            r["interpretation"],
            "",
        ]
        if z["control_warning"]:
            lines += ["**A control also matches. Do not rely on this signal.**", ""]
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scan", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    try:
        require(not a.out.exists() and not a.out.is_symlink(), "Choose a new directory")
        require(
            a.scan.resolve() not in a.out.resolve().parents,
            "Keep the sweep outside the scan",
        )
        doc = compute(a.scan)
        require(
            all(Path(f).parent not in a.out.resolve().parents for f in doc["inputs"]),
            "Keep output outside reader directories",
        )
        data = json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False)
        a.out.mkdir(parents=True)
        (a.out / "sweep.json").write_text(data + "\n")
        (a.out / "summary.md").write_text(summary(doc))
        seal(a.out)
        print(
            len(doc["records"]),
            "extended review records.",
            len(doc["scope"]["gaps"]),
            "coverage notes. See sweep.json.",
        )
    except (OSError, ValueError, KeyError, TypeError, IndexError, ArithmeticError) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
