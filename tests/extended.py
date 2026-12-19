"""Independent synthetic challenges for scope, calibration and nested representations."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from acceptance import ROOT
from docx import Document
from openpyxl import Workbook
from scipy.io import mmwrite
from scipy.sparse import coo_matrix


def vector(path, statement="Test statistic"):
    # Small two-page PDF with a copied vector path and correctly reported text.
    pts = " ".join(f"{i * 5 + 10} {i * i % 79 + 110} l" for i in range(1, 46))

    def stream(x):
        ops = f"BT /F1 12 Tf 20 250 Td ({statement}) Tj ET q 1 0 0 1 {x} 0 cm 10 110 m {pts} S Q"
        return f"<< /Length {len(ops)} >>\nstream\n{ops}\nendstream"

    pages = [
        "<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 7 0 R >> >> /MediaBox [0 0 300 300] /Contents %d 0 R >>"
        % i
        for i in [5, 6]
    ]
    data = "%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(
        [
            "<< /Type /Catalog /Pages 2 0 R >>",
            "<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>",
            *pages,
            stream(0),
            stream(20),
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        ],
        1,
    ):
        offsets.append(len(data))
        data += f"{i} 0 obj\n{obj}\nendobj\n"
    pos = len(data)
    data += (
        "xref\n0 8\n0000000000 65535 f \n"
        + "".join(f"{n:010d} 00000 n \n" for n in offsets)
        + f"trailer\n<< /Size 8 /Root 1 0 R >>\nstartxref\n{pos}\n%%EOF\n"
    )
    path.write_bytes(data.encode("ascii"))


def test(t):
    p = t / "sources"
    p.mkdir()
    r = np.random.default_rng(230772)
    data = r.integers(1, 16, (70, 9))
    for name, mat in [
        ("one", data),
        ("two", np.column_stack((data[:, 3], data[:, 3], r.integers(1, 7, (70, 6))))),
        ("three", r.integers(1, 16, (70, 9))),
    ]:
        folder = p / name
        folder.mkdir()
        mmwrite(str(folder / "matrix.mtx"), coo_matrix(mat), symmetry="general")
        (folder / "features.tsv").write_text(
            "".join(f"g{i}\n" for i in range(len(mat)))
        )
        (folder / "barcodes.tsv").write_text(
            "".join(f"b{i}\n" for i in range(mat.shape[1]))
        )
    vector(p / "plots.pdf")
    csvpath = p / "claims.csv"
    csvpath.write_text(
        (ROOT / "assets/claims.example.csv").read_text()
        + "False star,stars,0.050,0.05|0.01,**\nFalse P,t2,2.20,28,0.900\nGuessed Pearson,r2s,0.52,371,0.900\nBad denominator,percent,20,0,\n"
    )
    doc = Document()
    doc.add_paragraph("A study shows OR = 2.4, 95% CI [1.5, 3.2], p = 0.770.")
    table = doc.add_table(rows=3, cols=3)
    for row, vals in zip(
        table.rows,
        [["Effect", "Estimate", "P"], ["A", "2.31***", "0.40"], ["B", "2.02*", "0.03"]],
    ):
        for cell, v in zip(row.cells, vals):
            cell.text = v
    doc.add_paragraph("Note: * p < 0.05, ** p < 0.01, *** p < 0.001.")
    doc.save(p / "doc.docx")
    np.savetxt(
        p / "random.csv",
        np.random.default_rng(137).normal(size=(100, 10)),
        delimiter=",",
        fmt="%.12f",
    )
    np.savetxt(
        p / "rounded.csv",
        np.round(10 * np.random.default_rng(42).normal(size=34), 4),
        fmt="%.4f",
    )
    np.savetxt(p / "far.csv", np.random.RandomState(123).normal(size=61)[23:])
    (p / "notes.md").write_text("<script>alert(1)</script>")
    wb = Workbook()
    wb.active.title = "<script>"
    wb.active.append(["Column"])
    wb.active.append([1])
    wb.save(p / "special.xlsx")
    if shutil.which("Rscript"):
        vals = subprocess.check_output(
            [
                "Rscript",
                "--vanilla",
                "-e",
                "set.seed(2025);cat(sprintf('%.17g', 16+3*rnorm(22)),sep='\\n')",
            ],
            text=True,
        )
        (p / "rvalues.csv").write_text(vals)

    def invoke(out, args):
        subprocess.run(
            [str(ROOT / "scripts/run"), *args, "--out", str(t / out)], check=True
        )
        return json.loads((t / out / "audit.json").read_text())

    d = invoke("all", [str(p), "--claims", str(csvpath), "--mode", "deep"])
    secondary = invoke(
        "focused",
        [
            str(p / "rounded.csv"),
            str(p / "far.csv"),
            "--atol",
            "0.0001",
            "--offset",
            "32",
            "--seeds",
            "42,123",
        ],
    )
    quick = invoke("quick", [str(p / "plots.pdf"), "--mode", "quick", "--pages", "1"])
    hits = d["signals"]
    find = lambda typ: [h for h in hits if typ in h["test"]]
    checks = {
        "three sparse pairs": d["coverage"]["sparse pairs"] == 3,
        "sparse columns": len(find("shared count")) == 1
        and find("shared count")[0]["details"]["distinct_profiles"] == 1,
        "within matrix": len(find("repeated count")) == 1,
        "shared vector": find("repeated vector"),
        "arithmetic only": len(find("claim /")) == 1,
        "arithmetical incompatibility": find("claim / integer_mean"),
        "methods excluded before calculation": len(d["coverage"]["transcribed claims"]) == 2 and d["inputs"][str(csvpath.resolve())]["excluded_method_rows"] == 3,
        "invalid denominator logged": any(g["check"] == "claim" for g in d["gaps"]),
        "no default RNG on negative, rounded or far offset": not [
            h for h in find("ordered RNG") if "rvalues.csv" not in str(h["locations"])
        ],
        "explicit precision and offset": sum(
            h["test"] == "ordered RNG match" for h in secondary["signals"]
        )
        == 2,
        "out-of-fit extension": any(
            h["test"] == "ordered RNG match"
            and h["details"]["additional_consecutive"] >= 22
            for h in secondary["signals"]
        ),
        "quick page limit": any("first 1 pages" in g["reason"] for g in quick["gaps"]),
        "HTML escaping": "<script>alert" not in (t / "all/index.html").read_text()
        and '<script>"' not in (t / "all/index.html").read_text(),
        "no unexpected error": all(
            g["check"] in ["claim", "table engine"]
            or (not shutil.which("Rscript") and g == {
                "check": "R RNG", "source": "reference streams",
                "reason": "requires Rscript and at most 128 signed 32-bit seeds",
            })
            for g in d["gaps"]
        ),
    }
    checks["no guessed confidence interval method or stars"] = not find("reporting /")
    checks["no methods report"] = not list((t / "all").glob("manuscript-*.json"))
    if shutil.which("Rscript"):
        checks["native R"] = any(
            h["details"]["generator"].startswith("R.") and h["details"]["n"] == 22
            for h in find("ordered RNG")
        )
    for label, v in checks.items():
        print("PASS" if v else "FAIL", label)
    print(sum(bool(v) for v in checks.values()), "/", len(checks))
    print("DOCX extra signals:", [h["test"] for h in find("reporting /")])
    if not all(checks.values()):
        print(d["gaps"], secondary["gaps"])
        sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        test(Path(sys.argv[1]))
    else:
        with tempfile.TemporaryDirectory() as t:
            test(Path(t))
