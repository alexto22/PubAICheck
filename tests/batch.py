import json
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    out = d / "results"
    plan = d / "plan.json"
    (d / "a.xyz").write_text("No numeric evidence")
    (d / "b.csv").write_text("a,b\n1,2\n")
    obj = [
        dict(
            id=k,
            title="Training <name>",
            record="local",
            availability="No other files",
            files=f,
            mode="quick",
        )
        for k, f in [("A", ["a.xyz"]), ("B", ["b.csv"]), ("C", [])]
    ]

    def call(*arg, ok=True):
        r = subprocess.run(
            [root / "scripts/batch", plan, "--jobs", "2", "--out", out, *arg],
            text=True,
            capture_output=True,
        )
        assert (r.returncode == 0) == ok, (r.stdout, r.stderr)

    plan.write_text(json.dumps(dict(studies=obj)))
    call()
    r = json.loads((out / "inventory.json").read_text())["studies"]
    assert (
        r[0]["stage"] == "hash only"
        and r[1]["signals"] == 0
        and r[2]["signals"] is None
    )
    assert "&lt;name&gt;" in (out / "inventory.html").read_text()
    call(ok=False)
    call("--resume")
    (d / "b.csv").write_text("input changed")
    call("--resume", ok=False)
    assert (
        json.loads((out / "inventory.json").read_text())["studies"][1]["stage"]
        == "check required"
    )
    plan.write_text(json.dumps(dict(studies=obj[:2])))
    call("--resume", ok=False)
    print(
        "PASS scoped batch, access gaps, hash-only distinction, resume, changed input, changed plan"
    )
