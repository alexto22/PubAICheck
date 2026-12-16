"""Bounded ordered-stream matching. Every hit must reproduce in original units."""

import random
import shutil
import subprocess
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path

import numpy as np
from openpyxl.utils import get_column_letter as col


def generators(seed, n):
    for method in ("normal", "uniform"):
        for kind, rng in [
            ("RandomState", np.random.RandomState(seed)),
            ("default_rng", np.random.default_rng(seed)),
        ]:
            yield f"numpy.{kind}.{method}", getattr(rng, method)(size=n)
    r = random.Random(seed)
    yield "python.Random.random", np.array([r.random() for _ in range(n)])
    for method in ("gauss", "normalvariate"):
        r = random.Random(seed)
        yield (
            "python.Random." + method,
            np.array([getattr(r, method)(0, 1) for _ in range(n)]),
        )


def runs(rows, axis):
    for i, row in enumerate(rows, 1):
        for valid, group in groupby(enumerate(row, 1), lambda t: t[1] is not None):
            if not valid:
                continue
            part = list(group)
            if len(part) < 6:
                continue
            start = part[0][0]

            def loc(a, b, i=i, start=start, axis=axis):
                if axis == "row":
                    return f"{col(start + a)}{i}:{col(start + b - 1)}{i}"
                return f"{col(i)}{start + a}:{col(i)}{start + b - 1}"

            yield loc, np.asarray([x[1] for x in part], dtype=float)


def numeric(v):
    if isinstance(v, bool) or v is None:
        return None
    try:
        x = float(v)
        return x if np.isfinite(x) else None
    except (TypeError, ValueError):
        return None


