"""Check fixed, high-precision uniform templates interspersed with other measurements."""

from __future__ import annotations
import numpy as np


class FixedUniform:
    """This is a prespecified numerical grid. Matching cells need not occupy a contiguous stream."""

    def __init__(self, stream, max_position, reference_seed=5489):
        self.seed = reference_seed
        self.z = stream[: max_position + 1]
        self.order = np.argsort(self.z)
        self.sorted = self.z[self.order]
        self.frac = (100 * self.z) % 1
        self.frac_order = np.argsort(self.frac)
        self.sorted_frac = self.frac[self.frac_order]
        self.grid = [
            (i / 10, (j - i) / 10) for i in range(10) for j in range(i + 1, 11)
        ]
        self.cover = dict(
            series=0,
            points=0,
            templates=0,
            lookups=0,
            method="MT19937 standard initialization, 53-bit uniforms. Multiples of one tenth in the unit interval or offsets in hundredths. Check every retained source cell.",
            grid=self.grid,
            draws=len(self.z),
            seed=self.seed,
            partial=True,
            omitted=0,
        )

    @staticmethod
    def find(v, s):
        j = np.searchsorted(s, v)
        prev = np.maximum(0, j - 1)
        nxt = np.minimum(j, len(s) - 1)
        return np.where(abs(v - s[prev]) < abs(v - s[nxt]), prev, nxt)

    def search(self, s):
        y = s.values
        n = len(y)
        if s.plot or s.scope != "run" or n < 8:
            return
        high = np.abs(y - y.round(8)) > np.maximum(1.0e-13, 16 * abs(np.spacing(y)))
        if sum(high) < 6:
            return
        if (
            self.cover["series"] >= 1200
            or self.cover["points"] + n > 150000
            or n > 50000
        ):
            self.cover["omitted"] += 1
            return
        self.cover["series"] += 1
        self.cover["points"] += n
        unit = (y > 0) & (y < 1) & high

        def emit(mask, j, base, scale, method):
            # Only one observation per unique generator draw supports the count.
            pos = np.flatnonzero(mask)
            draws = j[mask]
            unique = np.unique(draws)
            if len(unique) < 6 or len(pos) != len(unique):
                return
            if np.ptp(pos) + 1 == len(pos) and np.all(np.diff(draws) == 1):
                return
            if method == "hundredths":
                # Confirm an independent common baseline in at least six cells.
                common = int(np.max(np.unique(base[mask], return_counts=True)[1]))
                if common < 6:
                    return
            else:
                common = len(pos)
            prev = (
                (base + scale * self.z[j])
                if method == "fixed"
                else (base[mask] + scale * self.z[draws])
            )
            pred = prev[mask] if method == "fixed" else prev
            shifted = self.z[(draws + 1) % len(self.z)] * scale + (
                base if method == "fixed" else base[mask]
            )
            return dict(
                n=len(pos),
                source=s.source,
                location=s.location(),
                axis=s.axis,
                line=s.line,
                first=s.start,
                source_n=n,
                heading=s.heading,
                coverage="subset",
                generator="numpy.RandomState.uniform",
                seed=self.seed,
                mechanism=method,
                scale=scale,
                offsets=(
                    [base] * len(pos) if method == "fixed" else base[mask].tolist()
                ),
                common_offset_matches=common,
                positions=pos.tolist(),
                draws=draws.tolist(),
                max_draw=len(self.z) - 1,
                range_limit="Fixed scale and offset grid. A variable offset is weaker evidence. No unique software attribution.",
                observed=y[mask].tolist(),
                predicted=pred.tolist(),
                shifted_matches=int(np.sum(abs(shifted - y[mask]) <= 1e-12)),
                tolerance=1.0e-12,
                discovery_only=True,
                grade="provisional",
            )

        if sum(unit) >= 6:
            pos = np.flatnonzero(unit)
            v = y[unit]
            for base, scale in self.grid:
                self.cover["templates"] += 1
                self.cover["lookups"] += len(v)
                j = self.order[self.find((v - base) / scale, self.sorted)]
                ok = abs(v - (base + scale * self.z[j])) <= 1e-12
                if sum(ok) < 6:
                    continue
                indices = np.zeros(n, int)
                indices[pos] = j
                mask = np.zeros(n, bool)
                mask[pos] = ok
                r = emit(mask, indices, base, scale, "fixed")
                if r:
                    yield r
        if sum(high & (abs(y) > 1) & (abs(y) < 1000)) >= 6:
            self.cover["templates"] += 1
            self.cover["lookups"] += len(y)
            indices = self.frac_order[self.find((100 * y) % 1, self.sorted_frac)]
            offsets = (y - self.z[indices]).round(2)
            mask = (
                (abs(y - offsets - self.z[indices]) <= 1.0e-12)
                & high
                & (abs(y) > 1)
                & (abs(y) < 1000)
            )
            if sum(mask) >= 6:
                r = emit(mask, indices, offsets, 1.0, "hundredths")
                if r:
                    yield r
