"""Inspection order for machines. Publication decisions require a human review."""

import re
from collections import defaultdict

ORDER = (
    "Inspect the measured values",
    "Check the experimental context",
    "Supporting checks",
    "Document structure",
    "Check statistical reporting",
    "Check model evaluation",
)
PRESENTATIONS = (
    "source",
    "independence",
    "result",
    "interpretation",
    "display",
    "unknown",
)


def tier(h):
    t = h["test"]
    if "replay_index" in h["details"]:
        return 2 if h["details"].get("grade") == "context" else 0
    if t.startswith("agreement /") or t == "RNG interspersed subset":
        return 0
    if t.startswith("model /"):
        return 5
    if t.startswith("reporting /"):
        return 4
    if t.startswith(("curve /", "formula /")):
        return 1
    a = h["locations"]
    if len(a) == 2 and all(isinstance(x, str) for x in a):
        small, big = sorted(a, key=len)
        if re.search(r"\.pdf page [0-9]+$", small, re.I) and big.startswith(
            small + " object "
        ):
            return 3
    if t in (
        "paired series rule",
        "short ordered column match",
        "repeated block in a series",
        "RNG sequence candidate",
        "ordered RNG match",
        "rounded stream lead",
        "ordered series repeated",
        "ordered block repeated",
        "series in reverse order",
        "permuted measurements",
        "exact multichannel event overlap",
        "shared count profiles",
        "repeated count profiles",
        "within-image registration",
    ):
        return 0
    if t == "date-like entries in gene column":
        return 1
    if t == "image registration":
        return 2 if h["details"].get("shared_layout_risk") else 0
    if t.startswith("table /"):
        kind = t.split("/")[-1].strip()
        if any(
            k in kind
            for k in (
                "digit",
                "decimal",
                "rounding",
                "rounded_",
                "arithmetic_progression",
                "dispersed",
                "fraction",
                "small_diff",
                "local_ratio_run",
                "overlap",
            )
        ):
            return 2
    if t == "identical display plane" and min(h["details"]["shape"]) < 32:
        return 3
    return 1


def shared_axis(h):
    """Only recognize an axis if each whole column segment has its own label."""
    if h["test"] not in ("ordered series repeated", "ordered block repeated",
                         "short ordered column match", "repeated block in a series"):
        return
    labels = h["details"].get("nearby_text_unverified", [])
    if len(labels)<2 or len(labels)!=len(h["locations"]):
        return
    names = []
    for row, loc in zip(labels,h["locations"]):
        span = row["range"]
        match = re.fullmatch(r"([A-Z]+)(\d+):\1(\d+)",span)
        if not match or not str(loc).endswith("!"+span):
            return
        col, start, end = match.groups()
        if int(end)<=int(start):
            return
        name = str(row["nearby"].get(col+str(int(start)-1),"")).strip().casefold()
        if not re.fullmatch(r"(time|wavelength|frequency|distance)(?:\s*\((?:s|ms|min|h|nm|hz|khz|mm|cm)\))?",name):
            return
        names.append(name)
    if len(set(names))==1:
        return names[0]


def for_review(data, h):
    """Attach block details only in the view. Keep the original detector record intact."""
    block = data.get("coverage", {}).get("table_review", {}).get("blocks", {}).get(h["id"])
    return dict(h, review_block=block) if block else h


def block_label(block):
    rows, cols = block["rows"], block["columns"]
    if block.get("kind") == "segments":
        exact = block["exact"]
        return f"These series match at {exact:,} of {rows:,} aligned positions and differ at {rows-exact:,}."
    if block.get("kind") == "flat":
        return f"Each of these {cols} columns stays constant for {rows:,} rows."
    if block.get("kind") == "columns":
        return f"These {cols} columns contain the same {rows:,} values in the same order."
    if block.get("kind") == "differences":
        n = block["equal"]
        k = len(block["frequencies"])
        return f"The values match in {n:,} of {rows:,} rows. The difference takes {k} distinct values, including zero."
    if block.get("permuted"):
        return f"Both tables contain the same {rows:,} rows across {cols} columns, in a different order."
    return f"The same {rows * cols:,} values appear in both regions ({rows:,} rows × {cols} columns)."


