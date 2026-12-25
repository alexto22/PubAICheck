"""Screen adjacent integer batches stored in reverse batch order, preserving row order.

A prefix lookup only nominates. Require a common affine fit with every cell
inside its rounding interval, plus the existing checks on both disjoint parts.
"""
from functools import lru_cache
import numpy as np
from scipy.spatial import cKDTree
from field_index import get_bank, rmat
from field_quantize import check
from field_series import corr

MIN, MAX, WINDOWS, FITS = 24, 128, 24000, 32
MODELS = ('R.rnorm', 'numpy.RandomState.normal', 'numpy.default_rng.normal')

def unit(x):
    x = x - x.mean(axis=1, keepdims=True)
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-30)

@lru_cache(maxsize=1)
def prefixes():
    bank = get_bank()
    parts, labels = [], []
    for b in bank.refs:
        if b['model'] not in MODELS:
            continue
        start, n = b['start'], b['length']
        rows = bank.values[start:start+n*len(b['keys'])].reshape(-1, n)
        keep = [i for i,k in enumerate(b['keys']) if k < 1024 or b['tier']=='core']
        parts.append(rows[keep,:MIN])
        labels.extend((b['model'], int(b['keys'][i])) for i in keep)
    return cKDTree(unit(np.vstack(parts))), labels

def replay(model, seed):
    if model == 'R.rnorm':
        return rmat([seed], 2*MAX)[0,1]
    rng = (np.random.RandomState(seed) if model == MODELS[1]
           else np.random.default_rng(seed))
    return rng.normal(size=2*MAX)

def verify(span, split, model, seed, stream):
    y = np.asarray(span.y, float)
    # Determine both boundaries without fitting independent scales per group.
    for n in range(min(MAX, len(y)-split), MIN-1, -1):
        first = y[split:split+n]
        if corr(stream[:n], first) < .997:
            continue
        if not check(first, stream[:n], model, seed, 0):
            continue
        for m in range(min(MAX, split), MIN-1, -1):
            second = y[split-m:split]
            if corr(stream[n:n+m], second) < .997:
                continue
            if not check(second, stream[n:n+m], model, seed, n):
                continue
            both = np.r_[first,second]
            fit = check(both,stream[:n+m],model,seed,0)
            if not fit or fit['decimal_places'] != 0 or fit['tolerance'] > .500001:
                continue
            a,b = fit['intercept'],fit['scale']
            if not np.array_equal(np.rint(a+b*stream[:n+m]),both):
                continue
            out = []
            for pos, length, off, partner in ((split,n,0,(split-m,m)),(split-m,m,n,(split,n))):
                x = stream[off:off+length]
                obs = y[pos:pos+length]
                out.append(dict(fit, **span.ref(pos,length), offset=off, n=length,
                    matched=length, r=corr(x,obs), shifted_r=corr(obs,np.roll(x,1)),
                    residual_max=float(max(abs(obs-a-b*x))), partner=span.ref(*partner)['cells'],
                    method='Adjacent batches in reverse batch order, one common rounded fit'))
            return out
    return []

def search(seq):
    info = dict(windows=0, fits=0, window_cap=WINDOWS, fit_cap=FITS, limited=False)
    out = []
    for span in seq:
        if len(span.y) < 2*MIN:
            continue
        y = np.asarray(span.y,float)
        windows = np.lib.stride_tricks.sliding_window_view(y[MIN:],MIN)
        valid = np.isfinite(y) & (y == np.rint(y))
        idx = np.flatnonzero(np.lib.stride_tricks.sliding_window_view(valid,MIN)[MIN:].all(1))
        if len(idx):
            idx = idx[np.ptp(windows[idx],axis=1) >= 20]
        if len(idx) > WINDOWS-info['windows']:
            info['limited'] = True
            idx = idx[:WINDOWS-info['windows']]
        if len(idx):
            tree, labels = prefixes()
            info['windows'] += len(idx)
            dist, hits = tree.query(unit(windows[idx]),distance_upper_bound=np.sqrt(.006))
            for i in np.flatnonzero(np.isfinite(dist)):
                if info['fits'] >= FITS:
                    info['limited'] = True
                    return out, info
                info['fits'] += 1
                model, seed = labels[hits[i]]
                out.extend(verify(span, int(idx[i])+MIN, model, seed, replay(model,seed)))
        if info['limited']:
            break
    return out, info
