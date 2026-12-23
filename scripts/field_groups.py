"""Look for linked short groups and shared affine tails without changing raw spans.

Inspired by Audit Science's grouped replay and replicate checks. Local rules
use separate training cells, actual draw positions and explicit limits.
"""
from collections import defaultdict
from dataclasses import replace
from functools import lru_cache
from itertools import chain
import random

import numpy as np
from scipy.spatial import cKDTree

from field_index import COMMON
from field_prefix import Block, blocks, fit, unit
from field_series import corr

MAX_SPANS = 2400
MAX_FITS = 12000
MAX_RESULTS = 120


def columns(seq, short):
    return [s for s in chain(seq, short) if s.axis == "column" and 5 <= len(s.y) <= 16]


def header_options(spans):
    """A numeric row across three adjacent columns may be a time axis."""
    grouped = defaultdict(dict)
    for s in spans:
        grouped[s.path, s.sheet, s.start, len(s.y)][s.line] = s
    possible = set()
    for group in grouped.values():
        for j in group:
            if j+1 not in group or j+2 not in group:
                continue
            triple = [group[j+i] for i in range(3)]
            a, b, c = [float(t.y[0]) for t in triple]
            if a < b < c or a > b > c:
                possible.update(map(id, triple))
    for s in spans:
        if len(s.y) <= 15:
            yield s, None
        if id(s) in possible and len(s.y) >= 6:
            yield replace(s, start=s.start+1, y=s.y[1:]), s.ref(0, 1)["cells"]


@lru_cache(maxsize=1)
def references():
    """Index common seeds only. Four values nominate, later cells verify."""
    refs = [b for b in blocks() if b.depth > 1]
    python = []
    for seed in COMMON:
        rng = random.Random(seed)
        python.append([rng.random() for _ in range(256)])
    refs.append(Block("python.Random.random", COMMON, np.asarray(python), 256))
    # Sequential starts include room for a group followed by a 64-draw gap.
    layouts = [(i, 1) for i in range(144)]
    layouts.extend((phase, step) for step in range(2, 13) for phase in range(step))
    addresses = np.array([off + np.arange(4)*stride for off, stride in layouts])
    rows, keys = [], []
    for block in refs:
        rows.append(block.values[:, addresses].reshape(-1, 4))
        keys.extend((block, i, off, stride) for i in range(len(block.seeds))
                    for off, stride in layouts)
    return cKDTree(unit(np.vstack(rows))), keys


def replay(s, header, block, row, offset, stride):
    n = len(s.y)
    z = block.values[row, offset:offset+stride*n:stride]
    if len(z) != n:
        return
    params = fit(z[:4], s.y[:4])
    if params is None:
        return
    a, b, tol, places = params
    error = np.abs(s.y - (a + b*z))
    ok = error <= tol
    if places is not None:
        ok &= np.abs(s.y - s.y.round(places)) <= 8*np.abs(np.spacing(s.y))
    bad = np.flatnonzero(~ok)
    if not ok[:4].all() or len(bad) > int(n >= 12):
        return
    return dict(**s.ref(), n=n, model=block.model, seed=int(block.seeds[row]),
                offset=offset, stride=stride, intercept=a, scale=b, tolerance=tol,
                decimal_places=places, possible_header=header,
                training_cells=s.ref(0, 4)["cells"], training=4,
                withheld_cells=s.ref(4, n-4)["cells"], withheld=n-4,
                withheld_matched=int(ok[4:].sum()), matched=int(ok.sum()),
                exceptions=bad.tolist(), exception_cells=[s.ref(int(i), 1)["cells"] for i in bad],
                residual_max=float(error.max()), grade="linked group replay",
                method="First four cells fit the scale. Check remaining cells and the neighboring group separately.")


def layout(a, b):
    if a["stride"] != b["stride"]:
        return
    if a["seed"] != b["seed"]:
        if (a["stride"] == 1 and a["offset"] == b["offset"] == 0
                and b["seed"] == a["seed"]+1):
            return "incremented seed"
        return
    if a["stride"] > 1:
        if b["offset"] == a["offset"]+1 and a["n"] == b["n"]:
            return "interleaved"
    elif 0 <= b["offset"] - a["offset"] - a["n"] <= 64:
        return "sequential"