def review_priority(h):
    """Display priority only. Never change the saved queue or a review decision."""
    if h.get("review_block"):
        return 1, "Review the full ranges together. Check the labels and whether the same source was expected."
    d = h["details"]
    test = h["test"]
    if "replay_index" in d and d.get("grade") == "replay":
        return 0, "Generator replay matched. Check declared simulation and how the values were used."
    if test == "identical display plane" and tier(h) != 3:
        return 0, "Identical display pixels. Check for a shared source or a repeated export."
    if d.get("numbering_context"):
        cells = dict.fromkeys(f"{r['header']} ({r['cell']})" for r in d["numbering_context"])
        return 2, "Numbering under " + ", ".join(cells) + ". Check whether ranks are outcomes."
    if test == "table / identical_after_rounding":
        return 2, "Values coincide after rounding. Check original precision and expected variation."
    if test == "table / missing_last_digits":
        return 2, "Check instrument resolution, rounding and export precision before interpreting absent digits."
    axis = shared_axis(h)
    if axis:
        return 2, "Both ranges are labelled " + axis + ". Check whether these are shared measurement coordinates."
    if test == "short ordered column match":
        return 1, d["assumption"]
    if test == "table / digit_distribution":
        return 2, "Descriptive digit counts only."
    if test in ("image registration", "within-image registration") and d.get("shared_layout_risk"):
        return 2, "Weak support away from shared graphics. Check labels, axes and acquisition noise."
    if tier(h) == 3:
        return 2, "Possible document structure or small display element."
    return 1, "Check the source and plausible explanations before reporting."


def label(h):
    if h.get("review_block"):
        return block_label(h["review_block"])
    kind = h["test"]
    d = h["details"]
    if "replay_index" in d:
        role = "Check the stated use · " if d["grade"] == "context" else ""
        name = {
            "ordered": "in sequence",
            "trend": "after a fitted trend",
            "covariate": "after a fitted covariate",
            "unordered": "after reordering",
            "lognormal": "after exponentiation",
            "logcovariate": "after fitting a log-linear response",
            "logit": "on a logistic scale",
            "clipped": "with fitted boundary clipping",
            "interleaved": "at alternating draws",
        }[d["mode"]]
        rep = d.get("repeated_prefix", [])
        trail = f". The first {rep[0]['n']} repeat" if rep else ""
        return f"{role}{d['n']} values match {d['generator']} {name}, seed {d['seed']}{trail}"
    if kind == "RNG interspersed subset":
        return f"{d['n']} of {d['source_n']} values match a subset of a standard uniform stream"
    if kind.startswith(
        ("reporting /", "formula /", "curve /", "model /", "agreement /")
    ):
        return d.get("label", kind)
    if kind == "image registration" and d.get("shared_layout_risk"):
        return "Check shared annotations and acquisition texture before interpreting this alignment"
    if kind == "date-like entries in gene column":
        return f"{d['hits']} of {d['nonblank']} nonempty labels look like dates. Verify the field and original export."
    if kind == "paired series rule":
        s = f"{d['matched']} of {d['n']} paired values agree with multiplication by {d['scale']:.9g}"
        if d["intercept"]:
            s += f" and an offset of {d['intercept']:.9g}"
        return s
    if kind == "short ordered column match":
        precision = "stored values" if d["decimal_places"] is None else f'{d["decimal_places"]} decimal places'
        return f'{d["matched"]} of {d["n"]} in order at {precision} · adjusted P = {d["adjusted_p"]:.3g}'
    if kind == "repeated block in a series":
        return f"{d['n']} values repeated in the same {d['axis']}"
    if kind in ("ordered series repeated", "ordered block repeated"):
        return f"{d['n']} values in the same order in {d['occurrences']} ranges"
    if kind == "series in reverse order":
        return f"{d['n']} values repeated in reverse"
    if kind == "table / local_ratio_run":
        return (
            "A short segment has a fixed ratio. Check whether the columns are derived."
        )
    if kind == "rounded stream lead":
        return "A 32-value shape resembles a generator. Replay needed"
    if kind == "RNG sequence candidate":
        return f"{d['n']} values in {d['blocks']} fitted block(s). Check order and precision"
    if kind == "ordered RNG match":
        return f"{d['n']} ordered values fit a generator, {d['additional_consecutive']} beyond the fit"
    if tier(h) == 3:
        return "Check for a page and its own image, or a small display element"
    return kind.replace("_", " ")


