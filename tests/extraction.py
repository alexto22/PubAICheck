"""One synthetic statement in multiple public formats. Exercise all through the installed launchers."""

import csv
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from docx import Document
from extended import vector
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from curve_screen import align, candidate, sibling_summary
from reporting import count_interval, observations
from verify import sha

HEADER = ["Outcome", "df", "t", "P (two-sided)"]
ROWS = [
    HEADER,
    ["Difference", "10", "2.10", "0.030"],
    ["Control", "10", "2.10", "0.062"],
]
DOI = "10.9999/synthetic-0123"


def command(tool, *args, ok=True):
    result = subprocess.run(
        [ROOT / "scripts" / tool, *args], capture_output=True, text=True
    )
    assert (result.returncode == 0) == ok, result.stderr + result.stdout


def sources(folder):
    folder.mkdir()
    vector(folder / "statement.pdf", "Two-sided z = 2.58, P = 0.270")
    (folder / "prose.txt").write_text(
        "Upper-tailed t(10) = 2.10, p = 0.031.\nAs an AI language model is quoted here. This is synthetic.\n"
    )
    (folder / "language.md").write_text(
        'Definitions of "profound neural organization": verify the quotation.'
    )
    for ext, delim in [("csv", ","), ("tsv", "\t")]:
        with (folder / ("table." + ext)).open("w", newline="") as f:
            csv.writer(f, delimiter=delim).writerows(ROWS)
    (folder / "method.csv").write_text(
        "Holm adjusted comparisons\nt,df,P\n2.10,10,.900\n"
    )
    doc = Document()
    doc.add_paragraph("An example of an ordinary reported P value.")
    p = doc.add_paragraph()
    p.add_run("Two-sided z = 1.92, p = .90").font.hidden = True
    p = doc.add_paragraph()
    p.add_run("Two-sided z = 1.92, p = 10")
    p.add_run("-3").font.superscript = True
    table = doc.add_table(rows=0, cols=4)
    for row in ROWS:
        cells = table.add_row().cells
        for c, v in zip(cells, row, strict=True):
            c.text = v
    doc.save(folder / "table.docx")
    xmltable = "".join(
        "<tr>" + "".join("<td><p>" + v + "</p></td>" for v in row) + "</tr>"
        for row in ROWS
    )
    (
        folder / "article.xml"
    ).write_text(f"""<article><front><article-meta><article-id pub-id-type="doi">{DOI}</article-id></article-meta></front>
     <body><p>χ<sup>2</sup>(2) = 5.991, P = .500.</p>
     <p>z = 2.70, P = 1.0 × 10<sup>-3</sup>.</p>
     <table-wrap id="t1"><label>Table 1</label><table><tbody>{xmltable}</tbody></table></table-wrap></body></article>""")
    w = Workbook()
    s = w.active
    s.title = "Visible"
    s.append(HEADER)
    for row in (ROWS[1], ROWS[2], ROWS[1]):
        s.append([row[0], int(row[1]), float(row[2]), float(row[3])])
        s.cell(s.max_row, 3).number_format = "0.00"
        s.cell(s.max_row, 4).number_format = "0.000"
    s.row_dimensions[4].hidden = True
    secret = w.create_sheet("Hidden")
    secret.sheet_state = "hidden"
    for row in ROWS:
        secret.append(row)
    s = w.create_sheet("Hidden column")
    for row in ROWS:
        s.append(row)
    s.column_dimensions["D"].hidden = True
    w.save(folder / "table.xlsx")


