"""Independent nonlinear, grouped and intermittent synthetic relationships."""

from pathlib import Path
import sys, json, tempfile
import openpyxl
import numpy as np
from scipy.special import ndtri
from replays import BASE, sha, call, jsonfile

sys.path.insert(0, str(BASE / "scripts"))
from normal_reference import draw


def exercise(p):
    rng = np.random.default_rng(8470135)
    w = openpyxl.Workbook()
    w.remove(w.active)

    def save(title, values):
        s = w.create_sheet(title)
        a = np.asarray(values)
        if a.ndim == 1:
            a = a[:, None]
        s.append(["label"] + ["q" + str(j) for j in range(a.shape[1])])
        for i, row in enumerate(a):
            s.append(["item" + str(i), *row.tolist()])
        return s

    z = np.random.RandomState(582).normal(size=180)
    y = np.maximum(0.56, 0.012 + np.exp(-0.12 + 0.81 * z)).round(6)
    save("lower", y)
    save("masked", y).column_dimensions["B"].hidden = True
    save("wrong end", np.r_[y[:92], rng.permutation(y[92:])])
    u = np.random.RandomState(11).random(250)[134:]
    save("quantile", (5 + 2 * ndtri(0.06 + 0.9 * u)).round(5))
    save("ranking", np.sinh(z))
    x = np.random.RandomState(7).random(22)
    save(
        "resolution",
        np.r_[
            rng.random(4),
            (np.rint((0.11 + 0.34 * x) * 2893) / 2893).round(6),
            rng.random(5),
        ],
    )
    a = np.random.RandomState(2).normal(size=80)[53:74].reshape(7, 3)
    a = np.arange(7)[:, None] + np.linspace(0.43, 1.22, 7)[:, None] * a
    a[4, 1] += 0.9
    save("groups", a)
    save("transposed", a.T)
    save("insufficient", np.vstack((a[:3], rng.normal(size=(4, 3)))))
    stream = draw(5489, 6180)[5860:]
    u = np.arange(len(stream)) / 100
    q = 2.8 + 0.3 * stream + 4 * u + u * u
    q[128:] = rng.normal(size=len(q) - 128)
    save("sections", q)
    q[64:128] = rng.normal(size=64)
    save("single", q)
    save("none", rng.normal(size=280))
    root = p / "reader"
    root.mkdir()
    f = root / "book.xlsx"
    w.save(f)
    scan = p / "out"
    dest = p / "report"
    call("run", root, "--mode", "quick", "--out", scan)
    call("patterns", scan, "--out", dest)
    call("check", dest)
    result = dest / "patterns.json"
    digest = dest / "checksums.json"
    records = jsonfile(result)["records"]
    found = {r["sheet"]: r for r in records}
    assert set(found) == {
        "lower",
        "quantile",
        "ranking",
        "groups",
        "transposed",
        "resolution",
        "sections",
    }, [(r["sheet"], r["kind"], r.get("model")) for r in records]
    assert not any(r["verification"]["control_warning"] for r in records)
    assert found["lower"]["verification"]["later_matches"] >= 60
    assert found["quantile"]["verification"]["later_matches"] >= 28
    assert found["ranking"]["verification"]["status"] == "order only"
    assert found["resolution"]["verification"]["matched"] == 22
    assert found["resolution"]["start"] == -4
    for label in ["groups", "transposed"]:
        a = found[label]["verification"]
        assert (
            a["groups"] == [0, 1, 2, 3, 5, 6]
            and a["interior_confirmations"] == 6
            and a["endpoints_fitted"] == 12
        )
    assert found["sections"]["verification"]["aligned"] == [0, 64]
    assert found["sections"]["verification"]["status"] == "fluctuations only"
    call("patterns", scan, "--out", dest, ok=False)
    # Verify rejection even if someone rewrites the local checksum table.
    orig = result.read_bytes()
    old = digest.read_bytes()
    for name, key, v in [
        ("quantile", "start", 108),
        ("sections", "difference", 2),
        ("groups", "width", 4),
        ("lower", "seed", 357),
        ("resolution", "anchor", 5),
    ]:
        data = jsonfile(result)
        row = next(r for r in data["records"] if r["sheet"] == name)
        row[key] = v
        result.write_text(json.dumps(data))
        h = jsonfile(digest)
        h[result.name] = sha(result)
        digest.write_text(json.dumps(h))
        call("check", dest, ok=False)
        result.write_bytes(orig)
        digest.write_bytes(old)
    raw = f.read_bytes()
    f.write_bytes(raw + b"changed")
    call("check", dest, ok=False)
    f.write_bytes(raw)
    call("check", dest)
    print(
        "PASS linked groups, nonlinear prediction, quantization, rank controls, filtered sections, withheld ends, edited records and source checks"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        exercise(Path(t))