def context_tag(h):
    d = h["details"]
    if h["test"] in (
        "RNG sequence candidate",
        "ordered RNG match",
        "paired series rule",
        "exact multichannel event overlap",
        "shared count profiles",
        "repeated count profiles",
        "within-image registration",
        "image registration",
    ):
        return 0
    if any(
        "::" in str(loc)
        and re.match(
            r"^(statistics?|summary|analysis|anova|descriptives|p[- ]?values?)\b",
            str(loc).rsplit("::", 1)[1],
            re.I,
        )
        for loc in h["locations"][:2]
    ):
        return 4
    if h["test"] == "rounded stream lead":
        return 2
    hints = d.get("nearby_text_unverified", [])
    if len(hints) > 1:
        # Shared words may refer to the same outcome. Compare headings across
        # columns and labels across rows separately before prioritising.
        def adjacent(row):
            start = row["range"].split(":")[0]
            col, num = re.match(r"([A-Z]+)(\d+)", start).groups()
            texts = row["nearby"]
            left = next(
                (
                    v
                    for k, v in texts.items()
                    if re.match("[A-Z]+([0-9]+)", k).group(1) == num
                ),
                None,
            )
            above = tuple(v for k, v in texts.items() if k.rstrip("0123456789") == col)[
                :3
            ]
            return (left, above)

        header = [adjacent(r) for r in hints]
        different = len(set(header)) > 1
        if different and (
            h["test"] == "repeated block in a series" or d.get("occurrences", 0) >= 3
        ):
            return 1
        if different:
            return 2
    return 3


def short_context(h):
    out = []
    for v in h["details"].get("nearby_text_unverified", [])[:2]:
        out.append(
            v["range"]
            + " · "
            + " / ".join(list(dict.fromkeys(v["nearby"].values()))[:3])
        )
    return "   ↔   ".join(out)


def range_pair(h):
    """Only link whole, unambiguous, two-range comparisons. Never infer a sheet by its position."""
    if h["test"] in (
        "ordered series repeated",
        "ordered block repeated",
        "paired series rule",
        "short ordered column match",
        "curve / shared fluctuations",
        "series in reverse order",
    ):
        return tuple(sorted(h["locations"])) if len(h["locations"]) == 2 else None
    details = h["details"]
    if not h["test"].startswith("table /") or len(h["locations"]) != 2:
        return None
    file, sheet = h["locations"]
    if not all(isinstance(x, str) for x in (file, sheet)):
        return None
    if file.lower().endswith((".xlsx", ".xlsm", ".xlsb", ".xls")):
        source = file + "::" + sheet
    elif file.lower().endswith((".csv", ".tsv")):
        source = file
    else:
        return None
    from linkage import coord

    for axis, other in (("col", "rows"), ("row", "cols")):
        indices = [details.get(axis + suffix) for suffix in ("_a_idx", "_b_idx")]
        if not all(type(v) == int and 0 <= v < 1048576 for v in indices):
            continue
        region = details.get("block", {}).get(other, "")
        bounds = re.fullmatch(r"(\d+)-(\d+)", str(region))
        if not bounds:
            continue
        start, last = map(int, bounds.groups())
        n = last - start + 1
        if n != details.get("n") or n < 1:
            continue
        if axis == "col" and max(indices) >= 16384 or axis == "row" and last > 16384:
            continue
        return tuple(
            sorted(
                source
                + "!"
                + coord("column" if axis == "col" else "row", j + 1, start, n)
                for j in indices
            )
        )
    return None


