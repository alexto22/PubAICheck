"""Check the local installation without network access or package changes."""

import argparse
import hashlib
import importlib.metadata
import json
import shutil
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "--tests",
    action="store_true",
    help="Also exercise the packaged synthetic regression tests in disposable folders",
)
a = parser.parse_args()
errors = []
notes = []
print("PubAICheck v0.27.1-beta (scan compatibility ID v0.11.0-dev)")
print("Analysis runtime", sys.executable, sys.version.split()[0])
if sys.version_info[:2] < (3, 11):
    errors.append("Python 3.11 or later required. Use 3.12 with pinned packages.")
for raw in (root / "scripts/requirements.txt").read_text().splitlines():
    if "==" not in raw or raw.strip().startswith("#"):
        continue
    package, version = raw.strip().split("==")
    try:
        actual = importlib.metadata.version(package)
        if version != actual:
            notes.append(f"{package} installed {actual}, tested {version}")
    except importlib.metadata.PackageNotFoundError:
        errors.append("Missing " + package)
for file in (
    "run",
    "trace",
    "compare",
    "panels",
    "reconcile",
    "check",
    "present",
    "batch",
    "jats",
    "contact",
    "review-batch",
    "map-groups",
    "sweep",
    "patterns",
    "challenge",
):
    try:
        r = subprocess.run(
            ([sys.executable, "-X", "utf8", "-B", root / "scripts" / (dict(
                run="audit", check="verify", **{"review-batch": "collection", "map-groups": "map_groups"}
            ).get(file, file) + ".py"), "--help"] if sys.platform == "win32"
             else [root / "scripts" / file, "--help"]),
            capture_output=True,
            text=True,
            timeout=45,
        )
        if r.returncode:
            errors.append(file + " failed to load. " + r.stderr[-300:])
    except (OSError, subprocess.TimeoutExpired) as e:
        errors.append(str(e))
if shutil.which("Rscript"):
    r = subprocess.run(
        ["Rscript", "--vanilla", "-e", "cat(R.version.string)"],
        text=True,
        capture_output=True,
    )
    print((r.stdout + r.stderr).strip())
    if r.returncode:
        notes.append("Optional R runtime failed")
else:
    notes.append("Rscript missing, R generator checks unavailable")
if not Path("/System/Library/Fonts/Supplemental/Arial.ttf").is_file():
    notes.append(
        "Supply fonts in the PDF layout. The regression fixture uses macOS Arial."
    )
manifest = root / "MANIFEST.json"
if manifest.exists():
    data = json.loads(manifest.read_text())
    for k, expected in data["files"].items():
        path = root / k
        if (
            root not in path.resolve().parents
            or not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != expected
        ):
            errors.append("Changed or missing package file " + k)
    print(len(data["files"]), "file checks against the local release manifest")
else:
    notes.append("Development build without release manifest")
if a.tests and not errors:
    for t in (
        "acceptance",
        "extended",
        "guardrails",
        "linked",
        "challenge",
        "field",
        "time_signal_checks",
        "relations",
        "reconciliation",
        "decisions",
        "presentation",
        "batch",
        "jats",
        "identifiers",
        "collection",
        "reader",
        "reporting",
        "screening",
        "intake",
        "extraction",
        "model",
        "replays",
        "public_figures",
        "ledgers",
        "streams",
        "calibration",
        "sweeps",
        "patterns",
        "pilot",
        "artwork",
        "approximation",
        "separation",
        "counterchecks",
        "release_workflow",
        "checked_series",
        "review_priority",
        "table_review_checks",
        "development_checks",
        "adoption",
        "ai_review_checks",
        "prepared_checks",
        "extended_checks",
        "prepared_stability",
    ):
        print("Testing", t, flush=True)
        code = subprocess.call(
            [sys.executable, "-X", "utf8", "-B",
             *([root / "tests/windows_cli.py"] if sys.platform == "win32" else []),
             root / "tests" / (t + ".py")], cwd=root
        )
        if code:
            errors.append("Test failed " + t)
for message in notes:
    print("NOTE", message)
for message in errors:
    print("ERROR", message)
print(
    "Checks failed"
    if errors
    else "Local checks passed. Verify coverage separately for each case."
)
sys.exit(bool(errors))
