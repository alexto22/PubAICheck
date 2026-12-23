"""Fixed-prefix screening of statistical references with held-out order checks."""
from collections import Counter, defaultdict
from itertools import islice
from math import factorial, prod
from functools import lru_cache
import random

import numpy as np

from discovery import round_robin
from field_index import COMMON, get_bank
from scipy.spatial import cKDTree
from field_prefix import fit, unit
from field_series import disjoint

TRAIN, CHECK = 8, 12
WINDOWS, NEAREST, LIMIT = 4096, 4, 160
MODES = ("linear", "log", "increments")
STRIDES = (1, 2, 3, 4)
# The search cap spans all strides. Each signed lookup nominates at most
# NEAREST streams using training cells alone. Reserve half for column tests.
FACTOR = 2 * WINDOWS * len(MODES) * 2 * NEAREST


def worklist(records, scope):
    """Lead with sample coordinates and link back to the exact field record."""
    from workbench import HEAD, e, short, table

    leads = []
    for index, record in enumerate(records):
        rows = [record] if record.get("grade")=="held-out stream order" else []
        for r in rows + record.get("stream_checks", []):
            reuse = r.get("shared_draws")
            title = f'{short(r["source"])} · {r["sheet"]} {r["cells"]}'
            link = ""
            if reuse:
                other = f'{short(reuse["source"])} · {reuse["sheet"]} {reuse["cells"]}'
                link = f'<p class="cue">{reuse["count"]} reference draws also occur in {e(other)}. Count this as shared evidence.</p>'
            leads.append(
                '<details class="item"><summary><span class="summary">'
                f'<span class="eyebrow">{e(r["transform"])} · stride {r["stride"]}</span>'
                f'<span class="label">{e(title)}</span><span class="where">{e(r["model"])} · seed {r["seed"]} · '
                f'offset {r["offset"]} · adjusted P = {r["adjusted_p"]:.3g}</span></span></summary>'
                '<div class="body">' + link
                + table(["Used to fit", "Used to check"], [(", ".join(r["training_cells"]), ", ".join(r["withheld_cells"]))])
                + f'<p>Transformed values follow {r["intercept"]:.10g} + ({r["scale"]:.10g} × draw) '
                  f'within {r["tolerance"]:.3g}. See fields.json, record {index} (zero-based).</p>'
                + '<p>' + e(r["assumption"]) + '</p></div></details>')
    limited = any(scope.get(k) for k in ("truncated","records_omitted","excess_neighbors"))
    note = '<p class="note">Search limits reached. Check the coverage record.</p>' if limited else ""
    return (HEAD + '<nav>PubAICheck · Embedded streams <a href="fields.json">Full field record</a> <a href="groups.html">Linked groups</a></nav>'
            + f'<h1>{len(leads)} stream match{"es" if len(leads)!=1 else ""} for review</h1>'
            + f'<p>Screened {scope.get("windows",0):,} windows. Eight values select the fit and twelve check it. '
              'Check the original cells, assumptions and stated use before drawing conclusions. '
              'The full record contains other numerical checks.</p>' + note
            + "".join(leads) + '</body></html>')


@lru_cache(maxsize=1)
def extra_streams():
    """Statistical reference draws only. Reuse the common seed schedule."""
    streams = []
    for seed in COMMON:
        rng = random.Random(seed)
        streams.append(("Python.Random.normalvariate", seed,
                        np.array([rng.normalvariate(0, 1) for _ in range(512)])))
        rng = random.Random(seed)
        streams.append(("python.Random.random", seed,
                        np.array([rng.random() for _ in range(512)])))
        for dist in ("normal", "uniform"):
            generator = np.random.Generator(np.random.PCG64DXSM(seed))
            streams.append(("numpy.PCG64DXSM." + dist, seed, getattr(generator, dist)(size=512)))
    prefixes = np.vstack([np.lib.stride_tricks.sliding_window_view(y, TRAIN)[:256]
                          for _, _, y in streams])
    return streams, cKDTree(unit(prefixes))


def positions(span):
    size = len(span.y)
    for start in range(max(0, size-TRAIN-CHECK+1)):
        for stride in STRIDES:
            if start + stride*(TRAIN+CHECK-1) < size:
                yield span, start, stride


def training(values, mode):
    if mode == "log":
        if min(values) <= 0:
            return
        return np.log(values)
    if mode == "increments":
        return np.diff(values)
    return values