def curves(root):
    rng = np.random.default_rng(1001)
    x = np.arange(60.0)
    for _ in range(100):
        y = x + rng.normal(size=len(x))
        independent = x + rng.normal(size=len(x))
        common = 2 * y - 3 * x
        pairs = [
            align(x, y, x, common),
            align(x, y, x, independent),
            align(x, common, x, independent),
        ]
        sibling_summary(pairs)
        assert list(map(candidate, pairs)) == [True, False, False], pairs
    a = root / "a.csv"
    b = root / "b.csv"
    grid = np.arange(0, 59.1, 0.5)[::-1]
    np.savetxt(a, np.column_stack((x, y)), delimiter=",")
    np.savetxt(b, np.column_stack((grid, np.interp(grid, x, common))), delimiter=",")
    job = dict(
        id="overlap", kind="curves", ids=["a", "b"], axes=["xa", "xb"], unit="nm"
    )
    plan = dict(
        series=[
            dict(id=name, file=key, cells=f"{col}1:{col}{length}")
            for key, length in [("u", len(x)), ("v", len(grid))]
            for col, name in zip(
                "AB", ["xa", "a"] if key == "u" else ["xb", "b"], strict=True
            )
        ],
        checks=[job],
    )
    file = root / "alignment.json"
    file.write_text(json.dumps(plan))
    out = root / "pair"
    args = [file, "--file", f"u={a}", "--file", f"v={b}"]
    command("trace", *args, "--out", out)
    command("check", out, "--source", a, "--source", b)
    result = json.loads((out / "trace.json").read_text())["results"][0]
    pair = result["pairs"][0]
    assert (
        result["unit"] == "nm"
        and pair["n"] == 60
        and pair["grid"] == "linear interpolation"
    )
    assert pair["reversed_axes"] == [False, True] and pair["second_r"] > 0.99999
    del job["unit"]
    file.write_text(json.dumps(plan))
    command("trace", *args, "--out", root / "incomplete", ok=False)


def test():
    for n in range(2, 76):
        for k in range(n + 1):
            for unit in ((1000 * k) // n, (2000 * k + n) // (2 * n)):
                a, b = count_interval(f"{unit // 10}.{unit % 10}", n)
                assert a <= k <= b
    for term in [
        "Adjusted HR 1.2 (95% CI 0.7–7.9)",
        "Wald HR=1.20 (95% CI 0.40-1.23 × 10⁻²)",
        "t(20)=1.1, p=.1002%",
    ]:
        assert not any(row["status"] == "review" for row in observations(term)), term
    with TemporaryDirectory() as d:
        root = Path(d)
        folder = root / "reader"
        sources(folder)
        out = root / "out"
        before = {p: sha(p) for p in folder.iterdir()}
        command("run", folder, "--publication", DOI, "--out", out, "--mode", "quick")
        command("check", out)
        assert all(sha(p) == digest for p, digest in before.items())
        screen = json.loads((out / "screening.json").read_text())
        data = json.loads((out / "audit.json").read_text())
        assert all("Error" not in g["reason"] for g in data["gaps"]), data["gaps"]
        assert (
            screen["publication"]["ids"] == {"doi": DOI}
            and "requests" not in screen["publication"]
        )
        text = screen["text"]
        rows = text["records"]
        assert len(text["language"]) == 2
        assert all("signal" not in r for r in text["language"] + text["context"])
        for ext in ("csv", "tsv", "docx", "xlsx", "xml"):
            base = "article" if ext == "xml" else "table"
            records = [
                r
                for r in rows
                if r.get("table") and Path(r["source"]).name == base + "." + ext
            ]
            assert [r["status"] for r in records] == ["review", "compatible"], (
                ext,
                records,
                data["gaps"],
            )
            assert records[0]["table"]["columns"]["t"]["value"] == "2.10"
        pdf = [r for r in rows if r["source"].endswith(".pdf")]
        assert len(pdf) == 2 and len({r["signal"] for r in pdf}) == 1
        assert [r["status"] for r in rows if r["source"].endswith("method.csv")] == [
            "unchecked"
        ]
        extra = [
            (Path(r["source"]).name, r["inputs"]["test"])
            for r in rows
            if not r.get("table") and r["status"] == "review"
        ]
        assert sorted(extra) == [
            ("article.xml", "chi2"),
            ("statement.pdf", "z"),
            ("statement.pdf", "z"),
        ], extra
        assert (
            data["inputs"][str(folder.resolve() / "prose.txt")]["screened_characters"]
            > 0
        )
        assert all(
            row.get("signal") is None for row in rows if row["status"] != "review"
        )
        curves(root)
    print(
        "PASS PDF, Word, JATS, Excel, delimited tables, context-only text, rounding, 100 curve controls and cross-file alignment"
    )


if __name__ == "__main__":
    test()
