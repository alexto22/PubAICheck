"""Opt-in fixed-grid leads. No decision or probability follows from a match."""
import argparse
import json
import re
from decimal import Decimal
from pathlib import Path

import numpy as np

from long_search import DEFAULT
from sweep import pinned
from sweep_inputs import gather
from read_series import sha
from verify import seal

GRID = [(kind, seed) for kind in ("normal", "uniform") for seed in DEFAULT + [5489]]
LIMIT = 36000  # existing sweep anchor budget


def reference(kind, seed, n):
    return getattr(np.random.RandomState(seed), kind)(size=n)


def unit(x):
    # Center differences before fitting so a large origin does not swamp variance.
    d = x - x[..., :1]
    d = d - d.mean(axis=-1, keepdims=True)
    norm = np.linalg.norm(d, axis=-1, keepdims=True)
    return d / np.where(norm == 0, 1, norm)


def fit(y, z):
    d = y - y[0]
    dz = z - z.mean()
    slope = float(dz @ d / (dz @ dz))
    origin = float(y[0] + d.mean() - slope * z.mean())
    return dict(intercept=origin, slope=slope,
                max_error=float(np.max(abs(y - (origin + slope*z)))),
                correlation=float(unit(y) @ unit(z)))


def feasible(y, z):
    """Intersect slope intervals implied by every pair of rounding bins.

    Use centered values to avoid losing the small component when adding a
    large intercept. A feasible line is not evidence of unique coefficients.
    """
    base = y[0]
    if np.array_equal(y, z):
        return dict(intercept=0., slope=1., max_error=0., correlation=1., exact=True)
    delta = y - base
    ulp = np.abs(np.spacing(y))
    places = max(-Decimal(str(float(t))).as_tuple().exponent for t in y)
    step = 10.0 ** -places
    # Excel numeric export can round individual values to 16 significant
    # digits. At a power boundary use the wider adjacent bin, disclose it.
    sig = 10. ** (np.floor(np.log10(np.maximum(abs(y),1e-250))) - 15)
    width = np.maximum(step, sig) / 2 + ulp
    low, high = delta-width, delta+width
    i,j = np.where(z[:,None] > z)
    dz = z[i]-z[j]
    lo = float(np.max((low[i]-high[j])/dz))
    hi = float(np.min((high[i]-low[j])/dz))
    if lo > hi:
        return None
    slope = (lo+hi)/2
    center = float((max(low-slope*z)+min(high-slope*z))/2)
    residual = abs(delta - (center + slope*z))
    if not np.all(residual <= width):
        return None
    return dict(base=float(base), centered_intercept=center, slope=slope,
                slope_bounds=[lo,hi], max_error=float(max(residual)),
                decimal_step=step, max_bin_radius=float(max(width)),
                correlation=float(unit(y) @ unit(z)))


