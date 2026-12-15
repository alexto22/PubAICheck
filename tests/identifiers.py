import datetime
import json
import subprocess
import tempfile
from pathlib import Path

from openpyxl import Workbook

root = Path(__file__).resolve().parents[1] / "scripts"
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    a = d / "one.csv"
    a.write_text(
        "names,score,logfoldchanges,pvals_adj\n1-Mar,1,3,0.9\n1-Mar,2,-4,0.02\nSEPTIN2,3,2,0.4\n3-Sep,4,-3,0.03\n"
    )
    b = d / "two.xlsx"
    w = Workbook()
    sheet = w.active
    sheet.append(["Gene symbol", "collection date"])
    sheet.append([datetime.date(2002, 1, 5), "2-Mar"])
    sheet.append(["MARCHF1", "3-Apr"])
    sheet.append(["2025-03-05", "5-May"])
    w.save(b)
    c = d / "three.csv"
    c.write_text("names,date\n1-Mar,4-Sep\n")
    out = d / "run"
    subprocess.run([root / "run", a, b, c, "--out", out, "--mode", "quick"], check=True)
    data = json.loads((out / "audit.json").read_text())
    hits = [
        h for h in data["signals"] if h["test"] == "date-like entries in gene column"
    ]
    assert len(hits) == 2 and sorted(h["details"]["hits"] for h in hits) == [2, 3]
    assert hits[0]["details"]["repeated_labels"] == [{"literal": "1-Mar", "rows": 2}]
    assert len(data["coverage"]["gene columns"]) == 2
    subprocess.run([root / "check", out], check=True, stdout=subprocess.DEVNULL)
    print(
        "PASS date-like gene labels, collisions, native dates, modern gene symbols and true collection dates"
    )
