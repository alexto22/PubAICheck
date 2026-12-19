"""Bounded approximate nominations. A fitted lead never changes exact evidence."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import re

import numpy as np
from scipy.spatial import cKDTree

from extensions import GRID, reference, unit
from read_series import sha
from sweep import pinned
from sweep_inputs import gather
from verify import seal

ANCHOR = 8
OFFSETS = 512
WINDOWS = 36000
PROPOSALS = 1000
# The 12+ point correlation gate from the pinned PubBug comparison.
R = .999
RADIUS = np.sqrt(2*(1-R))


@lru_cache(maxsize=1)
def bank():
    streams = np.array([reference(k, s, OFFSETS+ANCHOR+256) for k,s in GRID])
    rows = np.lib.stride_tricks.sliding_window_view(streams, ANCHOR, axis=1)
    index = unit(rows[:, :OFFSETS+1]).reshape(-1, ANCHOR)
    return streams, cKDTree(index)


def robust(y, z):
    i,j = np.triu_indices(len(y),1)
    slope = float(np.median((y[i]-y[j])/(z[i]-z[j])))
    return float(np.median(y-slope*z)), slope


def trial(b, i, idx, offset, stream):
    x = np.asarray(b.values, float)
    y = x[i:i+ANCHOR]
    z = stream[offset:offset+ANCHOR]
    intercept, slope = robust(y,z)
    if not slope or not np.isfinite(intercept+slope):
        return
    # Freeze coefficients before looking outside the anchor. Permit one
    # isolated exception at a time, and never impute an unobserved cell.
    lo,hi = max(0,i-offset,i-128),min(len(x),i+128)
    draws = np.arange(lo,hi)+offset-i
    pred = intercept+slope*stream[draws]
    tol = float(abs(slope)*RADIUS)
    agree = abs(x[lo:hi]-pred)<=tol
    if not all(agree[i-lo:i-lo+ANCHOR]):
        return
    left,right = i-lo,i-lo+ANCHOR
    for direction in (-1,1):
        j = left-1 if direction<0 else right
        while 0<=j<len(agree):
            if not agree[j] and not (0<=j+direction<len(agree) and agree[j+direction]):
                break
            if direction<0:
                left=j
            else:
                right=j+1
            j+=direction
    pos = np.arange(lo+left,lo+right)
    keep = agree[left:right]
    if keep.sum()<12 or keep.mean()<.8 or len(np.unique(x[pos[keep]]))<8:
        return
    draw = draws[left:right]
    held = (pos<i)|(pos>=i+ANCHOR)
    kind,seed = GRID[idx]
    values = x[pos]
    predicted = pred[left:right]
    def support(u):
        return int(np.sum(abs(values-(intercept+slope*u))<=tol))
    shift = support(stream[draw+1])
    neighbor = support(reference(kind,seed+1,int(draw[-1])+1)[draw])
    addr = lambda t:b.address_at(int(t)+int(b.gap is not None and t>=b.gap))
    cells = [addr(t) for t in pos]
    context = bool(re.search(r"jitter|simulat|display only|generated control|synthetic",b.heading,re.I))
    return dict(b.reference(), grade="approximate only", context=context,
                generator="numpy.RandomState."+kind, seed=seed,
                draw_offset=int(draw[0]), n=len(pos), matched=int(keep.sum()),
                cells=cells, anchor=[addr(i),addr(i+ANCHOR-1)],
                blank=b.address_at(b.gap) if b.gap is not None and pos[0]<b.gap<=pos[-1] else None,
                nonfit_n=int(held.sum()), nonfit_matched=int((held & keep).sum()),
                exceptions=[c for c,m in zip(cells,keep) if not m],
                intercept=intercept, slope=slope, absolute_tolerance=tol,
                observed=values.tolist(), predicted=predicted.tolist(),
                residuals=(values-predicted).tolist(), shift_matches=shift,
                next_seed_matches=neighbor, control_warning=max(shift,neighbor)>=int(keep.sum()))


def search(blocks):
    streams,tree=bank()
    scope=dict(windows=0,proposals=0,failed=0,omitted_windows=0,omitted_proposals=0,
               excluded_blocks=0,reference_windows=len(GRID)*(OFFSETS+1),
               omitted_records=0,overlaps=0)
    records=[]
    for b in blocks:
        t,l,u,r=b.bounds
        n=len(b.values)
        if (t!=u and l!=r) or n<12:
            scope["excluded_blocks"]+=1
            continue
        count=min(n-ANCHOR+1,WINDOWS-scope["windows"])
        scope["omitted_windows"]+=n-ANCHOR+1-count
        if not count:
            continue
        scope["windows"]+=count
        windows=np.lib.stride_tricks.sliding_window_view(np.asarray(b.values,float),ANCHOR)[:count]
        groups=tree.query_ball_point(unit(windows),RADIUS,return_sorted=True)
        seen=set()
        for i,indices in enumerate(groups):
            for k in indices:
                idx,off=divmod(k,OFFSETS+1)
                key=(idx,off-i)
                if key in seen:
                    scope["overlaps"]+=1
                    continue
                if scope["proposals"]>=PROPOSALS:
                    scope["omitted_proposals"]+=1
                    continue
                scope["proposals"]+=1
                result=trial(b,i,idx,off,streams[idx])
                if not result:
                    scope["failed"]+=1
                    continue
                seen.add(key)
                if len(records)<200:
                    records.append(result)
                else:
                    scope["omitted_records"]+=1
    scope["comparisons"]=scope["windows"]*scope["reference_windows"]
    return records,scope


def compute(scan):
    audit,source=pinned(scan)
    blocks,coverage=gather(audit,interruptions=True)
    records,scope=search(blocks)
    for name,digest in source["inputs"].items():
        if sha(Path(name))!=digest:
            raise ValueError("Source changed during retrieval")
    return dict(source=source,grid=list(map(list,GRID)),coverage=coverage,scope=scope,
                records=records, limits="Positive slopes only. Other windows can nominate "
                "a relationship. Nonfit positions are internal checks, not independent replication.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scan",type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    if a.out.exists() or a.scan.resolve() in a.out.resolve().parents:
        p.error("Use a new sibling directory")
    doc=compute(a.scan)
    if any(Path(f).parent in a.out.resolve().parents for f in doc["source"]["inputs"]):
        p.error("Keep outputs outside reader folders")
    a.out.mkdir(parents=True)
    (a.out/"approximate.json").write_text(json.dumps(doc,allow_nan=False),encoding="utf8")
    seal(a.out)
    print(len(doc["records"]),doc["scope"])