class Fingerprints:
    def __init__(self, a):
        self.a = a
        self.seen = defaultdict(list)
        self.width = a.args.window
        self.bank = []
        self.r = {}
        self.windows = 0
        self.budget = False
        self.tables = []

    def initialize(self):
        a = self.a
        w = self.width
        seeds = [i for i in a.args.seeds if i <= 2147483647]
        if seeds and shutil.which("Rscript") and len(seeds) <= 128:
            try:
                n = a.args.offset + 4096
                command = [
                    "Rscript",
                    "--vanilla",
                    str(Path(__file__).with_name("r_streams.R")),
                    str(n),
                    *map(str, seeds),
                ]
                lines = subprocess.run(
                    command, capture_output=True, text=True, check=True, timeout=30
                ).stdout.splitlines()
                bank = {}
                for i, seed in enumerate(seeds):
                    for j, method in enumerate(("rnorm", "runif")):
                        data = np.fromstring(lines[1 + 2 * i + j], sep=" ")
                        if len(data) != n:
                            raise ValueError("incorrect stream length")
                        bank[(seed, "R.MersenneTwister." + method)] = data
                self.r = bank
                a.cover["R"] = dict(version=lines[0], seeds=seeds, normal="Inversion")
            except Exception as e:
                a.skip("R RNG", "reference streams", str(e))
        else:
            a.skip(
                "R RNG",
                "reference streams",
                "requires Rscript and at most 128 signed 32-bit seeds",
            )
        if len(seeds) != len(a.args.seeds):
            a.skip(
                "R RNG",
                "reference streams",
                "unsigned seeds above R integer range excluded from R only",
            )
        for seed in a.args.seeds:
            streams = list(generators(seed, w + a.args.offset))
            streams.extend((k, v) for (s, k), v in self.r.items() if s == seed)
            for gen, z in streams:
                for off in range(a.args.offset + 1):
                    self.bank.append((gen, seed, off, z[off : off + w]))
        z = np.array([v[-1] for v in self.bank])
        self.z = z - z.mean(1, keepdims=True)
        self.norm = np.linalg.norm(self.z, axis=1)
        self.unit = self.z / self.norm[:, None]
        self.max_windows = max(1, 80000000 // len(self.bank))

    def table(self, name, rows):
        from itertools import zip_longest

        from identifiers import GeneColumns

        identifiers = GeneColumns()
        clean = []
        cells = 0
        words = {}
        links = getattr(self.a, "links", None)
        for row in rows:
            cells += max(1, len(row))
            if cells > 500000:
                self.a.skip(
                    "ordered numbers", name, "500,000 cell limit. Only prefix examined"
                )
                break
            if name.lower().endswith((".csv", ".tsv")) and hasattr(self.a, "formulas"):
                for col_index, v in enumerate(row, 1):
                    if isinstance(v, str) and v.startswith("="):
                        sheet = self.a.formulas.sheets.setdefault(name, Counter())
                        sheet["delimited_text"] += 1
                        self.a.formulas.observe(
                            name, col(col_index) + str(len(clean) + 1), v, None
                        )
            identifiers.push(len(clean) + 1, row)
            clean.append([numeric(v) for v in row])
            if links is not None:
                for k, (v, x) in enumerate(zip(row, clean[-1]), 1):
                    if x is None and isinstance(v, str) and v.strip():
                        if links.text_count >= 100000:
                            links.counts["context_text_omitted"] = True
                            break
                        words[len(clean), k] = " ".join(v.split())[:70]
                        links.text_count += 1
        identifiers.finish(self.a, name)
        if links is not None:
            links.text[name] = words
        self.tables.append(
            dict(
                source=name,
                rows=len(clean),
                numeric=sum(x is not None for r in clean for x in r),
            )
        )
        if hasattr(self.a, "links"):
            self.a.attempt(
                "series comparison", name, lambda: self.a.links.table(name, clean)
            )
        if hasattr(self.a, "curve_screen"):
            self.a.attempt(
                "curves and background rates",
                name,
                lambda: self.a.curve_screen.table(name, clean, words),
            )
        for axis, rr in [("column", zip_longest(*clean)), ("row", clean)]:
            for loc, x in runs(rr, axis):
                if len(np.unique(x)) < 6:
                    continue
                # Unique high-resolution values only. Keep ties with their multiplicities.
                if np.any(x != np.floor(x)):
                    key = np.sort(x).tobytes()
                    here = name + "!" + loc(0, len(x))
                    for old, v in self.seen[key][:1]:
                        if not np.array_equal(x, v):
                            self.a.hit(
                                "permuted measurements",
                                [old, here],
                                dict(
                                    n=len(x),
                                    ordering="reversed"
                                    if np.array_equal(x, v[::-1])
                                    else "permuted",
                                ),
                            )
                    if not self.seen[key]:
                        self.seen[key].append((here, x))
                if len(x) >= self.width and not self.budget:
                    self.match(name, loc, x)

    def match(self, name, loc, x):
        w = self.width
        if not self.bank:
            self.initialize()
        v = np.lib.stride_tricks.sliding_window_view(x, w)
        batch = max(1, min(256, 2000000 // len(self.bank)))
        for k in range(0, len(v), batch):
            n = min(len(v) - k, batch, self.max_windows - self.windows)
            if n <= 0:
                self.budget = True
                self.a.skip(
                    "RNG",
                    name,
                    "Global candidate budget exhausted. Split input or reduce search grid",
                )
                break
            y = v[k : k + n]
            center = y - y.mean(1, keepdims=True)
            scale = np.linalg.norm(center, axis=1)
            self.windows += n
            corr = (center / np.maximum(scale[:, None], 1e-300)) @ self.unit.T
            for i, j in zip(*np.where(np.abs(corr) >= 0.999999)):
                gen, seed, off, z = self.bank[j]
                yy = y[i]
                if np.unique(yy).size < 8:
                    continue
                b = float((center[i] @ self.unit[j]) / self.norm[j])
                c = float(yy.mean() - b * z.mean())
                err = float(np.max(np.abs(yy - (c + b * z))))
                tol = max(
                    1e-12 * float(np.ptp(yy)),
                    float(np.spacing(np.max(abs(yy)))) * 8,
                    self.a.args.atol,
                )
                if err > tol or tol > 0.001 * np.ptp(yy):
                    continue
                start = int(k + i)
                # Use all additional consecutive values as a check without refitting.
                zz = (
                    self.r[seed, gen][: off + min(len(x) - start, 4096)]
                    if gen.startswith("R.")
                    else dict(generators(seed, off + min(len(x) - start, 4096)))[gen]
                )
                if start and off and abs(x[start - 1] - (c + b * zz[off - 1])) <= tol:
                    continue
                predicted = c + b * zz[off:]
                errors = np.abs(predicted - x[start : start + len(predicted)])
                fail = np.flatnonzero(errors > tol)
                length = int(fail[0]) if len(fail) else len(errors)
                if length < w:
                    continue
                err = float(errors[:length].max())
                self.a.hit(
                    "ordered RNG match",
                    [name + "!" + loc(start, start + length)],
                    dict(
                        generator=gen,
                        seed=seed,
                        draw_offset=int(off),
                        n=length,
                        fit_n=w,
                        additional_consecutive=length - w,
                        scale=b,
                        intercept=c,
                        max_error=err,
                        tolerance=tol,
                        first_observed=yy[:3].tolist(),
                        first_replayed=(c + b * z[:3]).tolist(),
                    ),
                )

    def finish(self):
        self.a.cover["ordered numbers"] = dict(
            tables=self.tables,
            windows=self.windows,
            streams=len(self.bank),
            comparisons=self.windows * len(self.bank),
            budget_exhausted=self.budget,
            window=self.width,
        )
