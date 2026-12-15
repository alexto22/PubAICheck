"""Access and table-interpretation regression on an invented article."""

import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import load_workbook

root = Path(__file__).resolve().parents[1] / "scripts"
with TemporaryDirectory() as t:
    d = Path(t)
    x = d / "a.xml"
    out = d / "tables"

    def cli(*cmd, ok=True):
        r = subprocess.run([root / cmd[0], *cmd[1:]], capture_output=True, text=True)
        assert (r.returncode == 0) == ok, (r.stdout, r.stderr)

    content = """<article xmlns="urn:test"><front><article-meta><article-id pub-id-type="doi">10.1000/ABC</article-id></article-meta></front>
 <body><fig><label>F1</label><graphic href="https://example.invalid/untrusted"/></fig>
 <table-wrap id="tt"><label>T1</label><table><thead><tr><th rowspan="2">Label</th><th colspan="2">Conditions</th></tr><tr><th>A</th><th>B</th></tr></thead><tbody><tr><td>=A2</td><td>13<xref>8</xref></td><td>3.10</td></tr></tbody></table><table-wrap-foot><p>Printed units</p></table-wrap-foot></table-wrap>
 <table-wrap><graphic href="a.jpg"/></table-wrap>
 <table-wrap><table><tr><td colspan="100000">bogus</td></tr></table></table-wrap>
 </body></article>"""
    x.write_text(content)
    cli("jats", x, "--out", out, "--doi", "10.1000/wrong", ok=False)
    cli("jats", x, "--out", out, "--doi", "10.1000/abc")
    r = json.loads((out / "jats.json").read_text())
    assert (
        len(r["gaps"]) == 2
        and len(r["figures"]) == 1
        and r["tables"][0]["footnotes"] == "Printed units"
    )
    b = load_workbook(out / "tables.xlsx")
    s = b.active
    assert s["B2"].value == "A" and s["A2"].value == None and s["C1"].value == None
    assert s["A3"].data_type == "s" and s["A3"].value == "=A2"
    assert s["B3"].value == "13 [xref 8]" and s["C3"].value == "3.10"
    b.close()
    cli("check", out, "--source", x)
    cli("jats", x, "--out", out, ok=False)
    x.write_text(
        '<!DOCTYPE p [<!ENTITY test "abc">]>' + content.replace("Label", "&test;")
    )
    cli("jats", x, "--out", d / "bad", ok=False)
    cli("check", out, "--source", x, ok=False)
    print(
        "PASS JATS identity, span positions, footnotes, literal cells, unsupported structures, hostile XML, source drift"
    )
