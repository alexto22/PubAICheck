"""Bind short numerical leads to source coordinates and to the review queue."""

from collections import Counter
from pathlib import Path
from linkage import coord
import numpy as np


def check(ok, why):
    if not ok:
        raise ValueError(why)


def table_ref(r):
    return coord(r["axis"], r["line"], r["first"], r["n"])


def marker_key(r):
    g = r["plot"]["group"].split()[-1]
    return (r["source"], int(g))


def numeric_key(source, inputs):
    # Filenames can contain exclamation marks and sheet names may contain punctuation.
    matches = [k for k in inputs if source == k or source.startswith(k + "::")]
    check(len(matches) == 1, "Ambiguous numerical source")
    source_path = matches[0]
    title = source[len(source_path) :].removeprefix("::")
    if title:
        check(
            any(
                s["sheet"] == title and s.get("state") == "visible"
                for s in inputs[source_path].get("sheets", [])
            )
            or Path(source_path).suffix.lower() in (".xls", ".xlsb"),
            "Unbound or hidden sheet",
        )
    return source_path, title


def formula(r, draws, x=None):
    """Replay fixed coefficients in ordinary arithmetic, with no fit or candidate search."""
    n = len(draws)
    base = np.full(n, r["intercept"], float)
    if r["trend"]:
        t = np.arange(n, dtype=float) if x is None else np.asarray(x, float)
        check(t.shape == (n,) and np.ptp(t) > 0, "Trend coordinate missing")
        t = (t - t[0]) / np.ptp(t)
        for k, b in enumerate(r["trend"], 1):
            base += b * t**k
    v = base + r["scale"] * draws
    if r.get("transformation") == "lognormal":
        v = np.exp(v)
    if r.get("transformation") == "logit":
        v = 1.0 / (1.0 + np.exp(-v))
    if r.get("clipping"):
        v = np.clip(v, *r["clipping"])
    if r.get("scientific_below"):
        return np.array(
            [
                float(format(a, f".{r['significant']}g"))
                if abs(a) < 0.001
                else float(np.round(a, r["decimals"]))
                for a in v
            ]
        )
    return np.round(v, r["decimals"]) if r["decimals"] is not None else v


