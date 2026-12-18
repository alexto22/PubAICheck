"""A bounded first-window check of common integer and calendar initializers. Local only."""

from datetime import date, timedelta
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import random
import shutil
import subprocess
import tempfile
import numpy as np


@lru_cache(maxsize=1)
def expanded():
    d = date(1990, 1, 1)
    dates = []
    while d < date(2027, 1, 1):
        dates.append(d.year * 10000 + d.month * 100 + d.day)
        d += timedelta(days=1)
    extra = [10**k for k in range(3, 8)] + [
        int("1" * k) * j for k in range(4, 9) for j in range(1, 10)
    ]
    extra += [int("123456789"[:k]) for k in range(4, 10)] + [
        int("123456789"[:k][::-1]) for k in range(4, 10)
    ]
    extra += [
        1234567890,
        314159,
        3141592,
        271828,
        987654321,
        65535,
        65536,
        2147483647,
        1337,
        4242,
        8675309,
    ]
    return tuple(dict.fromkeys([*range(1024), *range(1950, 2031), *extra, *dates]))


def label(seeds):
    return sha256(np.asarray(seeds, "<u4").tobytes()).hexdigest()


def grid(args, decoy=None):
    blocked = set(args.seeds)
    planned = (
        [s for s in expanded() if s not in blocked and s != 5489]
        if getattr(args, "standard_grid", False)
        else []
    )
    if decoy is None:
        return list(args.seeds), planned, 5489
    # Disjoint high-integer ranges for each deterministic control, excluding the active grid.
    omit = set(args.seeds) | set(expanded()) | {5489}
    start = 101000000 + decoy * 110000000
    g = random.Random(87935 + decoy)

    def take():
        while True:
            k = g.randrange(start, start + 100000000)
            if k not in omit:
                omit.add(k)
                return k

    return [take() for _ in args.seeds], [take() for _ in planned], take()


def templates(keys, n, report):
    """Small, batched nominations. A separate native call regenerates every selected stream."""
    rs = np.random.RandomState(1)
    block = np.empty((len(keys), n))
    for engine in ["numpy.RandomState", "numpy.default_rng"]:
        for kind in ["normal", "uniform"]:
            for j, key in enumerate(keys):
                if engine.endswith("RandomState"):
                    rs.seed(key)
                    rng = rs
                else:
                    rng = np.random.default_rng(key)
                block[j] = getattr(rng, kind)(size=n)
            yield engine + "." + kind, block
    for j, key in enumerate(keys):
        rng = random.Random(key)
        block[j] = [rng.random() for _ in range(n)]
    yield "python.Random.random", block
    report["r_status"] = "Rscript unavailable"
    if not shutil.which("Rscript"):
        return
    # The subprocess receives integers and paths for synthetic sequences only.
    with tempfile.TemporaryDirectory() as d:
        a = Path(d) / "seeds.txt"
        b = Path(d) / "anchors"
        a.write_text("\n".join(map(str, keys)) + "\n")
        try:
            result = subprocess.run(
                [
                    "Rscript",
                    "--vanilla",
                    Path(__file__).with_name("seed_index.R"),
                    a,
                    b,
                    str(n),
                ],
                text=True,
                capture_output=True,
                timeout=40,
                check=True,
            )
            streams = np.fromfile(b, dtype="<f8").reshape(len(keys), 2, n)
            report["r_status"] = result.stdout.strip()
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            report["r_status"] = "Incomplete R anchor pass. " + type(exc).__name__
            return
        for i, name in enumerate(["R.runif", "R.rnorm"]):
            yield name, streams[:, i, :]
