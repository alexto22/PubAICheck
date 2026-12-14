"""Sparse feature-profile matching. Require the same ordered feature IDs."""

import gzip
import hashlib
from collections import defaultdict

import numpy as np
from scipy.io import mminfo, mmread


def companion(path, base):
    for tail in (".tsv", ".tsv.gz"):
        candidate = path.parent / (base + tail)
        if candidate.exists():
            return candidate
    raise ValueError("missing " + base + ".tsv[.gz]")


def lines(path):
    op = gzip.open if path.name.endswith(".gz") else open
    with op(path, "rt") as f:
        for s in f:
            yield s.rstrip("\r\n").split("\t")[0]


def run(a, p, name):
    F = companion(p, "features")
    B = companion(p, "barcodes")
    if any(str(t) not in a.selected for t in (F, B)):
        raise ValueError("specify matrix and both companion files as inputs")
    n, m, nnz, form, field, sym = mminfo(str(p))
    if (
        nnz > 10000000
        or m > 200000
        or n > 300000
        or form != "coordinate"
        or sym != "general"
        or field != "integer"
    ):
        raise ValueError("requires bounded general integer coordinate matrix")
    genes = list(lines(F))
    bc = list(lines(B))
    if len(genes) != n or len(bc) != m or len(set(genes)) != n or len(set(bc)) != m:
        raise ValueError("ambiguous feature or barcode dimensions")
    key = hashlib.sha256("\n".join(genes).encode()).hexdigest()
    x = mmread(str(p)).tocsc()
    x.sum_duplicates()
    x.eliminate_zeros()
    x.sort_indices()
    if x.data.min(initial=0) < 0:
        raise ValueError("negative counts")
    current = defaultdict(list)
    for j in np.flatnonzero(np.diff(x.indptr) >= 50):
        s = slice(x.indptr[j], x.indptr[j + 1])
        signature = hashlib.sha256(
            x.indices[s].astype("<i8").tobytes() + x.data[s].astype("<i8").tobytes()
        ).digest()
        current[signature].append(int(j) + 1)
    a.meta[name].update(
        features=n,
        barcodes=m,
        eligible=sum(map(len, current.values())),
        ordered_features_sha256=key,
    )
    same = [v for v in current.values() if len(v) > 1]
    if same:
        a.hit(
            "repeated count profiles",
            [name],
            dict(patterns=len(same), example_columns=same[:8]),
        )
    for label, other, old in a.matrices:
        if key != other:
            a.skip("sparse pair", [label, name], "different feature order or set")
            continue
        a.cover["sparse pairs"] += 1
        shared = sorted(current.keys() & old.keys())
        if shared:
            a.hit(
                "shared count profiles",
                [label, name],
                dict(
                    distinct_profiles=len(shared),
                    example_columns=[[old[k], current[k]] for k in shared[:8]],
                ),
            )
    a.matrices.append((name, key, current))