def short_chain(by_column, key, a, x):
    """Require a contiguous, fixed-size layout for groups of just five or six."""
    path,sheet,start,line,model = key
    n = a["n"]
    if n not in (5,6):
        return
    count = 6 if n == 5 else 3
    chain = [(a,x)]
    for j in range(1,count):
        candidates = by_column.get((path,sheet,start,line+j,model), ())
        for b,y in candidates:
            if (b["n"]==n and b["seed"]==a["seed"] and b["stride"]==a["stride"]
                    and b["offset"]==a["offset"]+j*(n if a["stride"]==1 else 1)
                    and all(abs(corr(z,y))<.9999 for _,z in chain)):
                chain.append((b,y))
                break
        else:
            return
    return [r for r,_ in chain]


def search(seq, short=()):
    spans = columns(seq, short)
    scope = dict(eligible=len(spans), omitted_spans=max(0, len(spans)-MAX_SPANS),
                 span_limit=MAX_SPANS, fit_limit=MAX_FITS, fits=0, header_options=0,
                 omitted_neighbors=0, fit_limit_reached=False, records_omitted=0,
                 common_seeds=len(COMMON), models=[], candidates=0)
    if len(spans) < 2:
        return [], scope
    options = [(s,h) for s,h in header_options(spans[:MAX_SPANS])
               if len(set(s.y[:4])) == 4 and np.any(np.diff(s.y)<0) and np.any(np.diff(s.y)>0)]
    scope["header_options"] = sum(h is not None for _,h in options)
    if len(options) < 2:
        return [], scope
    tree, keys = references()
    scope["models"] = sorted({k[0].model for k in keys})
    queries = unit(np.stack([s.y[:4] for s,h in options]))
    _, neighbors = tree.query(queries, k=9, distance_upper_bound=.002, workers=1)
    by_column = defaultdict(list)
    for (s,h), indices in zip(options, neighbors):
        scope["omitted_neighbors"] += int(indices[-1] != tree.n)
        for index in indices[:8]:
            if index == tree.n:
                break
            if scope["fits"] == MAX_FITS:
                scope["fit_limit_reached"] = True
                break
            scope["fits"] += 1
            item = replay(s,h,*keys[index])
            if item:
                scope["candidates"] += 1
                by_column[s.path,s.sheet,s.start,s.line,item["model"]].append((item, s.y))
    output = {}
    def link(a,b,kind):
        for item, other in ((a,b),(b,a)):
            key = tuple(item[k] for k in ("source","sheet","cells","model","seed","offset","stride"))
            entry = output.setdefault(key,dict(item, linked_groups=[]))
            partner = dict(layout=kind, **{
                k:other[k] for k in ("cells","seed","offset","stride","matched","n")})
            if kind=="sequential":
                partner["gap"] = b["offset"]-a["offset"]-a["n"]
            if partner not in entry["linked_groups"]:
                entry["linked_groups"].append(partner)

    for column, left in by_column.items():
        path,sheet,start,line,model = column
        for a,x in left:
            chain = short_chain(by_column,column,a,x)
            if chain:
                for u,v in zip(chain,chain[1:]):
                    link(u,v,layout(u,v))
            for b,y in by_column.get((path,sheet,start,line+1,model), ()):
                kind = layout(a,b)
                if not kind or a["withheld_matched"] + b["withheld_matched"] < 6:
                    continue
                n = min(len(x),len(y))
                if abs(corr(x[:n],y[:n])) >= .9999 or (a["exceptions"] and b["exceptions"]):
                    continue
                link(a,b,kind)
    # A monotone first row can itself be genuine data. Collapse only if the
    # same cells replay the same draws through the end of the full range.
    def endpoint(r):
        return (r["source"], r["sheet"], r["cells"].split(":")[-1], r["model"],
                r["seed"], r["stride"], r["offset"]+r["stride"]*r["n"])

    full = {endpoint(r):r for r in output.values() if not r["possible_header"]}
    retained = []
    for r in output.values():
        parent = full.get(endpoint(r)) if r["possible_header"] else None
        if parent and parent["n"] == r["n"]+1:
            parent.setdefault("alternative_boundaries", []).append(r)
        else:
            retained.append(r)
    scope["alternative_boundaries"] = len(output)-len(retained)
    scope["records_omitted"] = max(0,len(retained)-MAX_RESULTS)
    return retained[:MAX_RESULTS], scope


