"""Offline identifier, notice direction, identity checks and batch handoff."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from library import (
    Lookup,
    catalog,
    full_article,
    group,
    identifier,
    inventory,
    publication,
    summary,
)

DOI = "10.9999/example-a"
PMC = "PMC100000001"
PMID = "100000001"
XML = f"""<article><front><article-meta><article-id pub-id-type="doi">{DOI}</article-id>
<article-id pub-id-type="pmid">{PMID}</article-id><article-id pub-id-type="pmcid">{PMC}</article-id>
</article-meta></front><body><p>Training data</p></body></article>""".encode()


def fixture(url, limit):
    assert url.startswith("https://") and "sensitive" not in url
    if "/idconv/" in url:
        return json.dumps(dict(records=[dict(doi=DOI, pmid=PMID, pmcid=PMC)])).encode()
    if "api.crossref.org" in url:
        return json.dumps(
            {
                "message": {
                    "DOI": DOI,
                    "updated-by": [{"type": "correction", "DOI": "10.9999/notice"}],
                    "update-to": [{"type": "update", "DOI": "10.9999/other"}],
                }
            }
        ).encode()
    if "/oai/" in url:
        return (
            b'<OAI-PMH xmlns="urn:oai"><GetRecord><record><metadata>'
            + XML
            + b"</metadata></record></GetRecord></OAI-PMH>"
        )
    raise AssertionError(url)


def run(*args, ok=True):
    result = subprocess.run(
        [ROOT / "scripts" / args[0], *args[1:]], capture_output=True, text=True
    )
    assert (result.returncode == 0) == ok, result.stderr + result.stdout


def notices():
    from http.client import IncompleteRead

    calls = []

    def data(url, limit):
        calls.append(url)
        if "api.crossref.org" not in url:
            return fixture(url, limit)
        if url.endswith(DOI):
            message = {
                "DOI": DOI,
                "reference": [
                    {"DOI": "10.9999/A"},
                    {"DOI": "10.9999/a"},
                    {"unstructured": "sensitive"},
                    {"DOI": "10.9999/b"},
                    {"DOI": "10.9999/c"},
                    {"DOI": "10.9999/d"},
                    {"DOI": "https://invalid.invalid/study"},
                ],
            }
        elif url.endswith("10.9999/a"):
            message = {
                "DOI": "10.9999/a",
                "updated-by": [{"type": "retraction", "DOI": "10.9999/notice"}],
                "reference": [{"DOI": "10.9999/do-not-follow"}],
            }
        elif url.endswith("10.9999/b"):
            message = {
                "DOI": "10.9999/b",
                "update-to": [{"type": "retraction", "DOI": "10.9999/other"}],
            }
        elif url.endswith("10.9999/c"):
            raise IncompleteRead(b"")
        else:
            raise AssertionError(url)
        return json.dumps({"message": message}).encode()

    block = {"paper": {"article_ids": [{"type": "doi", "value": "10.9999/other"}]}}
    service = Lookup(data, references=3)
    bad = publication(DOI, block, service=service)
    assert (
        not calls and bad["identity_conflict"] and "Notices withheld" in summary(bad)[0]
    )
    ok = publication(DOI, {}, service=service)
    check = ok["reference_check"]
    assert [
        check[k] for k in ("deposited_entries", "distinct_dois", "attempted", "checked")
    ] == [7, 4, 3, 2]
    assert (
        check["records"][0]["entries"] == [1, 2] and not check["records"][1]["notices"]
    )
    assert "error" in check["records"][2]
    assert any("Cited DOI 10.9999/a" in m and "retraction" in m for m in summary(ok))
    assert not any("10.9999/b" in m for m in summary(ok))
    assert not any("sensitive" in url or "do-not-follow" in url for url in calls)
    assert calls.count("https://api.crossref.org/works/10.9999/a") == 1
    assert publication(PMID, block, service=service)["identity_conflict"]
    assert len(service.reference_cache) == 3
    calls.clear()
    off = Lookup(data).resolve(dict(doi=DOI))
    assert not off.get("reference_check") and len(calls) == 2
    assert identifier("https://pmc.ncbi.nlm.nih.gov/articles/" + PMC + "/") == (
        "pmcid",
        PMC,
    )


def test():
    notices()
    assert identifier("https://doi.org/10.9999/Example-A") == ("doi", DOI)
    assert identifier("https://pubmed.ncbi.nlm.nih.gov/" + PMID + "/") == ("pmid", PMID)
    assert identifier("arXiv:2301.01234v3") == ("arxiv", "2301.01234v3")
    for value in [
        "10.5555/../../file",
        "https://unknown.invalid/doc",
        "Title to search",
        "n/a",
        "doi:3456",
        "pmid:PMC3456",
        "https://doi.org/1111",
    ]:
        try:
            identifier(value)
        except ValueError:
            pass
        else:
            raise AssertionError(value)
    for bad in [
        XML.replace(DOI.encode(), b"other"),
        XML.replace(PMC.encode(), b"PMC1000"),
        b"<article><body/></article>",
        b"<incorrect/>",
    ]:
        try:
            full_article(bad, dict(doi=DOI, pmcid=PMC))
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted mismatched XML")
    with TemporaryDirectory() as folder:
        root = Path(folder)
        bib = root / "papers.bib"
        bib.write_text(
            '@article{first,\n title={An {example}, <script>sensitive</script>},\n doi={10.9999/Example-A}}\n@article{missing,title="Unresolved"}'
        )
        zot = root / "zotero.json"
        zot.write_text(
            json.dumps(
                [
                    {"id": 455, "title": "Export", "DOI": DOI},
                    {"id": 41, "extra": "PMID: " + PMID},
                ]
            )
        )
        ris = root / "papers.ris"
        ris.write_text("TY  - JOUR\nTI  - Example\nDO  - " + DOI + "\nER  - \n")
        csv = root / "export.csv"
        csv.write_text("Title,DOI\nTest," + DOI + "\n")
        plain = root / "identifiers.txt"
        plain.write_text("PMID:" + PMID + "\nCopyedited manuscript\n")
        inputs = [str(x) for x in [bib, zot, ris, csv, plain]]
        rows, files = inventory(inputs)
        assert len(rows) == 8 and len(files) == 5
        assert rows[2]["ids"] == {"doi": DOI}
        assert len(list(group(rows))) == 4
        out = root / "records"
        run("run", "--library", *inputs, "--out", out)
        assert "<script>sensitive" not in (out / "index.html").read_text()
        data = json.loads((out / "library.json").read_text())
        assert not data["online"] and len(data["studies"]) == 4
        run("check", out, *[piece for f in inputs for piece in ("--source", f)])
        run("batch", out / "plan.json", "--out", root / "batch")
        run("run", "--library", bib, "--out", out, ok=False)
        run("run", "--library", bib, "--fetch-open", "--out", root / "denied", ok=False)
        run("run", bib, "--lookup", "--out", root / "missing", ok=False)
        run(
            "run",
            "--library",
            bib,
            "--references",
            "5",
            "--out",
            root / "no-lookup",
            ok=False,
        )
        run(
            "run",
            plain,
            "--publication",
            DOI,
            "--references",
            "3",
            "--out",
            root / "no-consent",
            ok=False,
        )
        run("run", "--library", "archive.prism", "--out", root / "native", ok=False)
        result = catalog(rows, Lookup(fixture), root / "public", True)
        assert len(result) == 3 and len(result[0]["entries"]) == 6
        result = result[0]
        assert (
            "Correction linked to this work" in result["status"][0]
            and "issued by this record for another work" in result["status"][1]
        )
        assert (root / "public" / result["lookup"]["article"]["file"]).is_file()
        linked = [
            dict(ids=dict(doi=DOI, pmid=k), notes=[], title="test")
            for k in ("123", "456")
        ]
        conflicts = catalog(
            linked, Lookup(lambda *_: (_ for _ in ()).throw(AssertionError())), root
        )
        assert conflicts[0]["notes"] and "lookup" not in conflicts[0]

        def down(*args):
            raise OSError("offline")

        unavailable = Lookup(down).resolve(dict(doi=DOI))
        assert unavailable["errors"] and "Incomplete" in summary(unavailable)[0]
        bib.write_text("changed")
        run(
            "check",
            out,
            *[piece for f in inputs for piece in ("--source", f)],
            ok=False,
        )
    print(
        "PASS offline bibliography, identity, notices, isolated batch, escaped titles and unavailable sources"
    )


if __name__ == "__main__":
    test()