def validate(span, start, stride, mode, sign, model, seed, offset, stream):
    n = TRAIN + CHECK
    z = stream[offset:offset+n]
    if len(z) != n:
        return
    extra = int(mode == "increments")
    raw = span.y[start:start+(n+extra)*stride:stride]
    if len(raw) != n+extra:
        return
    y = training(raw, mode)
    if y is None or not np.isfinite(y).all():
        return
    params = fit(sign*z[:TRAIN], y[:TRAIN])
    if not params:
        return
    a, b, tol, places = params
    pred = a + sign*b*z
    err = np.abs(y-pred)
    if not np.all(err <= tol):
        return
    if places is not None and not np.all(
            abs(y-np.round(y, places)) <= abs(np.spacing(y))*8):
        return
    # Conditional on the training prefix and validation multiset, require
    # each prediction to admit only its own observed value (ties allowed).
    check = y[TRAIN:]
    if np.any((abs(pred[TRAIN:,None]-check[None,:]) <= tol)
              & (check[:,None] != check[None,:])):
        return
    p = prod(factorial(m) for m in Counter(check).values()) / factorial(CHECK)
    if FACTOR * p > .05:
        return
    cells = [span.ref(start+i*stride, 1)["cells"].split(":")[0] for i in range(n+extra)]
    return dict(**span.ref(start,(len(raw)-1)*stride+1), sample_cells=cells,
                training_cells=cells[:TRAIN+extra], withheld_cells=cells[TRAIN+extra:],
                model=model, seed=int(seed), offset=int(offset), stride=stride, transform=mode,
                grade="held-out stream order", n=n, matched=n, withheld=CHECK,
                withheld_matched=CHECK, exceptions=[], scale=float(sign*b), intercept=a,
                decimal_places=places, tolerance=tol, residual_max=float(err.max()),
                p=p, adjusted_p=FACTOR*p, correction_factor=FACTOR,
                assumption="Exchangeable held-out values in the stated transform. "
                           "Check dependence, simulation, jitter and derivation.",
                method="Eight transformed values select and fit a reference. Twelve check without refitting.")


def consolidate(rows):
    # A sliding lookup often rediscovers the same stream one draw later.
    # Never interpret repeated use of a draw as independent corroboration.
    unique = []
    grouped = defaultdict(list)
    for row in rows:
        key = row["model"], row["seed"]
        for prior in grouped[key]:
            shared = TRAIN + CHECK - abs(prior["offset"]-row["offset"])
            if shared <= 0:
                continue
            if disjoint(prior, row):
                continue
            if (prior["source"],prior["sheet"],prior["axis"],prior["stride"],prior["transform"]) != (
                    row["source"],row["sheet"],row["axis"],row["stride"],row["transform"]):
                continue
            shift = row["offset"] - prior["offset"]
            if prior["sample_cells"][max(0,shift)] != row["sample_cells"][max(0,-shift)]:
                continue
            prior.setdefault("overlapping_checks", []).append(row)
            break
        else:
            grouped[key].append(row)
            unique.append(row)
    for group in grouped.values():
        for i, row in enumerate(group):
            for prior in group[:i]:
                shared = TRAIN + CHECK - abs(prior["offset"]-row["offset"])
                if shared > 0 and disjoint(prior, row):
                    row["shared_draws"] = dict(source=prior["source"], sheet=prior["sheet"],
                                               cells=prior["cells"], count=shared,
                                               same_start=prior["offset"]==row["offset"],
                                               independent=False)
                    break
    return unique


def search(seq, bank=None):
    windows = list(islice(round_robin([positions(s) for s in seq if len(s.y)>=TRAIN+CHECK]), WINDOWS+1))
    scope = dict(window_cap=WINDOWS, truncated=len(windows)>WINDOWS,
                 windows=min(WINDOWS,len(windows)), modes=MODES, strides=STRIDES,
                 nearest=NEAREST, lookup_rows=0, candidates=0, rejected=0,
                 excess_neighbors=0, factor=FACTOR, records_omitted=0)
    if not windows:
        return [], scope
    bank = bank if bank is not None else get_bank()
    scope["bank"] = bank.sig
    streams, tree = extra_streams()
    scope["extra_models"] = sorted({k for k, _, _ in streams})
    scope["extra_offsets"] = 256
    scope["extra_seeds"] = COMMON
    proposals, queries = [], []
    for span, start, stride in windows[:WINDOWS]:
        for mode in MODES:
            extra = int(mode=="increments")
            if start+(TRAIN+CHECK+extra-1)*stride >= len(span.y):
                continue
            y = training(span.y[start:start+(TRAIN+extra)*stride:stride], mode)
            if y is None or not np.isfinite(y).all() or len(set(y))<5:
                continue
            for sign in (1, -1):
                queries.append(sign*y)
                proposals.append((span, start, stride, mode, sign))
    scope["lookup_rows"] = len(queries)
    leads = []
    for first in range(0,len(queries),256):
        q = np.stack(queries[first:first+256])
        neighbors = defaultdict(list)
        for i, pos, similarity in bank.matches(q, TRAIN, .99995):
            neighbors[i].append((-similarity, pos))
        dist, idx = tree.query(unit(q), k=NEAREST+1, distance_upper_bound=.01, workers=1)
        for i, k in zip(*np.nonzero(np.isfinite(dist))):
            # Negative positions distinguish the supplemental index.
            neighbors[int(i)].append((float(dist[i,k]**2/2-1), -1-int(idx[i,k])))
        for i, choices in neighbors.items():
            scope["excess_neighbors"] += max(0,len(choices)-NEAREST)
            for _, pos in sorted(choices)[:NEAREST]:
                scope["candidates"] += 1
                if pos < 0:
                    j, off = divmod(-pos-1, 256)
                    kind, seed, values = streams[j]
                    ref = kind, seed, off, values
                else:
                    ref = bank.identify(pos)
                lead = validate(*proposals[first+i], *ref)
                if lead:
                    leads.append(lead)
                else:
                    scope["rejected"] += 1
        if len(leads) >= 4*LIMIT:
            scope["truncated"] = True
            break
    unique = consolidate(leads)
    scope["overlapping"] = len(leads)-len(unique)
    scope["records_omitted"] = max(0,len(unique)-LIMIT)
    return unique[:LIMIT], scope