def make_queue(d):
    buckets = defaultdict(list)
    primary = {}
    for h in d["signals"]:
        if not h["test"].startswith("table /"):
            address = range_pair(h)
            if address:
                primary.setdefault(address, h)
    attached = {}
    for h in d["signals"]:
        for r in h["details"].get("repeated_prefix", []):
            attached[(r["first"], r["again"])] = h
    for h in d["signals"]:
        # A repeat never contributes new draws. Keep the individual evidence IDs.
        match = primary.get(range_pair(h), h)
        if h["test"] == "repeated block in a series":
            match = attached.get(tuple(h["locations"]), match)
        loc = match["locations"]
        t = tier(match)
        row = match["details"]
        if "replay_index" in row and row.get("context_range"):
            # Multiple overlapping anchors or transformations for the same
            # labelled group and stream are one lead with all underlying IDs.
            key = (
                t,
                "RNG replay candidate",
                (row["context_range"],),
                row["generator"].replace("R.MersenneTwister.", "R."),
                row["seed"],
            )
        elif match["test"] in (
            "paired series rule",
            "ordered series repeated",
            "ordered block repeated",
            "repeated block in a series",
            "series in reverse order",
            "permuted measurements",
        ):
            # Keep study, worksheet and evidence type. Show all addresses under IDs.
            key = (
                t,
                match["test"],
                tuple(dict.fromkeys(str(v).rsplit("!", 1)[0] for v in loc)),
            )
        elif t == 2:
            key = (t, match["test"], tuple(map(str, loc[:2])))
        else:
            key = (t, match["test"], tuple(map(str, loc)))
        buckets[key].append(h)
    for members in buckets.values():
        members.sort(
            key=lambda v: (
                "replay_index" not in v["details"],
                v["details"].get("grade") != "replay",
                -v["details"].get("n", 0) if "replay_index" in v["details"] else 0,
                v["test"].startswith("table /"),
                context_tag(v),
                -v["details"].get("occurrences", 0),
            )
        )

    def size(h):
        n = h["details"].get("n")
        return n if isinstance(n, (int, float)) else 0

    def relevance(h):
        row = h["details"]
        if "replay_index" in row:
            if row.get("grade") == "context":
                return 6
            if row.get("repeated_prefix") and row["grade"] == "replay":
                return -5
            if row["grade"] == "replay":
                return -4
            return -2
        if h["test"].startswith("agreement /"):
            return -3
        if h["test"] == "RNG interspersed subset":
            return -2
        if h["test"] in (
            "ordered RNG match",
            "RNG sequence candidate",
            "exact multichannel event overlap",
        ):
            return -2
        if (
            h["test"] in ("ordered block repeated", "ordered series repeated")
            and size(h) >= 20
        ):
            return -1
        if h["test"] == "repeated block in a series" and row.get("distinct", 0) >= 5:
            return -1
        return 0

    order = sorted(
        buckets,
        key=lambda k: (
            k[0],
            min(map(relevance, buckets[k])),
            min(map(context_tag, buckets[k])),
            -max(h["details"].get("occurrences", 0) for h in buckets[k]),
            -max(map(size, buckets[k])),
        ),
    )
    return [
        dict(
            queue=ORDER[k[0]],
            test=k[1],
            location=k[2],
            ids=[h["id"] for h in buckets[k]],
            first=label(for_review(d, buckets[k][0])),
            nearby_text_unverified=short_context(buckets[k][0]),
        )
        for k in order
    ]


def route(item):
    q = item["decision"]
    if q["compatibility"] == "compatible" and q["evidence"] != "lead":
        return "Explained"
    if q["evidence"] == "lead" or not q["alternative_checked"]:
        return "Internal follow-up"
    if q["compatibility"] == "uncertain" or q["stake"] == "unknown":
        return "Clarification"
    if q["stake"] == "display":
        return "Correction note"
    return "Main finding"


def decision_summary(total, pending, unlinked):
    from verify import counted

    if not total:
        return "The scan recorded no observations. Check coverage before drawing conclusions."
    if not pending and not unlinked:
        if total == 1:
            return "The only screening observation has a linked decision."
        return f"All {total} screening observations have linked decisions."
    return (
        f"The scan recorded {counted(total, 'screening observation')}. "
        f"{pending} {'needs' if pending == 1 else 'need'} a decision. "
        f"{unlinked} {'has' if unlinked == 1 else 'have'} no linked case."
        + (" These counts can overlap." if pending and unlinked else "")
    )