def shared_tails(seq):
    """One relationship, no generator attribution. Require three different columns."""
    groups = defaultdict(list)
    seen = 0
    omitted = 0
    for s in seq:
        if s.axis != "column" or not 8 <= len(s.y) <= 96:
            continue
        if seen >= 12000:
            omitted += 1
            continue
        seen += 1
        tail = s.y[-7:]
        if len(set(tail)) != 7 or not (np.any(np.diff(tail)<0) and np.any(np.diff(tail)>0)):
            continue
        # Group by order, then require numerical agreement to high precision.
        spread = np.ptp(tail)
        if not np.isfinite(spread) or spread <= 1000*np.max(abs(np.spacing(tail))):
            continue
        key = (s.path,s.sheet,s.start,len(s.y),tuple(np.argsort(tail)),
               tuple(((tail-tail.min())/spread).round(5)))
        groups[key].append(s)
    result = []
    for group in groups.values():
        if len(group) < 3:
            continue
        base = group[0]
        x = base.y[-7:]
        spread = np.ptp(x)
        matches = []
        scales = {1.0}
        for s in group[1:]:
            y = s.y[-7:]
            if np.ptp(y) <= 1000*np.max(abs(np.spacing(y))):
                continue
            scale = float(np.ptp(y)/spread)
            intercept = float(y.min()-scale*x.min())
            residual = float(np.max(abs(y-(scale*x+intercept)))/np.ptp(y))
            if (not np.isfinite([residual,scale,intercept]).all() or residual > 1e-8
                    or round(scale,6) in scales or
                    np.max(abs(s.y[:-7]-(scale*base.y[:-7]+intercept))) <= .001*np.ptp(y)):
                continue
            scales.add(round(scale,6))
            matches.append(dict(cells=s.ref(len(s.y)-7,7)["cells"],scale=scale,
                                intercept=intercept,relative_error=residual))
        if len(matches) >= 2:
            result.append(dict(source=base.path,sheet=base.sheet,first=base.ref(len(base.y)-7,7)["cells"],
                               second=matches[0]["cells"],support=7,compared=7,related=matches,
                               mode="shared affine tail across columns",
                               caution="Inspect normalization, calibration and derived values. Shared shape alone cannot identify a generator."))
    return result[:48], dict(columns=seen, omitted_columns=omitted, omitted_groups=max(0,len(result)-48))


def worklist(result):
    from workbench import HEAD, e, short, table

    groups, tails = [], []
    for i, row in enumerate(result["records"]):
        items = [row] if row.get("linked_groups") else []
        for r in items + row.get("group_checks", []):
            partners = ", ".join(f'{p["cells"]} ({p["layout"]}, seed {p["seed"]})'
                                 for p in r["linked_groups"])
            checks = [f'Fit {r["training_cells"]}', f'checked {r["withheld_cells"]} ({r["withheld_matched"]}/{r["withheld"]})']
            if r["possible_header"]:
                checks.append("excluded possible header "+r["possible_header"])
            if r["exception_cells"]:
                checks.append("exceptions "+", ".join(r["exception_cells"]))
            if r.get("alternative_boundaries"):
                checks.append("alternate start in full record")
            groups.append((f'{short(r["source"])} · {r["sheet"]} {r["cells"]} [records/{i}]',
                           f'{r["model"]} · seed {r["seed"]} · offset {r["offset"]} · stride {r["stride"]}',
                           ", ".join(checks), partners))
    for i, r in enumerate(result["series_checks"]["review"]):
        if r.get("mode") == "shared affine tail across columns":
            tails.append((f'{short(r["source"])} · {r["sheet"]} [review/{i}]', r["first"],
                          ", ".join(f'{p["cells"]} (×{p["scale"]:.6g} {p["intercept"]:+.6g})'
                                    for p in r["related"])))
    limits = [key.replace("_"," ") for name in ("linked_groups","shared_tails")
              for key,value in result["scope"][name].items()
              if value and ("omitted" in key or key=="fit_limit_reached")]
    return (HEAD + '<nav>PubAICheck · Linked groups <a href="fields.json">Full field record</a>'
            ' <a href="streams.html">Embedded streams</a></nav>'
            + f'<h1>Linked ranges ({len(groups)}) and shared patterns ({len(tails)})</h1>'
            '<p>Review linked ranges together. Check the proposed header, declared simulations and '
            'how the values were used. The first four values fit each range. Offsets start at zero.</p>'
            + ('<p>Partial search · '+e(", ".join(limits))+'. See scope in the full record.</p>' if limits else '')
            + (table(["Source", "Generator", "Cell checks", "Linked range"],
                     groups) if groups else "")
            + '<h2>Shared patterns in the final seven cells</h2>'
            '<p>Check normalization, calibration and formulas. A shared shape alone cannot identify a generator.</p>'
            + (table(["Source","Reference","Related ranges and fitted transformations"], tails)
               if tails else '<p>No qualifying pattern found in the screened ranges.</p>')
            + '</body></html>')
