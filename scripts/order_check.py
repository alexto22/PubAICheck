"""Conditional order checks on disjoint columns. No independence claim about papers."""
from collections import Counter, defaultdict
from math import perm

import numpy as np

# Each skipped position is a separate prespecified comparison.
PATTERNS = [(n, None) for n in (8, 6, 5, 4)] + [(8, i) for i in range(1, 7)]
PLACES = (None, 3, 2, 1)
MAX_VALUES = 30000
MAX_PAIRS = 50000
MAX_RESULTS = 100
TEST = "short ordered column match"


def chance(word, counts, n):
    """Probability of a fixed word at fixed positions without replacement."""
    used = Counter()
    p = 1.
    for i, value in enumerate(word):
        p *= (counts[value] - used[value]) / (n - i)
        used[value] += 1
    return p


def comparisons(blocks, width):
    starts = Counter()
    for col, _, values in blocks:
        starts[col] += max(0, len(values) - width + 1)
    return (sum(starts.values()) ** 2 - sum(k*k for k in starts.values())) // 2


class OrderCheck:
    def __init__(self, audit):
        self.audit = audit
        self.sheets = []
        self.scope = audit.cover["short column matches"] = dict(
            cells=0, skipped_spans=0, candidates=0, candidate_limit=False,
            comparisons=0, families=2, precision=list(PLACES), patterns=PATTERNS,
            omitted_results=0, combined_windows=0, bucket_limit=0,
            model="Shuffle the later column within its contiguous numeric span. "
                  "Check exchangeability, shared controls and ordering before interpretation.",
            adjustment="Bonferroni over column windows, precisions and gaps, times two for the RNG family.")

    def table(self, name, runs):
        if len({col for col, _, _ in runs}) < 2:
            return
        blocks = []
        for col, start, values in runs:
            if self.scope["cells"] + len(values) > MAX_VALUES:
                self.scope["skipped_spans"] += 1
                continue
            self.scope["cells"] += len(values)
            blocks.append((col, start, values))
        if len({b[0] for b in blocks}) > 1:
            self.sheets.append((name, blocks))
            self.scope["comparisons"] += len(PLACES) * sum(comparisons(blocks, n) for n, _ in PATTERNS)

    def scan(self, name, blocks, places):
        from linkage import coord
        adjusted = self.scope["comparisons"] * self.scope["families"]
        data = []
        for c, start, x in blocks:
            values = (x if places is None else np.round(x, places)).tolist()
            data.append((c, start, values, Counter(values)))
        longest = max(len(v) for _, _, v, _ in data)
        for n, gap in PATTERNS:
            # Even a word of singletons cannot pass this comparison. Keep
            # its starts in the correction factor despite skipping lookup.
            if 20*adjusted > perm(longest, n-int(gap is not None)):
                continue
            seen = defaultdict(list)
            for col, start, values, counts in data:
                for j in range(len(values) - n + 1):
                    segment = values[j:j+n]
                    word = tuple(segment if gap is None else segment[:gap]+segment[gap+1:])
                    if len(set(word)) < 4:
                        continue
                    bucket = seen[word]
                    for prev, row, missing in bucket:
                        if prev == col or (gap is not None and missing == segment[gap]):
                            continue
                        if self.scope["candidates"] >= MAX_PAIRS:
                            self.scope["candidate_limit"] = True
                            return
                        self.scope["candidates"] += 1
                        p = chance(word, counts, len(values))
                        if p * adjusted > .05:
                            continue
                        if all(a <= b for a, b in zip(word, word[1:])) or all(
                                a >= b for a, b in zip(word, word[1:])):
                            continue
                        loc = [name + "!" + coord("column", c, r, n)
                               for c, r in [(prev, row), (col, start+j)]]
                        details = dict(n=n, matched=len(word), skipped_position_1_based=None if gap is None else gap+1,
                                       decimal_places=places, first_values=list(map(float, word)),
                                       target_span=coord("column", col, start, len(values)),
                                       target_counts=[counts[v] for v in word],
                                       p=float(p), adjusted_p=float(p * adjusted), comparisons=adjusted,
                                       assumption=self.scope["model"])
                        yield (name, prev, col, start+j-row), row, loc, details
                    if len(bucket) < 12:
                        bucket.append((col, start+j, None if gap is None else segment[gap]))
                    else:
                        self.scope["bucket_limit"] += 1

    def finish(self):
        groups = defaultdict(list)
        for name, blocks in self.sheets:
            for places in PLACES:
                if self.scope["candidate_limit"]:
                    break
                for key, row, loc, details in self.scan(name, blocks, places):
                    groups[key].append((row, loc, details))
        # Overlapping windows for one displacement describe one lead. Retain
        # every qualifying window in the technical record, including precision.
        selected = []
        for rows in groups.values():
            stop = 0
            for row, loc, d in sorted(rows, key=lambda v: v[0]):
                if row >= stop:
                    cluster = []
                    selected.append(cluster)
                cluster.append((loc, d))
                stop = max(stop, row+d["n"])
        best = lambda pair: pair[1]["adjusted_p"]
        for cluster in selected:
            cluster.sort(key=best)
        selected.sort(key=lambda group: best(group[0]))
        self.scope["omitted_results"] = max(0, len(selected)-MAX_RESULTS)
        for group in selected[:MAX_RESULTS]:
            loc, d = group[0]
            self.scope["combined_windows"] += len(group)-1
            d["other_windows"] = [dict(locations=l, **v) for l, v in group[1:]]
            self.audit.hit(TEST, loc, d)
        if any(self.scope[k] for k in ("candidate_limit", "bucket_limit", "skipped_spans", "omitted_results")):
            self.audit.skip(TEST, "columns", "Bounded search. See short column matches in coverage.")
        self.sheets.clear()
