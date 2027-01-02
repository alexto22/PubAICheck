"""Fixed writing examples only. No detector or paper scoring."""
from pathlib import Path
import sys
import json
import tempfile
import subprocess

root = Path(__file__).resolve().parents[1]
weak = ["I can reproduce the P value", "The four clone-sharing percentages reproduce",
        "The reporter comparison reproduces at the field level", "Data check",
        "These images are fake", "How many wells were used?"]
clear = ["Six photos may all come from one dish", "The table shows a drop where the figure shows a rise",
         "Shared clones cannot establish which cell came first", "The legend identifies a shared control",
         "The source sheet was unavailable", "Three biological replicates were pooled"]
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "issues.json"
    data = json.dumps(dict(issues=[dict(decision=dict(headline=t)) for t in weak + clear])).encode()
    p.write_bytes(data)
    result = subprocess.check_output([sys.executable, "-X", "utf8", "-B", root / "scripts/check_report_titles.py", p])
    assert p.read_bytes() == data
    flagged = {int(row.split()[1]) for row in result.decode().splitlines() if row.startswith("Issue ")}
    assert flagged == set(range(1, len(weak)+1)), result
print("6 weak titles flagged, 6 clear titles unflagged, source unchanged")
