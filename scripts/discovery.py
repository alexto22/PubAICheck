"""Screen visible series and labelled subgroups. Candidate search never establishes data provenance."""

from collections import defaultdict, Counter
from dataclasses import dataclass
from itertools import islice
import re

import numpy as np
from scipy.spatial import cKDTree
from openpyxl.utils import get_column_letter

from linkage import coord, spans
from replay_fit import (
    extend,
    exported_prefix,
    solve,
    predict,
    nonlinear,
    transform,
    bounds_for,
    censored,
)
from scout import banks


@dataclass(eq=False)
class Series:
    source: str
    axis: str
    line: int
    start: int
    values: np.ndarray
    scope: str = "run"
    heading: str = ""
    header: str = ""
    plot: dict | None = None
    other: np.ndarray | None = None
    other_line: int | None = None

    def location(self, offset=0, n=None):
        n = len(self.values) - offset if n is None else n
        if self.plot:
            return f"{self.source} · {self.plot['group']} · {self.axis} markers {offset + 1}–{offset + n}"
        return self.source + "!" + coord(self.axis, self.line, self.start + offset, n)

    def markers(self, i, n):
        if not self.plot:
            return None
        return {
            **{k: v for k, v in self.plot.items() if k != "indices"},
            "indices": self.plot["indices"][i : i + n],
        }


def round_robin(groups):
    active = [iter(group) for group in groups]
    while active:
        pending = []
        for it in active:
            x = next(it, None)
            if x is not None:
                yield x
                pending.append(it)
        active = pending


