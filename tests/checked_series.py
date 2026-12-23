"""Independent generator fixtures, held observations and negative review cases."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile

import numpy as np

S = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(S))
from evidence_levels import ALL, PART, ORDER, PROFILE, FIT, UNKNOWN, UNCLEAR, classify
from field_read import Range
from field_prefix import search
from java_reference import draw, NORMAL
from r_reference import blocks


def fixtures():
    # java.util.Random(42), from separate nextDouble and nextGaussian
    # instances using OpenJDK 25.0.2. No Python generator produced these.
    uniform = [0.7275636800328681, 0.6832234717598454, 0.30871945533265976,
               0.27707849007413665, 0.6655489517945736, 0.9033722646721782,
               0.36878291341130565, 0.2757480694417024]
    gaussian = [1.1419053154730547, 0.9194079489827879, -0.9498666368908959,
                -1.1069902863993377, 0.2809776380727795, 0.6846227956326554,
                -0.8172214073987268, -1.3966434026780434]
    u, n = draw([42, 1], 65)
    np.testing.assert_array_equal(u[0, :8], uniform)
    np.testing.assert_allclose(n[0, :8], gaussian, rtol=0, atol=2e-14)
    return n[0]


def search_rows(rows):
    spans = [Range("synthetic", "example", "column", i+1, 2, np.asarray(row, float))
             for i, row in enumerate(rows)]
    hits, scope = search(spans)
    assert not scope["proposal_limit"] and scope["records_omitted"] == 0
    json.dumps([hits, scope], allow_nan=False)
    return hits


def test():
    x = fixtures()
    for n in (6, 7, 8, 9):
        assert not search_rows([x[:n]])
        assert not search_rows([x[:n], x[:n]*4 + 3])
        assert not search_rows([x[:n], x[1:1+n]])
        hits = search_rows([x[:n], x[n:2*n]*2 + 3])
        assert [(r["model"], r["seed"], r["offset"]) for r in hits] == [
            (NORMAL, 42, 0), (NORMAL, 42, n)]
        assert all(r["corroborated_by"]["cells"] != r["cells"] for r in hits)
    exact = search_rows([x[:14]])[0]
    assert exact["withheld"] == 4 and exact["withheld_cells"] == "A12:A15"
    for i in range(14):
        y = x[:14].copy()
        y[i] += 1.7
        hit, = search_rows([y])
        assert hit["exceptions"] == [i] and hit["matched"] == 13
        assert hit["withheld_matched"] == 4 - int(i >= 10)
        assert hit["exception_cells"][0].split(":")[0] == f"A{i+2}"
        if i >= 10:
            for key in ("seed", "offset", "scale", "intercept", "tolerance", "training_cells"):
                assert exact[key] == hit[key]
    bad = x[:14].copy()
    bad[-2:] += 1
    assert not search_rows([bad, np.arange(12), np.ones(12)])
    rounded, = search_rows([np.round(37+3*x[13:27], 2)])
    assert rounded["matched"] == 14 and rounded["decimal_places"] == 2
    assert rounded["offset"] == 13 and rounded["withheld_matched"] == 4
    assert not search_rows([x[:5], np.zeros(97)])
    assert classify("fixed replay", 100, 100) == ALL
    assert classify("fixed replay", 100, 30) == PART
    assert classify("monotone order", 100, 100) == ORDER
    assert classify("filtered fluctuations", 50, 50) == PROFILE
    assert classify("paired resemblance", 8, 2) == FIT
    assert classify("RNG replay candidate", 200, None) == UNKNOWN
    assert classify("values", 11, 12) == UNCLEAR
    assert classify("values", 4, 4, exceptions=[2]) == UNCLEAR
    assert classify("approximate only", 11, 11, stage="approximate") == FIT
    print("PASS Java draws, partial and rounded series, all edit positions, disjoint support and evidence labels")


def test_r():
    if not shutil.which("Rscript"):
        print("SKIP optional R stream test, Rscript unavailable")
        return
    from field_index import rmat
    from field_extended import build as extended
    from field_ranges import build as ranges
    from field_octets import build as octets
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)
        for helper, width, build, size in [("field_extended", 512, extended, 64),
                                          ("field_ranges", 96, ranges, 12),
                                          ("field_ranges", 96, octets, 6)]:
            script = S / (helper + ".R")
            with blocks(script, 9, width, 4, path, portable=True) as batches:
                rows = list(batches)
            assert [(i, n) for i, n, _ in rows] == [(0, 4), (4, 4), (8, 1)]
            value = np.frombuffer(b"".join(x[2] for x in rows), "<f8").reshape(9, width)
            np.testing.assert_array_equal(value, rmat(list(range(9)), width)[:, 0])
            shifted = path / (helper + str(size) + ".raw")
            subprocess.run(["Rscript", "--vanilla", script, "3", shifted, "6"], check=True)
            np.testing.assert_array_equal(np.fromfile(shifted, "<f8").reshape(3, width), value[6:])
            packed = path / (helper + str(size) + ".idx")
            build(packed, 9)
            records = np.fromfile(packed, "<u8")
            assert len(records) == size * 9 and (records[1:] >= records[:-1]).all()
    print("PASS three R index formats, an incomplete final batch and nonzero starting positions")


if __name__ == "__main__":
    test()
    test_r()