def search(blocks, rng=None):
    hits = []
    banks = {}
    scope = dict(windows=0, comparisons=0, omitted=0, unsupported=0, low_resolution=0)
    for b in blocks:
        top, left, bottom, right = b.bounds
        h, w = bottom-top+1, right-left+1
        x = np.asarray(b.values, dtype=float)
        matrix = min(h,w) > 1
        if matrix:
            if h < 12 or b.order != "row-major":
                scope["unsupported"] += 1
                continue
            y = x.reshape(h,w)
            if rng is not None:
                y = y[rng.permutation(h)]
            windows = [(0, len(x), order) for order in ("C","F")]
        else:
            if not 12 <= len(x) <= 64:
                scope["unsupported"] += 1
                continue
            if rng is not None:
                x = rng.permutation(x)
            windows = [(0,len(x),"ordered")]
            if b.gap is None:
                windows += [(i,n,"sorted") for n in sorted({16,24,32,48,64,len(x)},reverse=True)
                            for i in range(len(x)-n+1)]
        for i,n,mode in windows:
            if scope["windows"] >= LIMIT:
                scope["omitted"] += 1
                continue
            scope["windows"] += 1
            if len(banks) >= 16 and n not in banks:
                banks.clear()
            if n not in banks:
                banks[n] = np.array([reference(k,s,n) for k,s in GRID])
            bank = banks[n]
            if matrix:
                obs = y.T
                refs = bank.reshape(len(GRID),h,w).transpose(0,2,1) if mode=="C" else bank.reshape(len(GRID),w,h)
            else:
                obs = x[None,i:i+n]
                refs = bank[:,None,:]
            if any(len(np.unique(v)) < 8 for v in obs):
                scope["low_resolution"] += 1
                continue
            if mode=="sorted":
                obs = np.sort(obs)
                refs = np.sort(refs)
            scores = (unit(refs)*unit(obs)).sum(axis=-1)
            scope["comparisons"] += len(GRID)
            # For a short ordered series with a large origin, test the
            # rounding intervals directly even if quantization erases correlation.
            extreme = mode=="ordered" and np.ptp(obs) <= 1e-10*np.max(abs(obs))
            # Use the existing filtered-profile correlation floor as a nomination
            # gate only. Short runs must also fit every rounding interval.
            for j in (range(len(GRID)) if extreme else np.flatnonzero(np.min(abs(scores),axis=1) >= .9995)):
                models = [(fit if matrix else feasible)(a,z) for a,z in zip(obs,refs[j])]
                if any(m is None for m in models):
                    continue
                kind,seed = GRID[j]
                def control(stream):
                    if matrix:
                        z = stream.reshape(h,w,order=mode).T
                    else:
                        z = stream[None,:]
                    if mode=="sorted":
                        z = np.sort(z)
                    return float(np.min(abs((unit(obs)*unit(z)).sum(axis=-1))))
                shift = control(reference(kind,seed,n+1)[1:])
                neighbor = control(reference(kind,seed+1,n))
                addresses = [b.address_at(t + int(b.gap is not None and t>=b.gap))
                             for t in range(i,i+n)]
                if mode=="sorted" and any(
                        r["source"]==b.source and r["sheet"]==b.sheet and r["seed"]==seed
                        and r["generator"]=="numpy.RandomState."+kind
                        and set(addresses)<=set(r["cells"]) for r in hits):
                    continue
                if mode=="sorted":
                    addresses = [addresses[t] for t in np.argsort(x[i:i+n],kind="stable")]
                context = bool(re.search(r"jitter|display only|simulation",b.heading,re.I))
                record = dict(b.reference(), first=b.address_at(i), last=b.address_at(i+n-1+int(b.gap is not None)), traversal=mode, generator="numpy.RandomState."+kind,
                              seed=seed, draw_offset=0, n=n, models=models,
                              cells=addresses, skipped=b.address_at(b.gap) if b.gap is not None else None,
                              shifted=shift, adjacent_seed=neighbor, context=context,
                              review="context" if context else "ambiguous" if max(shift,neighbor)>=.9995
                              else "fit only; check precision, labels and expected independence")
                if matrix and mode=="F":
                    record["cells"] = np.asarray(addresses).reshape(h,w).T.ravel().tolist()
                hits.append(record)
                if len(hits)>=200:
                    scope["truncated"] = True
                    return hits,scope
    return hits,scope


def compute(scan, trials=0):
    audit, source = pinned(scan)
    blocks, coverage = gather(audit, interruptions=True)
    hits, scope = search(blocks)
    # Permute each extracted series or whole matrix rows. This preserves ties
    # and column scales but breaks ordering. Overlapping ranges are dependent.
    rng = np.random.default_rng(0)
    null = []
    for _ in range(trials):
        r,c = search(blocks,rng)
        null.append(dict(hits=len(r),scope=c))
    for name,digest in source["inputs"].items():
        if sha(Path(name)) != digest:
            raise ValueError("Input changed during search")
    return dict(version="0.6 pilot", source=source, coverage=coverage, scope=scope,
                grid=list(map(list,GRID)), records=hits, shuffled_packets=null,
                limits="Draw zero only. All observations fitted. No held-out confirmation. "
                "Shuffles cover this pass only and preserve sorted whole-series matches. "
                "Do not interpret as a false positive probability or infer intent.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scan",type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--trials",type=int,default=0)
    a=p.parse_args()
    if a.trials<0 or a.out.exists() or a.scan.resolve() in a.out.resolve().parents:
        p.error("Choose a fresh sibling output and nonnegative trials")
    doc=compute(a.scan,a.trials)
    if any(Path(f).parent in a.out.resolve().parents for f in doc["source"]["inputs"]):
        p.error("Keep results outside reader folders")
    a.out.mkdir(parents=True)
    (a.out/"extensions.json").write_text(json.dumps(doc,allow_nan=False,indent=2),encoding="utf8")
    seal(a.out)
    print(len(doc["records"]),doc["scope"])