def validate(data, screen, signals):
    for category, test in [
        ("replays", "generator discovery"),
        ("markers", "marker geometry"),
        ("agreement", "agreement screening"),
        ("short_prefixes", "shape discovery"),
    ]:
        check(
            category in screen
            and (
                screen[category] is not None
                or any(g["check"] == test for g in data["gaps"])
            ),
            "Missing " + category,
        )
    found = Counter()
    files = data["inputs"]
    markers = {}
    for row in screen["markers"]:
        key = row["source"], row["group"]
        check(key not in markers, "Repeated marker family")
        check(
            any(key[0] == k or key[0].startswith(k + " page ") for k in files),
            "Missing marker source",
        )
        ids = row["indices"]
        check(
            len(ids) == len(row["coordinates"])
            and len(set(ids)) == len(ids)
            and ids == sorted(ids),
            "Incorrect marker IDs",
        )
        check(
            np.asarray(row["coordinates"], float).shape == (len(ids), 2)
            and np.isfinite(row["coordinates"]).all(),
            "Invalid geometry",
        )
        markers[key] = row
    from types import SimpleNamespace
    from seed_index import grid, label

    args = SimpleNamespace(**data["args"])
    discovery = data["coverage"].get("generator discovery", {})
    grid_data = discovery.get("seed anchors", {})
    if grid_data:
        _, keys, _ = grid(args)
        check(
            label(keys) == grid_data["seeds_sha256"]
            and len(keys) == grid_data["seed_count"]
            and grid_data["pairs"]
            == len(keys) * len(grid_data["engines"]) * grid_data["positions"],
            "Unexpected seed grid",
        )
        check(
            all(
                k["seed"] in keys and k["generator"] in grid_data["engines"]
                for k in grid_data["streams"]
            ),
            "Seed outside anchor search",
        )
    ctr = discovery.get("decoys", {})
    controls = screen.get("decoys", [])
    check(len(controls) == ctr.get("completed", 0), "Control grid count changed")
    if ctr:
        check(
            ctr["requested"] == args.decoys
            and (
                len(controls) == args.decoys
                or any(g["source"] == "decoys" for g in data["gaps"])
            ),
            "Missing control grid",
        )
        check(
            sum(len(k["matches"]) for k in controls) == ctr["replay_count"]
            and sum(len(k["subsets"]) for k in controls) == ctr["subset_count"],
            "Control hit count changed",
        )
        for i, k in enumerate(controls):
            seeds, anchor, default = grid(args, i)
            check(
                k["index"] == i
                and k["seeds"] == seeds
                and k["default_seed"] == default
                and k["additional_sha256"] == label(anchor)
                and k["positions"]
                == sum(v["sampled"] for v in discovery["sources"].values()),
                "Control grid changed",
            )
    replays = screen["replays"] or []
    check(
        len(replays)
        == data["coverage"].get("generator discovery", {}).get("replays", 0),
        "Replay count changed",
    )
    for i, r in enumerate(replays):
        id_ = r["signal"]
        h = signals[id_]
        d = h["details"]
        n = r["n"]
        check(
            h["locations"] == [r["location"]]
            and 6 <= n <= 4096
            and d["replay_index"] == i,
            "Replay linkage changed",
        )
        check(
            d.get("review_only") and r["discovery_only"], "Missing review-only status"
        )
        check(
            h["test"]
            in (
                "RNG replay candidate",
                "ordered RNG match",
                "RNG sequence candidate",
                "rounded stream lead",
            ),
            "Unexpected replay signal",
        )
        check(
            d["generator"].replace("R.MersenneTwister.", "R.") == r["generator"]
            and d["context_range"] == r["context"]
            and all(
                d[k] == r[k]
                for k in (
                    "n",
                    "seed",
                    "grade",
                    "role",
                    "shifted_matches",
                    "repeated_prefix",
                    "draw_offset",
                )
            ),
            "Replay fields disagree",
        )
        check(
            r["mode"]
            in {
                "ordered",
                "unordered",
                "trend",
                "covariate",
                "interleaved",
                "lognormal",
                "logit",
                "clipped",
                "logcovariate",
            }
            and r["grade"] in {"replay", "provisional", "context"},
            "Unexpected replay mode",
        )
        cov = data["coverage"]["generator discovery"]
        late = cov.get("supplemental", {})
        extra = any(
            t["generator"] == r["generator"] and t["seed"] == r["seed"]
            for t in late.get("streams", [])
        )
        check(
            (
                r["seed"] in data["args"]["seeds"]
                or (
                    data["args"].get("standard_grid")
                    and (extra or r["draw_offset"] == 0)
                    and {"generator": r["generator"], "seed": r["seed"]}
                    in cov.get("seed anchors", {}).get("streams", [])
                )
                or (extra and r["seed"] == 5489 and data["args"].get("standard_grid"))
            )
            and 0
            <= r["draw_offset"]
            <= max(cov["max_offset"], late.get("max_offset", 0) if extra else 0),
            "Replay beyond recorded search",
        )
        check(
            r["matched"] == n and 0 <= r["shifted_matches"] <= n,
            "Inconsistent replay counts",
        )
        if "scientific_below" in r:
            check(
                r["scientific_below"] == 0.001
                and 4 <= r["significant"] <= 9
                and 3 <= r["decimals"] <= 8
                and n >= 12
                and r["mode"] == "ordered"
                and not r["plot"]
                and r["grade"] != "replay"
                and 1 <= r["format_recipes"] <= 54,
                "Invalid mixed-precision recipe",
            )
        if r["mode"] == "clipped":
            from replay_fit import bounds_for

            bounds, keep = bounds_for(np.asarray(r["observed"]))
            check(
                bounds is not None
                and bounds == r["clipping"]
                and np.flatnonzero(keep).tolist() == r["unclipped"]
                and len(r["unclipped"]) == r["fit_n"],
                "Invalid clipping or interior counts",
            )
        else:
            check(r["fit_n"] == n and not r.get("clipping"), "Unexpected clipping")
        check(
            r.get("transformation")
            == (
                "lognormal"
                if r["mode"] == "logcovariate"
                else r["mode"]
                if r["mode"] in ("lognormal", "logit")
                else None
            ),
            "Invalid forward transformation",
        )
        check(
            r["coefficients"] == [r["intercept"], *r["trend"], r["scale"]]
            and r["scale"] != 0
            and len(r["trend"]) <= 3
            and np.isfinite(r["coefficients"]).all(),
            "Malformed coefficients",
        )
        check(
            bool(r["trend"]) == (r["mode"] in ("trend", "covariate", "logcovariate")),
            "Mislabelled trend",
        )
        check(
            (r["covariate"] is not None)
            == (r["mode"] in ("covariate", "logcovariate")),
            "Unexpected covariate",
        )
        if r["covariate"] is not None:
            check(
                len(r["covariate"]) == n and np.isfinite(r["covariate"]).all(),
                "Invalid covariate",
            )
        start = r["draw_offset"]
        stride = 2 if r["mode"] == "interleaved" else 1
        check(r.get("stride", 1) == stride, "Interleave mismatch")
        order = list(range(start, start + n * stride, stride))
        check(
            (sorted(r["draws"]) if r["mode"] == "unordered" else r["draws"]) == order,
            "Draw order changed",
        )
        v, y = (np.asarray(r[k], float) for k in ("observed", "predicted"))
        check(
            v.shape == y.shape == (n,)
            and np.isfinite(v).all()
            and np.isfinite(y).all(),
            "Incomplete replay arrays",
        )
        check(
            r["tolerance"] > 0
            and float(np.max(abs(v - y))) == r["max_error"] <= r["tolerance"],
            "Replay discrepancy changed",
        )
        if r["plot"]:
            row = markers[marker_key(r)]
            j = r["first"] - 1
            check(
                r["plot"]["indices"] == row["indices"][j : j + n]
                and r["grade"] != "replay",
                "Unverified graphic link",
            )
            check(
                r["tolerance"] == row["geometry_tolerance"]
                and np.array_equal(
                    v,
                    np.asarray(row["coordinates"])[
                        j : j + n, {"x": 0, "y": 1}[r["axis"]]
                    ],
                ),
                "Marker coordinates changed",
            )
        else:
            path, sheet = numeric_key(r["source"], files)
            check(
                r["axis"] in ("row", "column")
                and r["location"] == r["source"] + "!" + table_ref(r),
                "Bad source coordinate",
            )
            from replay_fit import error_limit

            check(
                r["tolerance"] == error_limit(v) and r["plot_tolerance"] is None,
                "Table precision changed",
            )
            for rep in r["repeated_prefix"]:
                extent = rep["n"]
                check(
                    4 <= extent <= n and extent <= r["remaining"],
                    "Repeat exceeds available observations",
                )
                for k, pos in [("first", r["first"]), ("again", r["first"] + n)]:
                    check(
                        rep[k]
                        == r["source"] + "!" + coord(r["axis"], r["line"], pos, extent),
                        "Bad repeat range",
                    )
            if r.get("extension"):
                ext = r["extension"]
                check(
                    ext["location"] == r["context"]
                    and ext["draw_offset"] >= 0
                    and ext["draw_offset"] + r["preceding"] == r["draw_offset"]
                    and ext["first"] + r["preceding"] == r["first"],
                    "Broken full-range check",
                )
                check(
                    ext["n"]
                    == n + r["preceding"] + r["remaining"]
                    == len(ext["observed"])
                    == len(ext["predicted"]),
                    "Invalid full-range count",
                )
                check(
                    np.array_equal(
                        ext["observed"][r["preceding"] : r["preceding"] + n], v
                    ),
                    "Altered source inside extended range",
                )
                bad = np.flatnonzero(
                    np.abs(np.subtract(ext["observed"], ext["predicted"]))
                    > r["tolerance"]
                ).tolist()
                check(
                    bad == ext["exception_indices"]
                    and ext["n"] - len(bad) == ext["matched"],
                    "Incorrect exceptions",
                )
        found[id_] += 1
    subsets = screen.get("interspersed", [])
    check(
        len(subsets)
        == data["coverage"].get("generator discovery", {}).get("subsets", 0),
        "Incorrect subset count",
    )
    for j, r in enumerate(subsets):
        h = signals[r["signal"]]
        d = h["details"]
        numeric_key(r["source"], files)
        check(
            h["test"] == "RNG interspersed subset"
            and d.get("review_only")
            and d["subset_index"] == j
            and [r["location"]] == h["locations"],
            "Incorrect subset link",
        )
        check(
            r["location"]
            == r["source"]
            + "!"
            + coord(r["axis"], r["line"], r["first"], r["source_n"]),
            "Invalid subset address",
        )
        check(
            r["seed"] == 5489
            and r["generator"] == "numpy.RandomState.uniform"
            and data["args"].get("standard_grid")
            and r["discovery_only"],
            "Invalid reference default",
        )
        check(
            r["n"] == d["n"] >= 6
            and r["source_n"] == d["source_n"]
            and all(
                len(r[k]) == r["n"]
                for k in ("observed", "predicted", "positions", "draws", "offsets")
            ),
            "Incomplete subset",
        )
        check(
            len(set(r["draws"])) == len(set(r["positions"])) == r["n"]
            and min(r["positions"]) >= 0
            and max(r["positions"]) < r["source_n"],
            "Repeated or invalid subset positions",
        )
        check(
            0 <= min(r["draws"]) <= max(r["draws"]) <= r["max_draw"] <= 65536
            and r["tolerance"] == 1.0e-12,
            "Invalid subset search",
        )
        check(
            max(np.abs(np.subtract(r["predicted"], r["observed"]))) <= 1.0e-12,
            "Invalid subset replay",
        )
        check(
            r["common_offset_matches"] == max(Counter(r["offsets"]).values()) >= 6,
            "No common offset",
        )
        check(
            r["n"] == len(set(r["positions"]))
            and r["positions"] == sorted(r["positions"])
            and all(type(x) is int for x in r["positions"] + r["draws"]),
            "Invalid subset indices",
        )
        check(
            r["max_draw"]
            == data["coverage"]["generator discovery"]["fixed uniform subsets"]["draws"]
            - 1
            and d["common_offset_matches"] == r["common_offset_matches"]
            and d["seed"] == r["seed"]
            and d["generator"] == r["generator"],
            "Changed subset reference",
        )
        b = np.asarray(r["offsets"], float)
        if r["mechanism"] == "fixed":
            check(
                (b[0], r["scale"])
                in [(i / 10, (j - i) / 10) for i in range(10) for j in range(i + 1, 11)]
                and np.ptp(b) == 0,
                "Invalid fixed grid",
            )
        else:
            check(
                r["mechanism"] == "hundredths"
                and r["scale"] == 1
                and np.array_equal(b, b.round(2)),
                "Variable offsets outside grid",
            )
        z = np.random.RandomState(r["seed"]).random_sample(r["max_draw"] + 1)
        take = np.asarray(r["draws"], int)
        check(
            np.array_equal(b + r["scale"] * z[take], r["predicted"]),
            "Subset stream or prediction changed",
        )
        shifted = b + r["scale"] * z[(take + 1) % len(z)]
        check(
            int(np.sum(abs(shifted - r["observed"]) <= r["tolerance"]))
            == r["shifted_matches"],
            "Subset shift mismatch",
        )
        found[r["signal"]] += 1
    for i, row in enumerate((screen["agreement"] or {}).get("checks", [])):
        if "signal" in row:
            h = signals[row["signal"]]
            check(
                h["test"] == "agreement / " + row["method"]
                and h["locations"] == row["locations"]
                and h["details"]["agreement_index"] == i,
                "Broken summary comparison",
            )
            if row["method"] == "count and repeated tail":
                check(
                    row["entries"] == row["expected_if_linked"] + row["shared_tail"]
                    and row["count"]["total"] == row["expected_if_linked"],
                    "Incorrect count and tail",
                )
            if row["method"] == "named group summaries":
                from agreement import relation

                check(
                    all(
                        row[k] == v
                        for k, v in relation(row["reported"], row["observed"]).items()
                    ),
                    "Incorrect group mapping",
                )
            found[row["signal"]] += 1
    for id_, h in signals.items():
        if (
            h["test"].startswith("agreement /")
            or h["test"] in ("RNG replay candidate", "RNG interspersed subset")
            or "replay_index" in h["details"]
            or "agreement_index" in h["details"]
        ):
            check(found[id_] == 1, "Orphan numerical evidence " + id_)
