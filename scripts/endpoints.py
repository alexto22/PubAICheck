"""Check for exact changes of scale between saved Prism XY rows and grouped endpoints."""

import csv
import io
import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation, localcontext

from openpyxl.utils import get_column_letter


def labels(z, graphs):
    """Saved byte fragments are hints. Their visibility or use as axis labels is unknown."""
    budget = 48_000_000
    for group in graphs:
        key = "graphs/" + group["uid"] + "/data.bin"
        group["text_fragments"] = []
        try:
            member = z.getinfo(key)
        except KeyError:
            continue
        if member.file_size > min(2_000_000, budget):
            group["fragment_status"] = "Skipped by graph byte budget"
            continue
        raw = z.read(member)
        budget -= len(raw)
        for m in re.finditer(rb"[ -~]{4,160}", raw):
            text = m.group().decode("ascii")
            if (
                text.endswith("-")
                and re.search("[a-zA-Z]{3}", text)
                and not re.search("^[XY][0-9]*Title-$", text)
            ):
                group["text_fragments"].append(
                    dict(member=key, offset=m.start(), text=text)
                )
                if len(group["text_fragments"]) >= 10:
                    break
        group["fragment_status"] = (
            "First ten ASCII fragments ending with a hyphen. Check the actual graph."
        )


def values(z, t):
    rs = []
    with io.TextIOWrapper(z.open(t["path"]), encoding="utf-8-sig", newline="") as f:
        for i, row in enumerate(csv.reader(f, strict=True), 1):
            if i > 2000 or len(row) > 2048:
                raise ValueError("table shape beyond endpoint limits")
            cells = []
            for j, s in enumerate(row, 1):
                token = s.strip()
                if not token:
                    continue
                if len(token) > 40 or not re.fullmatch(
                    r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", token
                ):
                    raise ValueError("non-numeric or long token")
                v = Decimal(token)
                if not v.is_finite() or abs(v.as_tuple().exponent) > 160:
                    raise ValueError("nonfinite or extreme exponent")
                cells.append((j, i, v, token))
            rs.append(cells)
    return rs


def screen(z, links):
    labels(z, links["graphs"])
    targets = defaultdict(list)
    series = []
    limits = []
    budget = 8_000_000
    scope = dict(
        xy_input_tables=0,
        column_input_tables=0,
        eligible_xy_rows=0,
        eligible_endpoint_tables=0,
        same_length_pairs=0,
        compared=0,
        omitted=limits,
    )
    for t in links["tables"]:
        if t["role"] != "input sheet" or len(t["sheets"]) != 1:
            continue
        layout = t["sheets"][0]["layout"]
        if layout not in ("column", "xy"):
            continue
        scope[layout + "_input_tables"] += 1
        length = z.getinfo(t["path"]).file_size
        if length > min(1_000_000, budget):
            limits.append(t["path"] + " · byte limit")
            continue
        budget -= length
        try:
            rs = values(z, t)
        except (UnicodeError, ValueError, csv.Error, InvalidOperation) as e:
            limits.append(t["path"] + " · " + str(e)[:125])
            continue
        if layout == "xy":
            for row in rs:
                if not row or row[0][0] != 1:
                    continue
                seq = row[1:]
                if not 6 <= len(seq) <= 512 or len({s[2] for s in seq}) < 5:
                    continue
                series.append((t, row[0], seq))
        else:
            seq = sorted(k for row in rs for k in row)
            if not 6 <= len(seq) <= 512 or len({s[2] for s in seq}) < 5:
                continue
            targets[len(seq)].append((t, seq))
    scope["eligible_xy_rows"] = len(series)
    scope["eligible_endpoint_tables"] = sum(map(len, targets.values()))
    scope["same_length_pairs"] = sum(len(targets[len(a)]) for _, _, a in series)
    matches = []
    ref = lambda c: get_column_letter(c[0]) + str(c[1])
    for left, key, a in series:
        for right, b in targets[len(a)]:
            if scope["compared"] >= 50000 or len(matches) >= 50:
                limits.append("pair or saved-match budget exhausted")
                return dict(coverage=scope, matches=matches)
            scope["compared"] += 1
            ix = next(i for i, x in enumerate(a) if x[2] != 0)
            x, y = a[ix][2], b[ix][2]
            if y == 0:
                continue
            with localcontext() as context:
                # 40 characters per source token. Cross-products are exact at 96 digits.
                context.prec = 96
                if not all(v[2] * y == w[2] * x for v, w in zip(a, b, strict=True)):
                    continue
                context.prec = 16
                factor = str((y / x).normalize())
            records = [
                dict(xy=ref(v), value_xy=v[3], endpoint=ref(w), value_endpoint=w[3])
                for v, w in zip(a, b, strict=True)
            ]
            matches.append(
                dict(
                    left=left["path"],
                    right=right["path"],
                    xy_sha256=left["sha256"],
                    endpoint_sha256=right["sha256"],
                    x_cell=ref(key),
                    x=key[3],
                    n=len(a),
                    scale=factor,
                    anchor=records[ix],
                    pairs=records,
                    xy_graphs=left["graph_ids"],
                    endpoint_graphs=right["graph_ids"],
                    note="Every nonblank Y value in this row matches a complete column-major table by one ratio. Check blanks, group order, exclusions, units, sample IDs, derivation and the submitted version. Stored labels are unverified.",
                )
            )
    return dict(coverage=scope, matches=matches)


def integrate(a):
    groups = defaultdict(list)
    for name, meta in a.meta.items():
        p = meta.get("prism_links", {}).get("endpoint_check", {})
        for m in p.get("matches", []):
            groups[
                (
                    m["left"],
                    m["right"],
                    m["xy_sha256"],
                    m["endpoint_sha256"],
                    m["x_cell"],
                )
            ].append((name, m))
    for rows in groups.values():
        value = rows[0][1]
        loc = [p + "::" + value[k] for p, _ in rows for k in ("left", "right")]
        a.hit(
            "Prism row and endpoint proportional",
            loc,
            dict(value, projects=[p for p, _ in rows], copies=len(rows)),
        )