def write_brief(obj, filename, ledger, demo=False):
    # Internal only. Public drafts use a different, explicit review.
    pending = sum(v["status"].lower().strip() == "unreviewed" for v in ledger)
    seen = {s for i in obj["issues"] for s in i["signals"]}
    sections = defaultdict(list)
    for item in obj["issues"]:
        sections[route(item)].append(item)
    lines = [
        "# Internal review of the evidence",
        "",
        *(
            [
                "**Synthetic demonstration.** All inputs were generated for this exercise.",
                "",
            ]
            if demo
            else []
        ),
        decision_summary(len(ledger), pending, len(ledger) - len(seen)),
        "Review source coverage before interpreting the results.",
        "",
    ]
    for name in [
        "Main finding",
        "Clarification",
        "Correction note",
        "Explained",
        "Internal follow-up",
    ]:
        group = sections[name]
        if not group:
            continue
        lines += ["## " + name, ""]
        for item in group:
            q = item["decision"]
            lines += [
                "### " + q["headline"],
                "",
                item["location"],
                "",
                item["observation"],
                "",
                q["why"],
                "",
                q["countercheck"],
                "",
                item["limits"],
                "",
                item["resolution"],
                "",
                "Source records",
                "",
            ]
            lines += [
                f"- {v['record']} · {v['locator']}" for v in item["sources"].values()
            ]
            lines += [""]
    if not sections.get("Main finding"):
        lines += [
            "No reviewed issue met the main-report criteria. This does not establish data validity."
        ]
    with filename.open("x", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def reader_items(obj, ledger, folder=None):
    byid = {s["id"]: s["status"].strip().lower() for s in ledger}

    def ready(item):
        # "all" of an empty list is True. Require a conscious decision on manual findings.
        if not item["signals"]:
            return item.get("disposition") in (
                "unresolved",
                "verified inconsistency",
                "strong unexplained relationship",
            )
        return all(
            byid[s] not in ("unreviewed", "informational", "explained")
            for s in item["signals"]
        )

    core = [i for i in obj["issues"] if route(i) == "Main finding" and ready(i)]
    clarify = [
        i
        for i in obj["issues"]
        if route(i) == "Clarification"
        and ready(i)
        and i["decision"]["stake"]
        in ("source", "independence", "result", "interpretation")
    ]
    from counterevidence import validate_check
    for item in core+clarify:
        validate_check(item,folder)
    return core, clarify


def reader_report(obj, filename, ledger, gaps, demo=False, folder=None):
    """Short private handout. Always preserve the technical ledger separately."""
    byid = {s["id"]: s["status"].strip().lower() for s in ledger}
    pending = sum(v == "unreviewed" for v in byid.values())
    linked = {s for item in obj["issues"] for s in item["signals"]}

    from counterevidence import summary
    core, clarify = reader_items(obj, ledger, folder)
    manual = sum(
        not i["signals"] and i.get("disposition", "unreviewed") == "unreviewed"
        for i in obj["issues"]
    )
    from verify import counted

    lines = ["# What the evidence shows", ""]
    if demo:
        lines.extend(
            [
                "**Synthetic demonstration.** All inputs were generated for this exercise.",
                "",
            ]
        )
    if not core:
        lines += [
            "No reviewed conflict met the criteria for a main finding. The checks below have limited scope.",
            "",
        ]
    for section, items in [
        ("Findings", core),
        ("Questions that could affect the result", clarify),
    ]:
        if not items:
            continue
        lines += ["## " + section, ""]
        for item in items:
            q = item["decision"]
            lines += [
                "### " + q["headline"],
                "",
                item["location"],
                "",
                item["observation"],
                "",
                q["countercheck"],
                item["limits"],
                "",
                q["why"],
                "",
                "<details><summary>What we checked</summary>",
                "",
                item["claim"],
                "",
                summary(item),
                "",
                "</details>",
                "",
            ]
            lines += [
                f"- {v['record']} · {v['locator']}" for v in item["sources"].values()
            ]
            lines += [""]
    lines += [
        "## Scope",
        "",
        decision_summary(len(ledger), pending, len(ledger) - len(linked)),
        f"The full review records {counted(len(gaps), 'coverage limitation')}. This is a private draft. The evidence alone does not show intent.",
        "",
    ]
    if manual:
        lines += [
            f"The review also has {counted(manual, 'pending manual observation')}.",
            "",
        ]
    if gaps:
        lines += [
            "- "
            + str(g.get("check", "Check"))
            + " · "
            + str(g.get("reason", "See audit record"))
            for g in gaps
        ]
    with filename.open("x", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
