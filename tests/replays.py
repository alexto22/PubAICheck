"""End-to-end synthetic tests of bounded series search, control replay and claim locking."""

from pathlib import Path
import sys
import subprocess, json, tempfile, hashlib
import numpy as np
import openpyxl

BASE = Path(__file__).resolve().parents[1]


def call(cmd, *args, ok=True):
    launcher = [BASE / "scripts" / cmd]
    if sys.platform == "win32":
        name = {"run": "audit", "check": "verify", "map-groups": "map_groups",
                "review-batch": "collection"}.get(cmd, cmd)
        launcher = [sys.executable, "-X", "utf8", "-B", BASE / "scripts" / (name + ".py")]
    result = subprocess.run(
        [*launcher, *args], text=True, capture_output=True
    )
    assert (result.returncode == 0) == ok, (
        args,
        result.stderr[-1500:],
        result.stdout[-1500:],
    )
    return result.stdout


def jsonfile(p):
    return json.loads(p.read_text())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test(d):
    root = d / "reader"
    root.mkdir()
    out = d / "scan"
    rng = np.random.default_rng(9876543)
    workbook = openpyxl.Workbook()
    workbook.remove(workbook.active)

    def series(name, x, label="Observed"):
        sh = workbook.create_sheet(name)
        sh.append([label])
        for v in x:
            sh.append([v])
        return sh

    seed = 321
    z = np.random.RandomState(seed).normal(size=400)
    x = (10 + 1.4 * z[:8]).round(8)
    series("short", x)
    series("five", x[:5])
    series("six", x[:6])
    series("simulation", x, "Known simulated jitter")
    series("noise", rng.normal(size=22))
    series("perturbed", x + rng.normal(0, 0.002, len(x)))
    series("masked", x).sheet_state = "hidden"
    series("hidden_row", x).row_dimensions[5].hidden = True
    series("hidden_column", x).column_dimensions["A"].hidden = True
    series("separated", list(x[:4]) + [None] + list(x[4:]))
    series("isolated", np.r_[z[:10], z[:7]].round(7))
    series(
        "offset",
        np.r_[rng.normal(size=6), 3 + 2 * z[300:316], rng.normal(size=3)].round(6),
    )
    series("coarse", (1 + 0.3 * z[:12]).round(4))
    series("shuffled", rng.permutation(3 - 0.9 * z[:16]).round(7))
    t = np.arange(24, dtype=float)
    series("trend", (3 - 0.04 * t + 0.01 * t * t + 0.15 * z[:24]).round(8))
    s = workbook.create_sheet("time trend")
    s.append(["time", "amount"])
    t = np.cumsum(rng.uniform(1, 8, len(t)))
    for a, b in zip(t, (12 + 0.02 * t * t + 0.55 * z[:24]).round(8)):
        s.append([a, b])
    s = workbook.create_sheet("split")
    s.append(["id", "First"] + [None] * 13 + ["Other"])
    s.append(["sample", *x, *x[:6], *rng.normal(90, 2, 14)])
    source = root / "synthetic.xlsx"
    workbook.save(source)
    baseline = sha(source)
    access = d / "access.csv"
    claims = d / "claims.csv"
    access.write_text(
        (BASE / "assets/access.csv").read_text().splitlines()[0]
        + "\nsynthetic,synthetic.xlsx,simulated,Software tests,1,2026-01-01,all,generated,yes,simulated\n"
    )
    claims.write_text(
        (BASE / "assets/pre-review.csv").read_text().splitlines()[0]
        + "\nC1,synthetic.xlsx,split,compare groups,value,unknown,two,unknown,check table labels\n"
    )
    call(
        "challenge",
        "freeze",
        "--reader",
        root,
        "--access",
        access,
        "--claims",
        claims,
        "--out",
        d / "lock",
    )
    call("check", d / "lock")
    call("run", root, "--seeds", "7,321", "--out", out)
    call("check", out)
    data = jsonfile(out / "audit.json")
    screen = jsonfile(out / "screening.json")
    for gap in data["gaps"]:
        assert "Error" not in gap["reason"], gap
    rows = screen["replays"]

    def from_sheet(name):
        return [r for r in rows if r["source"].endswith("::" + name)]

    def one(name):
        q = from_sheet(name)
        assert len(q) == 1, (
            name,
            [(r["location"], r["mode"], r["n"], r["seed"]) for r in q],
        )
        assert q[0]["seed"] == seed and q[0]["generator"] == "numpy.RandomState.normal"
        return q[0]

    for name in (
        "five",
        "masked",
        "hidden_row",
        "hidden_column",
        "noise",
        "perturbed",
        "separated",
    ):
        assert not from_sheet(name), name
    assert one("six")["grade"] == "provisional"
    assert one("simulation")["grade"] == "context"
    assert one("short")["n"] == 8
    assert one("isolated")["n"] == 10
    assert one("coarse")["n"] == 12
    assert one("shuffled")["mode"] == "unordered"
    assert one("trend")["mode"] == "trend"
    assert one("time trend")["mode"] == "covariate"
    r = one("offset")
    assert (r["draw_offset"], r["first"], r["n"]) == (300, 8, 16)
    r = one("split")
    assert (
        r["scope"] == "label"
        and r["header_cell"] == "B1"
        and r["location"].endswith("B2:I2")
    )
    assert r["repeated_prefix"][0]["n"] == 6
    assert any("split" in r["pieces"][0]["location"] for r in screen["short_prefixes"])
    call("challenge", "recheck", out, "--lock", d / "lock", "--out", d / "again")
    call("check", d / "again")
    runs = jsonfile(d / "again/challenge.json")["rechecks"]
    assert len(runs) == len(rows)
    for r in runs:
        assert r["status"] == "reproduced relationship" and not r["control_warning"], r
        if r["mode"] == "unordered":
            assert r["unpermuted"]["matched"] < r["n"]
    assert sha(source) == baseline
    # Resealing altered bytes must not legitimize broken joins.
    record = out / "screening.json"
    check = out / "checksums.json"
    original = record.read_bytes()
    old = check.read_bytes()
    for field in ("draws", "observed", "location", "seed", "first", "repeated_prefix"):
        item = json.loads(original)
        part = next(z for z in item["replays"] if z["signal"] == one("split")["signal"])
        if field == "repeated_prefix":
            part[field][0]["again"] = "wrong range"
        elif field in ("draws", "observed"):
            part[field][0] += 1
        elif field == "location":
            part[field] = "other"
        else:
            part[field] += 1
        record.write_text(json.dumps(item))
        m = json.loads(old)
        m[record.name] = sha(record)
        check.write_text(json.dumps(m))
        call("check", out, ok=False)
    record.write_bytes(original)
    check.write_bytes(old)
    call("check", out)
    claims.write_text(claims.read_text() + "new line\n")
    call("check", d / "lock", ok=False)
    call("check", d / "again", ok=False)
    call(
        "challenge", "recheck", out, "--lock", d / "lock", "--out", d / "bad", ok=False
    )
    print(
        "PASS short, separated, header, hidden, rounded, shifted, shuffled, trend, ledger and tamper controls"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        test(Path(t))