def heads(axis, line, first, n, words):
    # Never infer a boundary from changes in the numbers themselves.
    for dist in range(1, min(line, 4)):
        tags = []
        for j in range(first, first + n):
            r, c = (line - dist, j) if axis == "row" else (j, line - dist)
            t = words.get((r, c))
            if t:
                tags.append((j, t, f"{get_column_letter(c)}{r}"))
        if tags:
            if len(tags) > 1 and len(tags) <= max(2, n // 3):
                yield tags
            elif len(tags) == 1 and tags[0][0] == first:
                yield tags
            if tags[0][0] == first and len(tags) <= max(2, n // 3):
                return


def project(x, degree=0, t=None):
    """Unit vectors orthogonal to the specified polynomial, including the intercept."""
    if not degree:
        m = x - x.mean(-1, keepdims=True)
    else:
        if t is None:
            t = np.arange(x.shape[-1])
        t = np.asarray(t, dtype=float)
        if np.ptp(t) == 0:
            return np.zeros_like(x)
        q, _ = np.linalg.qr(
            np.vander((t - t[0]) / np.ptp(t), degree + 1, increasing=True)
        )
        m = x - (x @ q) @ q.T
    return m / np.maximum(1.0e-120, np.linalg.norm(m, axis=-1, keepdims=True))


def proposals(observations, templates, radius):
    """Symmetric search. Query the smaller side when affordable. Return a bounded set of nominations."""
    if not len(observations) or not len(templates):
        return
    # Each observation keeps the closest template of either sign. This is a shortlist.
    if len(observations) * len(templates) <= 3200000:
        M = observations @ templates.T
        candidates = np.argmax(abs(M), axis=1)
        for i in np.flatnonzero(
            abs(M[np.arange(len(M)), candidates]) >= 1 - radius**2 / 2
        ):
            yield int(i), int(candidates[i])
        return
    tree = cKDTree(templates, compact_nodes=True)
    for j in range(0, len(observations), 8192):
        batch = observations[j : j + 8192]
        dist, idx = tree.query(batch, distance_upper_bound=radius)
        nd, ni = tree.query(-batch, distance_upper_bound=radius)
        for i in np.flatnonzero(np.isfinite(dist) | np.isfinite(nd)):
            yield j + int(i), int(idx[i] if dist[i] <= nd[i] else ni[i])


def region(sheet):
    return {
        k: 0
        for k in (
            "runs",
            "groups",
            "plot_axes",
            "positions",
            "sampled",
            "prefixes",
            "sampled_prefixes",
            "omitted",
        )
    }


class Discovery:
    def __init__(self, a):
        self.a = a
        self.sheets = defaultdict(list)
        self.cover = a.cover["generator discovery"] = dict(
            sources={},
            method="Visible contiguous spans in both orientations, original and header groups. Approximate search followed by replay.",
            short_min=6,
            modes={},
            seed_grid=a.args.seeds,
        )
        self.allowed = a.args.mode != "quick" and a.args.explore_offset >= 0
        self.counts = Counter()
        self.results = []
        self.skips = set()
        self.plot_sources = []
        self.points = 0
        self.nseries = 0
        self.rejected = []
        self.suppressed = Counter()
        self.fingerprints = {}
        self.proposals = Counter()
        self.subsets = []
        self.extra_streams = {}
        from seed_index import grid

        _, self.anchor_keys, self.reference_seed = grid(a.args)
        self.controls = []
        self.touched = set()

    def gap(self, what, why):
        if (what, why) not in self.skips:
            self.a.skip("generator discovery", what, why)
            self.skips.add((what, why))

    def store(self, s):
        c = self.cover["sources"].setdefault(s.source, region(s.source))
        n = len(s.values)
        if n < 6:
            return
        if (
            not np.isfinite(s.values).all()
            or max(abs(s.values.min()), abs(s.values.max())) > 1e100
        ):
            self.gap(s.source, "Nonfinite or out-of-scale sequence.")
            return
        if (self.points + n > 2400000 or self.nseries >= 32000) and self.sheets[
            s.source
        ]:
            c["omitted"] += 1
            self.gap(
                s.source,
                "Series memory limit. Later sheets retain a separate first series.",
            )
            return
        if self.points + n > 3600000 or self.nseries >= 48000:
            c["omitted"] += 1
            self.gap(s.source, "Hard memory limit. Split the input.")
            return
        # Exclude constant spans, but keep regular prefixes of otherwise variable series.
        if np.ptp(s.values) == 0:
            return
        self.points += n
        self.nseries += 1
        c[{"run": "runs", "label": "groups", "plot": "plot_axes"}[s.scope]] += 1
        c["positions"] += max(1, n - 7)
        self.sheets[s.source].append(s)

    def table(self, name, clean, words):
        if not self.allowed:
            return
        self.cover["sources"].setdefault(name, region(name))
        for axis, line, first, x in spans(clean):
            n = len(x)
            if n < 6:
                continue
            groups = list(heads(axis, line, first, n, words))
            label = address = ""
            if groups and groups[0][0][0] == first:
                _, label, address = groups[0][0]
            contextual = words.get(
                (line, first - 1) if axis == "row" else (first - 1, line), ""
            )
            if not label and contextual:
                label = contextual
            elif contextual and contextual != label:
                label = (label + " · " + contextual)[:150]
            other = None
            other_line = None
            if (
                axis == "column"
                and line > 1
                and words.get((first - 1, 1), "").strip().lower()
                in {"x", "time", "dose", "day", "concentration", "distance", "age"}
            ):
                t = np.array(
                    [r[0] if r else None for r in clean[first - 1 : first - 1 + n]],
                    float,
                )
                if np.isfinite(t).all() and len(set(t)) >= 6 and np.ptp(t) > 0:
                    other = t
                    other_line = 1
            elif (
                axis == "column"
                and line > 1
                and n >= 12
                and words.get((first - 1, line))
                and words.get((first - 1, line - 1))
            ):
                # A named, adjacent field is a candidate covariate, never an assumed sample match.
                t = np.array(
                    [
                        r[line - 2] if len(r) >= line - 1 else None
                        for r in clean[first - 1 : first - 1 + n]
                    ],
                    float,
                )
                if np.isfinite(t).all() and len(set(t)) >= 6 and np.ptp(t) > 0:
                    other = t
                    other_line = line - 1
            self.store(
                Series(
                    name,
                    axis,
                    line,
                    first,
                    x,
                    "run",
                    label,
                    address,
                    other=other,
                    other_line=other_line,
                )
            )
            seen = set()
            for tags in groups:
                if len(tags) < 2:
                    continue
                boundaries = [(first, "", "")] if tags[0][0] > first else []
                boundaries.extend(tags)
                for (j, t, cell), (k, *_) in zip(
                    boundaries, boundaries[1:] + [(first + n, "", "")]
                ):
                    if k - j < 6 or (j, k) in seen:
                        continue
                    seen.add((j, k))
                    self.store(
                        Series(
                            name,
                            axis,
                            line,
                            j,
                            x[j - first : k - first],
                            "label",
                            t,
                            cell,
                            other=other[j - first : k - first]
                            if other is not None
                            else None,
                            other_line=other_line,
                        )
                    )

    def markers(self, source, group, xy, indices, precision, role):
        if not self.allowed:
            return
        for k, axis in enumerate(("x", "y")):
            if np.ptp(xy[:, k]) <= precision:
                continue
            self.store(
                Series(
                    source,
                    axis,
                    group,
                    1,
                    xy[:, k],
                    "plot",
                    plot=dict(
                        group="marker family " + str(group),
                        indices=indices,
                        precision=precision,
                        role=role[k],
                    ),
                    other=xy[:, 1 - k],
                )
            )

    def windows(self, s):
        if len(s.values) < 8:
            yield (s, 0)
            return
        for i in range(len(s.values) - 7):
            yield (s, i)

    def select(self):
        def positions(series):
            return round_robin(self.windows(s) for s in series)

        limit = 220000 if self.a.args.mode == "deep" else 120000
        chosen = list(
            islice(round_robin(positions(g) for g in self.sheets.values()), limit)
        )
        self.all_series = [s for s, i in chosen if not i]
        for s, i in chosen:
            c = self.cover["sources"][s.source]
            c["sampled"] += 1
            if not i:
                c["sampled_prefixes"] += 1
        for k, c in self.cover["sources"].items():
            c["prefixes"] = c["runs"] + c["groups"] + c["plot_axes"]
            if c["positions"] > c["sampled"]:
                self.gap(
                    k, "Position limit. See per-source eligible and sampled counts."
                )
        return chosen

    def search(self, chosen):
        if not chosen:
            return
        # Preselect on shape, verify in the published units. Never infer a probability.
        # Keep the complete deep prefix pass in scout.py. Bound the additional all-position pass.
        nstreams = 14 * len(self.a.args.seeds)
        # The prefix, all-window and supplemental passes have separate declared
        # budgets. An explicit request beyond a cap must remain visible as a gap.
        requested = self.a.args.explore_offset
        cap = min(2048, max(0, 650000 // nstreams - 1))
        self.offset = offset = min(cap, requested)
        self.cover["limits"] = dict(
            prefix=requested,
            all_windows=offset,
            all_windows_cap=cap,
            all_windows_stream_offset_budget=650000,
            supplemental_streams=32,
            supplemental_offset=min(
                65536, getattr(self.a.args, "long_offsets", offset)
            ),
            note="All-window offsets are bounded separately. The prefix pass covers higher offsets only for qualifying prefixes.",
        )
        if requested > cap and (
            getattr(self.a.args, "explicit_offset", False) or nstreams > 378
        ):
            self.gap(
                "all series",
                f"Requested {requested} offsets. Flexible search stops at {cap}. See separate prefix pass.",
            )
        self.cover["max_offset"] = offset
        max_len = min(4096, max(len(s.values) for s in self.all_series))
        max_len = min(max_len, max(32, 2500000 // nstreams))
        self.keys = []
        streams = []
        for eng, seed, z in banks(self.a.args.seeds, offset + max_len + 1, self.cover):
            streams.append(z)
            self.keys.append((eng, seed))
        self.standard_count = len(streams)
        # MT19937 consumes 32-bit words. Test the three other word alignments
        # of a normal block and the odd alignment of a uniform block.
        for seed in self.a.args.seeds:
            for kind, words in [
                ("normal", 1),
                ("normal", 2),
                ("normal", 3),
                ("uniform", 1),
            ]:
                rng = np.random.RandomState(seed)
                rng.randint(0, 2**32, size=words, dtype=np.uint32)
                streams.append(getattr(rng, kind)(size=offset + max_len + 1))
                self.keys.append(
                    ("numpy.RandomState." + kind + "@word" + str(words), seed)
                )
        self.bank = np.stack(streams)
        del streams
        self.cover.update(
            streams=len(self.keys),
            standard_streams=self.standard_count,
            max_replay_length=max_len,
        )
        for width in (8, 6):
            pairs = [(s, i) for s, i in chosen if (len(s.values) >= 8) == (width == 8)]
            if not pairs:
                continue
            y = np.stack([s.values[i : i + width] for s, i in pairs])
            self.batch(
                pairs, y, width, offset, "ordered", 0.015 if width == 8 else 0.0001
            )
        # Coarser quantization benefits from a longer anchor with fallback fit.
        coarse = [
            (s, 0)
            for s in self.all_series
            if len(s.values) >= 12
            and (s.plot or np.max(abs(s.values[:12] - s.values[:12].round(4))) < 1e-12)
        ]
        # Preserve the original series. A sustained change in stored precision
        # can indicate a pasted or separately exported block, not its provenance.
        changes = []
        for s in self.all_series:
            if s.plot or len(s.values) < 13:
                continue
            cuts = set()
            for digits in range(5):
                flag = (
                    np.abs(s.values - s.values.round(digits))
                    <= np.abs(np.spacing(s.values)) * 8
                )
                if np.all(flag):
                    break
                starts = np.flatnonzero(flag & ~np.r_[False, flag[:-1]])
                stops = np.flatnonzero(flag & ~np.r_[flag[1:], False]) + 1
                for i, j in zip(starts, stops):
                    if not i or j - i < 12 or int(i) in cuts:
                        continue
                    cuts.add(int(i))
                    if len(changes) < 6000:
                        changes.append((s, int(i)))
                    else:
                        self.suppressed["precision_boundaries"] += 1
        if self.suppressed.get("precision_boundaries"):
            self.gap("precision changes", "6000 anchors reached.")
        self.cover["precision_boundaries"] = len(changes)
        coarse.extend(changes)
        if coarse:
            self.batch(
                coarse,
                np.stack([s.values[k : k + 12] for s, k in coarse]),
                12,
                min(64, offset),
                "ordered",
                0.11,
            )
        self.shape_models(max_len)
        self.extended_models(max_len)
        self.first_draws(chosen, max_len)
        self.late(chosen, max_len)
        self.cover["nominated"] = dict(self.proposals)
        self.cover["anchors_already_verified"] = self.counts["covered_anchors"]
        self.cover["omissions"] = dict(self.suppressed)

    def batch(self, pairs, y, width, offset, model, radius, degree=0):
        if not pairs:
            return
        label = model + (" degree " + str(degree) if degree else "")
        c = self.cover["modes"].setdefault(
            label, dict(anchors=0, window_stream_pairs=0, fits=0, max_offset=offset)
        )
        c["anchors"] += len(y)
        c["window_stream_pairs"] += len(y) * len(self.keys) * (offset + 1)
        obs = project(y, degree)
        rows = max(1, 2000000 // (width * (offset + 1)))
        # Keep conventional streams first when a shifted program can produce
        # identical values. Retain alternative alignments as one observation.
        batches = [
            (r, min(r + rows, end))
            for begin, end in (
                (0, self.standard_count),
                (self.standard_count, len(self.bank)),
            )
            for r in range(begin, end, rows)
        ]
        for r, end in batches:
            data = self.bank[r:end, : width + offset]
            windows = np.lib.stride_tricks.sliding_window_view(
                data, width, axis=1
            ).reshape(-1, width)
            if model == "unordered":
                windows = np.sort(windows, axis=1)
            for i, j in proposals(obs, project(windows, degree), radius):
                idx, off = divmod(j, offset + 1)
                series, start = pairs[i]
                lo, hi = self.fingerprints.get(
                    (id(series), r + idx, off - start, model, degree), (0, 0)
                )
                if model == "ordered" and lo <= start and hi >= start + width:
                    self.counts["covered_anchors"] += 1
                    continue
                if self.proposals[label] >= 2200:
                    self.gap(label, "Fit limit reached. Split sources.")
                    return
                self.proposals[label] += 1
                c["fits"] += 1
                self.inspect(series, start, width, r + idx, off, model, degree)

    def shape_models(self, max_len):
        # Work on intact groups. Bound the cost for many distinct lengths and covariates.
        sizes = defaultdict(list)
        trends = defaultdict(list)
        for s in self.all_series:
            n = len(s.values)
            if 8 <= n <= min(128, max_len):
                sizes[n].append(s)
            if 12 <= n <= max_len:
                trends[min(n, 16)].append(s)
        budget = 5000000
        sorted_offset = min(self.offset, 32)
        for n, series in sorted(sizes.items(), key=lambda g: -len(g[1])):
            cost = len(self.keys) * n * (sorted_offset + 1)
            if cost > budget:
                self.suppressed["unsearched_sort_lengths"] += len(series)
                continue
            budget -= cost
            y = np.sort(np.stack([s.values for s in series]), axis=1)
            self.batch(
                [(s, 0) for s in series], y, n, sorted_offset, "unordered", 0.002
            )
            self.batch(
                [(s, 0) for s in series],
                -y[:, ::-1],
                n,
                sorted_offset,
                "unordered",
                0.002,
            )
        if self.suppressed.get("unsearched_sort_lengths"):
            self.gap("unordered", "Length budget reached.")
        off = min(self.offset, 32)
        for n, pool in trends.items():
            y = np.stack([s.values[:n] for s in pool])
            for degree in (1, 2, 3):
                self.batch([(s, 0) for s in pool], y, n, off, "trend", 0.006, degree)
        # Explicit non-uniform x values: remove the same fitted trend on both sides.
        n_tried = 0
        for s in self.all_series:
            if s.other is None or not 12 <= len(s.values) <= max_len:
                continue
            if n_tried >= 80:
                self.gap("covariate", "Covariate limit reached.")
                break
            n = min(len(s.values), 24)
            t = s.other[:n]
            if (
                len(np.unique(t)) < 6
                or not np.isfinite(t).all()
                or np.max(abs(t)) > 1.0e100
            ):
                continue
            if np.allclose(np.diff(t), t[1] - t[0]):
                continue
            n_tried += 1
            width = min(off, 8) + 1
            z = np.lib.stride_tricks.sliding_window_view(
                self.bank[:, : n + width - 1], n, axis=1
            ).reshape(-1, n)
            for degree in (1, 2, 3):
                coef = project(z, degree, t) @ project(s.values[:n], degree, t)
                self.counts["covariate_pairs"] += len(coef)
                k = int(np.argmax(abs(coef)))
                if abs(coef[k]) > 0.99998:
                    idx, pos = divmod(k, width)
                    self.inspect(s, 0, n, idx, pos, "covariate", degree)
            if not s.plot and min(s.values) > 0 and len(s.values) >= 16:
                # Exponential response with a named covariate and normal residuals.
                coef = project(z, 1, t) @ project(np.log(s.values[:n]), 1, t)
                self.counts["covariate_pairs"] += len(coef)
                k = int(np.argmax(abs(coef)))
                if abs(coef[k]) > 0.99998:
                    idx, pos = divmod(k, width)
                    self.inspect(s, 0, n, idx, pos, "logcovariate", 1)
        self.cover["covariate_groups"] = n_tried
        self.cover["covariate_pairs"] = self.counts["covariate_pairs"]

    def stream(self, idx):
        if idx >= len(self.bank):
            return self.extra_streams[idx]
        return self.extra_streams[idx] if idx in self.extra_streams else self.bank[idx]

    def first_draws(self, chosen, max_len):
        """Expand only the first 12 reference draws. Full matches nominate later offsets."""
        from seed_index import templates, label
        from trace import references

        keys = self.anchor_keys
        if not keys:
            return
        pairs = [(s, i) for s, i in chosen if not s.plot and len(s.values) - i >= 12]
        if not pairs:
            return
        y = project(np.stack([s.values[i : i + 12] for s, i in pairs]))
        c = self.cover["seed anchors"] = dict(
            positions=len(pairs),
            width=12,
            max_offset=0,
            seed_count=len(keys),
            seeds_sha256=label(keys),
            engines=[],
            pairs=0,
            nominations=0,
            streams=[],
            omitted=0,
            scope="Initial 12 outputs only. Integer, year, repeated or sequential digits and calendar grid. Seed digits cannot date a file.",
        )
        for eng, v in templates(keys, 12, c):
            c["engines"].append(eng)
            c["pairs"] += len(keys) * len(y)
            for i, j in proposals(y, project(v), 0.012):
                s, k = pairs[i]
                c["nominations"] += 1
                seed = keys[j]
                if (eng, seed) not in self.keys:
                    if len(c["streams"]) >= 64:
                        c["omitted"] += 1
                        self.gap("seed anchors", "Reference stream cap. Split files.")
                        continue
                    _, z, _ = next(references(eng, [seed], max_len + 1))
                    if not np.allclose(v[j], z[:12], atol=2e-15, rtol=2e-15):
                        self.gap(
                            "seed anchors",
                            "Reference construction disagrees. Excluded " + eng,
                        )
                        continue
                    self.extra_streams[len(self.keys)] = z
                    self.keys.append((eng, seed))
                    c["streams"].append(dict(generator=eng, seed=seed))
                self.inspect(s, k, 12, self.keys.index((eng, seed)), 0, "ordered", 0)
        if c["r_status"].startswith("Incomplete"):
            self.gap("seed anchors", c["r_status"])

    def negative_controls(self, chosen, replicates):
        """Apply equal-size unrelated seed grids to exactly the same candidate positions."""
        from types import SimpleNamespace
        from seed_index import grid, label

        if not replicates:
            return
        self.cover["decoys"] = dict(
            requested=replicates,
            completed=0,
            replay_count=0,
            subset_count=0,
            method="Numerical discovery only. Equal first-pass anchor exposure. Adaptive follow-up may differ. Not a false-positive probability.",
        )
        report = self.cover["decoys"]
        for rep in range(replicates):
            try:
                seeds, anchor, default = grid(self.a.args, rep)
                args = SimpleNamespace(**vars(self.a.args))
                args.seeds = seeds
                gaps = []
                ctx = SimpleNamespace(
                    args=args,
                    hits=[],
                    cover={},
                    skip=lambda check, source, reason: gaps.append(
                        [check, source, reason]
                    ),
                )
                ctx.hit = lambda test, loc, d: ctx.hits.append(
                    dict(
                        test=test,
                        locations=loc,
                        details=d,
                        id="control-" + str(len(ctx.hits) + 1),
                    )
                )
                shadow = Discovery(ctx)
                shadow.anchor_keys = anchor
                shadow.reference_seed = default
                shadow.all_series = self.all_series
                shadow.search(chosen)
                matches = shadow.emit()
                item = dict(
                    index=rep,
                    seeds=seeds,
                    additional_sha256=label(anchor),
                    default_seed=default,
                    positions=len(chosen),
                    gaps=gaps,
                    coverage=shadow.cover,
                    matches=[
                        {
                            k: r[k]
                            for k in (
                                "location",
                                "seed",
                                "generator",
                                "n",
                                "mode",
                                "draw_offset",
                            )
                        }
                        for r in matches
                    ],
                    subsets=[
                        {
                            k: r[k]
                            for k in ("location", "seed", "generator", "n", "mechanism")
                        }
                        for r in shadow.subsets
                    ],
                )
                self.controls.append(item)
                report["completed"] += 1
                report["replay_count"] += len(matches)
                report["subset_count"] += len(shadow.subsets)
                if gaps:
                    self.gap(
                        "decoys",
                        "Control grid reached a search limit. See screening.json.",
                    )
                del shadow
            except Exception as exc:
                self.gap(
                    "decoys",
                    "Control grid failed. " + type(exc).__name__ + " " + str(exc)[:120],
                )
                break

    def late(self, chosen, max_len):
        """Deepen partial matches and check an additional common software default."""
        from trace import references
        from interspersed import FixedUniform

        limit = min(65536, getattr(self.a.args, "long_offsets", self.offset))
        use_default = getattr(self.a.args, "standard_grid", False)
        self.cover["supplemental"] = dict(
            max_offset=limit, streams=[], anchors=0, pairs=0, unexpanded=0
        )
        sc = self.cover["supplemental"]
        # Extra streams are nominated by data, except for one prespecified MT default.
        pool = list(dict.fromkeys((v[3], v[4]) for v in self.results if v[6]["n"] >= 8))
        default = ("numpy.RandomState.uniform", self.reference_seed)
        if use_default:
            from normal_reference import NAME

            software = [default, (NAME, self.reference_seed)]
            pool = software + [v for v in pool if v not in software]
        if len(pool) > 32:
            sc["unexpanded"] = len(pool) - 32
            self.gap("related streams", "Long-offset stream cap. Split sources.")
        if not pool:
            return
        eligible = [(s, i) for s, i in chosen if len(s.values) >= 8]
        if not eligible:
            return
        y = project(np.stack([s.values[i : i + 8] for s, i in eligible]))
        coarse = [
            (s, 0)
            for s in self.all_series
            if len(s.values) >= 12
            and np.allclose(s.values[:12], s.values[:12].round(4), rtol=0, atol=1e-12)
        ]
        for eng, seed in pool[:32]:
            if (
                limit <= self.offset
                and (eng, seed) in self.keys
                and self.keys.index((eng, seed)) < len(self.bank)
            ):
                continue
            if (eng, seed) not in self.keys:
                self.keys.append((eng, seed))
            idx = self.keys.index((eng, seed))
            _, z, _ = next(references(eng, [seed], limit + max_len + 1))
            self.extra_streams[idx] = z
            sc["streams"].append(
                dict(
                    generator=eng,
                    seed=seed,
                    basis="standard MT19937 default"
                    if use_default and (eng, seed) in software
                    else "earlier nomination",
                )
            )
            start = 0 if idx >= len(self.bank) else self.offset + 1
            for pairs, obs, width, radius in [
                (eligible, y, 8, 0.015),
                (coarse, None, 12, 0.10),
            ]:
                if not pairs:
                    continue
                if obs is None:
                    obs = project(np.stack([s.values[i : i + width] for s, i in pairs]))
                templates = np.lib.stride_tricks.sliding_window_view(
                    z[start : limit + width], width
                )
                sc["anchors"] += len(pairs)
                sc["pairs"] += len(pairs) * len(templates)
                real = 0
                for j, k in proposals(obs, project(templates), radius):
                    s, i = pairs[j]
                    lo, hi = self.fingerprints.get(
                        (id(s), idx, start + k - i, "ordered", 0), (0, 0)
                    )
                    if lo <= i and hi >= i + width:
                        continue
                    if real >= 1400:
                        self.gap("supplemental streams", "Long-offset fit cap.")
                        break
                    self.inspect(s, i, width, idx, start + k, "ordered", 0)
                    real += 1
            if (eng, seed) == default and use_default:
                checker = FixedUniform(z, limit, self.reference_seed)
                self.cover["fixed uniform subsets"] = checker.cover
                for s in self.all_series:
                    for row in checker.search(s):
                        if len(self.subsets) >= 120:
                            self.gap("uniform subsets", "Subset cap reached.")
                            break
                        self.subsets.append(row)
                if checker.cover["omitted"]:
                    self.gap("uniform subsets", "Series or query limit reached.")
        # At most 32 long streams retained for control checks. The search
        # remains limited to recorded software families, offsets and anchors.

    def extended_models(self, max_len):
        allowed = [
            s
            for s in self.all_series
            if not s.plot and 12 <= len(s.values) <= min(max_len, 1024)
        ]
        capped = min(16, self.offset)
        for link in ("lognormal", "logit"):
            group = [
                s
                for s in allowed
                if s.values.min() > 0 and (link != "logit" or s.values.max() < 1)
            ]
            if not group:
                continue
            pairs = [(s, 0) for s in group]
            y = transform(np.stack([s.values[:12] for s in group]), link)
            self.batch(pairs, y, 12, capped, link, 0.004)
        # Alternating values of an interleaved pair. Source cells remain contiguous.
        stride_limit = min(16, self.offset, self.bank.shape[1] - 25)
        inter = [
            s for s in allowed if 2 * len(s.values) + stride_limit <= self.bank.shape[1]
        ]
        if inter and stride_limit >= 0:
            u = project(np.stack([s.values[:12] for s in inter]))
            keys = self.standard_count
            width = stride_limit + 1
            anchors = np.stack(
                [self.bank[:keys, j : j + 24 : 2] for j in range(width)], axis=1
            ).reshape(-1, 12)
            self.cover["modes"]["interleaved"] = dict(
                anchors=len(u),
                window_stream_pairs=len(u) * len(anchors),
                max_offset=stride_limit,
                fits=0,
            )
            for i, j in proposals(u, project(anchors), 0.005):
                idx, off = divmod(j, width)
                self.cover["modes"]["interleaved"]["fits"] += 1
                self.inspect(inter[i], 0, 12, idx, off, "interleaved", 0)
        # Clipping must predict every boundary observation. Nominate on
        # interior coordinates only. Log the number of shapes tested.
        patterns = defaultdict(list)
        for s in allowed:
            if len(s.values) > 256:
                continue
            bounds, keep = bounds_for(s.values)
            if bounds is None:
                continue
            anchor = tuple(map(int, np.flatnonzero(keep)[:12]))
            patterns[anchor].append(s)
        stats = self.cover["modes"]["clipped"] = dict(
            anchors=0,
            window_stream_pairs=0,
            max_offset=min(8, self.offset),
            fits=0,
            patterns=len(patterns),
            omitted=0,
        )
        for rank, (pts, series) in enumerate(
            sorted(patterns.items(), key=lambda t: -len(t[1]))
        ):
            if rank >= 128:
                stats["omitted"] += len(series)
                continue
            width = stats["max_offset"] + 1
            inds = np.arange(width)[:, None] + np.array(pts)
            bank = project(self.bank[: self.standard_count, inds].reshape(-1, 12))
            obs = project(np.stack([s.values[list(pts)] for s in series]))
            stats["anchors"] += len(obs)
            stats["window_stream_pairs"] += len(obs) * len(bank)
            for i, j in proposals(obs, bank, 0.015):
                idx, off = divmod(j, width)
                stats["fits"] += 1
                self.inspect(series[i], 0, 12, idx, off, "clipped", 0)
        if stats["omitted"]:
            self.gap("clipped", "Boundary-pattern budget reached.")
        self.cover["extended_groups"] = len(allowed)

    def inspect(self, s, i, width, idx, off, model, degree):
        source = s.values[i:]
        engine, seed = self.keys[idx]
        key = (id(s), idx, off - i, model, degree)
        lo, hi = self.fingerprints.get(key, (0, 0))
        if lo <= i and hi >= i + width:
            return
        n = min(len(source), self.cover["max_replay_length"])
        y = source[:n]
        z = self.stream(idx)[off : off + n]
        pixel = s.plot["precision"] if s.plot else None
        perm = None
        t = s.other if model in ("covariate", "logcovariate") else None
        if model == "unordered":
            order = np.argsort(y, kind="stable")
            pos = np.argsort(z, kind="stable")
            info = None
            for ranks in [pos, pos[::-1]]:
                perm = np.empty(n, dtype=int)
                perm[order] = ranks
                if np.array_equal(perm, np.arange(n)):
                    continue
                info = solve(z[perm], y, pixel=pixel, unordered=True)
                if info:
                    break
        elif model in ("lognormal", "logit"):
            info = nonlinear(z, y, model)
        elif model == "logcovariate":
            info = nonlinear(z, y, "lognormal", t)
        elif model == "clipped":
            info = censored(z, y)
        elif model == "interleaved":
            z = self.bank[idx, off : off + 2 * n : 2]
            info = solve(z, y)
            if info:
                info["stride"] = 2
        elif degree:
            info = solve(z, y, degree, t, pixel)
            if not info and n > 12 and not s.plot:
                # A curve may leave an initially smooth regime. Only use a
                # contiguous prefix. Refit and verify the chosen interval.
                low = 12
                base = solve(z[:low], y[:low], degree, None if t is None else t[:low])
                if base:
                    high = n
                    while high > low + 1:
                        k = (low + high) // 2
                        trial = solve(
                            z[:k], y[:k], degree, None if t is None else t[:k]
                        )
                        if trial:
                            base = trial
                            low = k
                        else:
                            high = k
                    info = base
                    if t is not None:
                        t = t[:low]
        else:
            info = extend(z, y, width, pixel)
            if not s.plot and (info is None or info["n"] < len(y)) and len(y) >= 12:
                self.counts["mixed_format_trials"] += 1
                mixed = exported_prefix(z, y)
                if mixed and (info is None or info["n"] < mixed["n"]):
                    info = mixed
        if info is None:
            self.counts["failed_fit"] += 1
            return
        m = info["n"]
        if len(self.results) >= 900:
            self.gap("all series", "Replay limit reached.")
            return
        self.fingerprints[key] = (i, i + m)
        if degree and abs(info["scale"]) * np.std(z) < max(np.ptp(y) * 1e-9, 1e-15):
            return
        self.results.append((s, i, model, engine, seed, off, info, perm, t))

    def emit(self):
        # Compare intervals by source, orientation and stream position. Alias hits
        # from the same cells are not independent support, even across detectors.
        keep = defaultdict(list)
        rows = []
        aliases = {}
        for s, i, kind, eng, seed, off, info, perm, t in sorted(
            self.results, key=lambda x: (-x[6]["n"], x[0].scope != "label", x[1])
        ):
            n = info["n"]
            axis = (s.source, s.axis, s.line, eng, seed)
            left = s.start + i
            base = eng.split("@word")[0]
            alias = (s.source, s.axis, s.line, left, n, base, seed)
            if alias in aliases:
                prior = rows[aliases[alias]]
                if eng != prior["generator"] and not any(
                    t["generator"] == eng and t["draw_offset"] == off
                    for t in prior["alternatives"]
                ):
                    prior["alternatives"].append(
                        dict(generator=eng, draw_offset=off, mode=kind)
                    )
                continue
            if any(
                lo <= left and left + n <= hi and off == o + left - lo
                for lo, hi, o in keep[axis]
            ):
                continue
            keep[axis].append((left, left + n, off))
            here = s.location(i, n)
            expected = info.pop("predicted")
            obs = s.values[i : i + n]
            idx = self.keys.index((eng, seed))
            stride = info.get("stride", 1)
            next_z = self.stream(idx)[off + 1 : off + n * stride + 1 : stride]
            ctrl = predict(next_z if perm is None else next_z[perm], info, t)
            draws = (np.arange(n, dtype=int) * stride if perm is None else perm) + off
            cue = re.search(
                r"\b(simulat\w*|bootstrap\w*|jitter\w*|imput\w*|synthetic|randomisation|randomization|null model|monte carlo)\b",
                s.heading,
                re.I,
            )
            role = "Check simulation or plotting" if cue else "Verify measurement"
            if s.plot:
                role = s.plot["role"]
            extra = []
            if kind == "ordered":
                # Show repeated prefixes explicitly without adding draws to the fit.
                v = s.values[i + n : i + 2 * n]
                stop = next((j for j, k in enumerate(v) if k != obs[j]), len(v))
                if stop >= 4 and len(set(v[:stop])) >= 4:
                    extra.append(
                        dict(
                            first=s.location(i, stop),
                            again=s.location(i + n, stop),
                            n=stop,
                        )
                    )
            got = int(np.sum(abs(ctrl - obs) <= info["tolerance"]))
            record = dict(
                location=here,
                source=s.source,
                scope=s.scope,
                axis=s.axis,
                line=s.line,
                first=left,
                context=s.location(),
                heading=s.heading,
                header_cell=s.header,
                role=role,
                plot=s.markers(i, n),
                generator=eng,
                seed=seed,
                draw_offset=off,
                mode=kind,
                **info,
                draws=draws.tolist(),
                observed=obs.tolist(),
                predicted=expected.tolist(),
                covariate=t.tolist() if t is not None else None,
                shifted_matches=got,
                repeated_prefix=extra,
                preceding=i,
                remaining=len(s.values) - i - n,
                covariate_column=s.other_line if t is not None else None,
                alternatives=[],
                discovery_only=True,
            )
            if (
                kind == "ordered"
                and i <= off
                and n < len(s.values) <= 4096
                and not s.plot
                and off - i + len(s.values) <= len(self.stream(idx))
            ):
                whole = self.stream(idx)[off - i : off - i + len(s.values)]
                recon = predict(whole, info)
                delta = s.values - recon
                matches = abs(delta) <= info["tolerance"]
                if matches.sum() >= max(n + 2, len(s.values) * 0.8):
                    record["extension"] = dict(
                        location=s.location(),
                        first=s.start,
                        draw_offset=off - i,
                        n=len(s.values),
                        matched=int(matches.sum()),
                        exception_indices=np.flatnonzero(~matches).tolist(),
                        observed=s.values.tolist(),
                        predicted=recon.tolist(),
                        caution="Complete range with coefficients fixed. Exceptions retained. Neither omissions nor repeats count as new generator evidence.",
                    )
            record["grade"] = (
                "context"
                if (cue or role.startswith("Possible jitter"))
                else "provisional"
                if (
                    n < 8
                    or got == n
                    or s.plot
                    or kind != "ordered"
                    or "scientific_below" in info
                    or eng == "MT19937.ziggurat256"
                )
                else "replay"
            )
            aliases[alias] = len(rows)
            rows.append(record)
        index = {}
        for h in self.a.hits:
            if (
                h["test"]
                in (
                    "ordered RNG match",
                    "RNG sequence candidate",
                    "rounded stream lead",
                )
                and len(h["locations"]) == 1
            ):
                d = h["details"]
                key = (
                    h["locations"][0],
                    d.get("generator", "").replace("R.MersenneTwister.", "R."),
                    d.get("seed"),
                )
                index.setdefault(key, h)
        for j, r in enumerate(rows):
            key = (r["location"], r["generator"], r["seed"])
            h = index.get(key)
            details = {
                k: r[k]
                for k in (
                    "n",
                    "generator",
                    "seed",
                    "draw_offset",
                    "decimals",
                    "scale",
                    "intercept",
                    "mode",
                    "shifted_matches",
                    "grade",
                    "role",
                    "repeated_prefix",
                    "resolution_index",
                )
            }
            details["context_range"] = r["context"]
            details["replay_index"] = j
            details["review_only"] = True
            if h is not None and "replay_index" not in h["details"]:
                h["details"].update(
                    {k: v for k, v in details.items() if k not in h["details"]}
                )
            else:
                self.a.hit("RNG replay candidate", [r["location"]], details)
                h = self.a.hits[-1]
            r["signal"] = h["id"]
        for i, r in enumerate(self.subsets):
            self.a.hit(
                "RNG interspersed subset",
                [r["location"]],
                dict(
                    n=r["n"],
                    source_n=r["source_n"],
                    subset_index=i,
                    review_only=True,
                    grade="provisional",
                    generator=r["generator"],
                    seed=r["seed"],
                    common_offset_matches=r["common_offset_matches"],
                ),
            )
            r["signal"] = self.a.hits[-1]["id"]
        self.cover.update(
            mixed_format_trials=self.counts["mixed_format_trials"],
            replays=len(rows),
            subsets=len(self.subsets),
            accepted_before_linkage=len(self.results),
            failed_fit=self.counts["failed_fit"],
        )
        return rows

    def finish(self):
        if not self.allowed:
            self.cover["disabled"] = True
            return []
        chosen = self.select()
        if not chosen:
            return []
        self.search(chosen)
        try:
            rows = self.emit()
            del self.bank
            self.extra_streams.clear()
            self.negative_controls(chosen, getattr(self.a.args, "decoys", 0))
            return rows
        finally:
            if hasattr(self, "bank"):
                del self.bank
            self.sheets.clear()
            self.all_series.clear()
            self.results.clear()
