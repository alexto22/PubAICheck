import subprocess, tempfile
from pathlib import Path

run = Path(__file__).resolve().parents[1] / "scripts/run"
with tempfile.TemporaryDirectory() as t:
    p = Path(t)
    folder = p / "packet"
    folder.mkdir()
    data = folder / "data.csv"
    data.write_text("Time,Reading\n1,3\n")
    for i, ext in enumerate(
        [".PrIsM", ".pzfx", ".pzf", ".prismbackup", ".pzt", ".pzm", ".pzc"]
    ):
        q = folder / ("private" + ext)
        q.write_bytes(b"nonparseable")
        for src in [q, folder]:
            out = p / "blocked"
            x = subprocess.run(
                [run, src, "--out", out, "--mode", "deep"],
                capture_output=True,
                text=True,
            )
            assert (
                x.returncode == 2
                and "Reader access excludes" in x.stderr
                and not out.exists()
            )
        q.unlink()
    subprocess.run([run, data, "--out", p / "accepted"], check=True)
    print(
        "PASS reader access, directory, explicit native input, deep mode, ordinary source file"
    )
with tempfile.TemporaryDirectory() as tmp:
    import json, sys

    sys.path.insert(0, str(run.parent))
    from reader_access import require_reader

    dest = Path(tmp)
    data = dest / "data.csv"
    data.write_text("Time,Reading\n1,3\n")
    excluded = dest / "native.prism"
    excluded.write_bytes(b"unsupported")
    plan = dest / "plan.json"
    plan.write_text("{}")
    for tool, args in [
        ("trace", [plan, "--file", "w=" + str(excluded)]),
        ("compare", [excluded, excluded]),
        ("jats", [excluded]),
    ]:
        result = subprocess.run(
            [run.parent / tool, *args, "--out", dest / "rejected"],
            capture_output=True,
            text=True,
        )
        assert (
            result.returncode == 2
            and "Reader access excludes" in result.stderr
            and not (dest / "rejected").exists()
        ), result
    print("PASS standalone trace, image comparison and XML reject native projects")
    scan = dest / "internal"
    for flags in (["--internal"], ["--prism-tables", "all"]):
        result = subprocess.run(
            [run, data, *flags, "--out", scan], capture_output=True, text=True
        )
        assert (
            result.returncode == 2
            and "unrecognized arguments" in result.stderr
            and not scan.exists()
        )
    subprocess.run([run, data, "--out", scan], check=True)
    review = dest / "issues.json"
    subprocess.run([run.parent / "check", scan, "--init-issues", review], check=True)
    # Simulate a sealed run saved by an earlier release.
    from verify import seal

    audit = scan / "audit.json"
    record = json.loads(audit.read_text())
    record["args"]["internal"] = True
    audit.write_text(json.dumps(record))
    (scan / "checksums.json").unlink()  # Rebuild only this synthetic fixture.
    seal(scan)
    obj = json.loads(review.read_text())
    obj["issues"] = []
    review.write_text(json.dumps(obj))
    for args in (
        [
            run.parent / "check",
            scan,
            "--issues",
            review,
            "--reader",
            dest / "report.md",
        ],
        [
            run.parent / "present",
            scan,
            "--issues",
            review,
            "--init-plan",
            dest / "layout.json",
        ],
    ):
        result = subprocess.run(args, capture_output=True, text=True)
        assert (
            result.returncode
            and "Internal scan excluded" in result.stdout + result.stderr
            and not args[-1].exists()
        ), result
    for source in [
        {"local": "test.prism"},
        {"record": "https://example.org/test.pzfx?x=1"},
        {"access": "internal"},
        {"access": " Private "},
        {"record": "https://example.org/x%2EPRISM"},
    ]:
        try:
            require_reader({}, {"issues": [{"sources": {"s": source}}]})
        except ValueError:
            continue
        raise AssertionError(source)
    print(
        "PASS internal scan excluded from Markdown and slide export, linked source guard"
    )
