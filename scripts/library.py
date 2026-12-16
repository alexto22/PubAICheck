"""Import a local bibliography. Network operations require an explicit public-ID option."""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import time
from collections import defaultdict
from datetime import datetime, timezone
from html import escape
from http.client import HTTPException
from pathlib import Path
from urllib.parse import quote, unquote
from urllib.request import HTTPRedirectHandler, Request, build_opener

from defusedxml import ElementTree as ET
from reader_access import require_source
from verify import counted, seal, sha

DOI = re.compile(r"10\.[0-9]{4,9}/[-._;()/:A-Z0-9+]{1,220}", re.I)
PMID = re.compile(r"[1-9]\d{0,8}")
ARXIV = re.compile(r"(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?", re.I)
PMC = re.compile(r"PMC[1-9]\d{0,8}", re.I)
MAX = 500
IDCONV = "https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/"
OAI = "https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/"
CROSS = "https://api.crossref.org/works/"
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
HEADERS = {"User-Agent": "PubpeerCheck/0.4.0 (local public bibliographic lookup)"}


def identifier(raw):
    """Validate the identifier under its declared namespace. Never follow supplied URLs."""
    raw = unquote(str(raw)).strip()
    for kind, pattern, prefix in (
        ("doi", DOI, r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)"),
        ("pmid", PMID, r"^(?:pmid:\s*|https?://pubmed\.ncbi\.nlm\.nih\.gov/)"),
        ("pmcid", PMC, r"^(?:pmcid:\s*|https?://pmc\.ncbi\.nlm\.nih\.gov/articles/)"),
        ("arxiv", ARXIV, r"^(?:arxiv:\s*|https?://arxiv\.org/abs/)"),
    ):
        value = re.sub(prefix, "", raw, flags=re.I)
        if kind != "doi":
            value = value.rstrip("/")
        if pattern.fullmatch(value) and not any(
            v in (".", "..") for v in value.split("/")
        ):
            return (
                kind,
                value.lower()
                if kind == "doi"
                else value.upper()
                if kind == "pmcid"
                else value,
            )
        if value != raw and re.match(prefix, raw, flags=re.I):
            break
    raise ValueError(
        "Supply a DOI, PMID, PMCID, arXiv identifier or a supported library export"
    )


def entry(meta):
    d = {str(k).casefold(): str(v).strip() for k, v in meta.items() if v is not None}
    ids = {}
    warnings = []
    for field in ("doi", "pmid", "pmcid", "arxiv", "eprint", "url", "id"):
        v = d.get(field)
        if not v:
            continue
        if field == "url" and not v.startswith("http"):
            continue
        try:
            kind, value = identifier(v)
            if field in ("doi", "pmid", "pmcid", "arxiv") and field != kind:
                raise ValueError("Inconsistent field")
            if field == "eprint" and kind != "arxiv":
                continue
            if field == "id" and not v.lower().startswith(
                (
                    "doi:",
                    "pmid:",
                    "pmcid:",
                    "arxiv:",
                    "https://",
                    "http://",
                    "10.",
                    "pmc",
                )
            ):
                continue  # Numeric Zotero or CSL item IDs are not PubMed IDs.
            if kind in ids and value != ids[kind]:
                warnings.append(
                    "Conflicting " + kind + " fields. Verify before lookup."
                )
            else:
                ids[kind] = value
        except ValueError:
            if field in ("doi", "pmid", "pmcid", "arxiv"):
                warnings.append("Unresolved " + field + " field")
    for key, val in re.findall(
        r"^(DOI|PMID|PMCID|arXiv):\s*([^\s]+)", d.get("extra", ""), re.M | re.I
    ):
        try:
            kind, value = identifier(val)
            if kind != key.lower():
                continue
            if ids.get(kind, value) != value:
                warnings.append(
                    "Conflicting " + kind + " fields. Verify before lookup."
                )
            ids.setdefault(kind, value)
        except ValueError:
            warnings.append("Unresolved extra identifier")
    return dict(
        ids=ids, title=" ".join(d.get("title", "").split())[:600], notes=warnings
    )


def bibtex(s):
    """Read literal BibTeX fields including nested braces. Do not expand commands or macros."""
    pos = 0
    while True:
        m = re.compile(r"(?im)^[ \t]*@([a-z]+)\s*([({])").search(s, pos)
        if not m:
            break
        opening = m[2]
        end = "}" if opening == "{" else ")"
        level = 0
        quoted = False
        escaped = False
        fields = []
        start = m.end()
        for i in range(start, len(s)):
            ch = s[i]
            if escaped:
                escaped = False
                continue
            if ch == "\\":
                escaped = True
            elif ch == '"' and level == 0:
                quoted = not quoted
            elif ch == "{":
                level += 1
            elif ch == "}" and level:
                level -= 1
            elif ch in (",", end) and not level and not quoted:
                fields.append(s[start:i].strip())
                start = i + 1
                if ch == end:
                    pos = i + 1
                    break
        else:
            raise ValueError("Incomplete BibTeX record at offset " + str(m.start()))
        if m[1].lower() in ("string", "preamble", "comment"):
            continue
        d = {}
        for field in fields[1:]:
            key, sep, value = field.partition("=")
            value = value.strip()
            if not sep:
                continue
            if (value[:1], value[-1:]) in (("{", "}"), ('"', '"')):
                value = value[1:-1]
            d[key.strip()] = value
        yield entry(d)


def parse(path):
    if path.stat().st_size > 10_000_000:
        raise ValueError("Library must be at most 10 MB")
    require_source(path)
    s = path.read_text(encoding="utf-8-sig")
    ext = path.suffix.lower()
    if ext in (".bib", ".bibtex"):
        yield from bibtex(s)
    elif ext in (".csv", ".tsv"):
        for row in csv.DictReader(
            io.StringIO(s), delimiter="," if ext == ".csv" else "\t"
        ):
            yield entry(row)
    elif ext == ".json":
        data = json.loads(s)
        if isinstance(data, dict):
            data = data.get("items", [data])
        if not isinstance(data, list):
            raise ValueError("Expected a CSL JSON list or Zotero items")
        for obj in data:
            if not isinstance(obj, dict):
                raise ValueError("Expected a bibliography object")
            row = obj.get("data", obj)
            if not isinstance(row, dict):
                raise ValueError("Invalid Zotero item")
            if row.get("itemType") in ("attachment", "note", "annotation"):
                yield dict(
                    ids={},
                    title="Non-bibliographic Zotero item",
                    notes=["Attachment, note or annotation excluded"],
                )
            else:
                yield entry(row)
    elif ext == ".ris":
        item = {}
        for line in s.splitlines():
            m = re.match(r"^([A-Z0-9]{2})  -\s*(.*)", line)
            if not m:
                continue
            tag, value = m.groups()
            if tag in ("TY", "ER") and item:
                yield entry(item)
                item = {}
            key = {
                "TY": "type",
                "TI": "title",
                "T1": "title",
                "DO": "doi",
                "UR": "url",
            }.get(tag)
            if key:
                item[key] = value
            if tag == "AN" and value.upper().startswith(("PMID:", "PMC")):
                item["id"] = value
        if item:
            yield entry(item)
    elif ext in (".txt", ".list"):
        for line in s.splitlines():
            if not line.strip():
                continue
            try:
                k, v = identifier(line)
                yield entry({k: v})
            except ValueError:
                yield dict(
                    ids={},
                    title="",
                    notes=["Unrecognized identifier. Verify source row."],
                )
    else:
        raise ValueError(
            "Use BibTeX, CSL/Zotero JSON, CSV, TSV, RIS or a plain identifier list"
        )


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def retrieve(url, limit):
    """Only fixed HTTPS service endpoints. No credentials, redirects or article-supplied links."""
    if not url.startswith(
        (CROSS, EPMC, IDCONV, OAI, "https://export.arxiv.org/api/query?id_list=")
    ):
        raise ValueError("Unsupported provider")
    with build_opener(NoRedirect).open(
        Request(url, headers=HEADERS), timeout=25
    ) as response:
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Response exceeds byte limit")
        return data


def crossref(doc, doi):
    msg = doc["message"]
    if msg["DOI"].casefold() != doi.casefold():
        raise ValueError("Unexpected Crossref DOI")
    notices = []
    for k in ("updated-by", "update-to"):
        for r in msg.get(k, []):
            notices.append(
                dict(
                    direction=k,
                    type=r.get("type"),
                    doi=r.get("DOI"),
                    provider=r.get("source"),
                    date=r.get("updated", {}).get("date-time"),
                )
            )
    references = {}
    total = 0
    for index, ref in enumerate(msg.get("reference") or [], 1):
        total += 1
        if not isinstance(ref, dict) or not ref.get("DOI"):
            continue
        try:
            k, v = identifier(ref["DOI"])
            if k == "doi" and v != doi:
                references.setdefault(v, []).append(index)
        except ValueError:
            continue
    return dict(
        doi=doi,
        title=(msg.get("title") or [""])[0],
        journal=(msg.get("container-title") or [""])[0],
        notices=notices,
        reference_entries=total,
        reference_dois=references,
    )


def convert(doc, ids):
    records = doc["records"]
    if len(records) != 1 or records[0].get("status") == "error":
        raise ValueError("No unique PMC identifier mapping")
    r = records[0]
    if not all(
        str(r.get(k, "")).lower() == v.lower() for k, v in ids.items() if k != "arxiv"
    ):
        raise ValueError("PMC identifier conflict or missing alias")
    return dict(doi=r.get("doi"), pmid=r.get("pmid"), pmcid=r.get("pmcid"), notices=[])


def full_article(data, keys):
    root = ET.fromstring(data)
    if root.tag.endswith("}OAI-PMH"):
        articles = root.findall("./{*}GetRecord/{*}record/{*}metadata/{*}article")
        if len(articles) != 1:
            raise ValueError("No unique open article in OAI response")
        root = articles[0]
        article = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    else:
        article = data
    for el in root.iter():
        el.tag = el.tag.split("}")[-1]
    if root.tag != "article" or root.find("body") is None:
        raise ValueError("Full JATS article required")
    actual = defaultdict(set)
    for el in root.findall("front/article-meta/article-id"):
        key = el.get("pub-id-type", "")
        value = (el.text or "").strip().lower()
        if key in ("pmc", "pmcid"):
            key = "pmcid"
            value = "pmc" + value.removeprefix("pmc")
        actual[key].add(value)
    for k in ("doi", "pmid", "pmcid"):
        if k in keys and (k in actual or k == "doi") and actual[k] != {keys[k].lower()}:
            raise ValueError("Article identity conflict or DOI missing")
    if not any(
        k in keys and actual.get(k) == {keys[k].lower()}
        for k in ("doi", "pmid", "pmcid")
    ):
        raise ValueError("Article identity not verified")
    license_node = root.find("front/article-meta/permissions/license")
    license_text = (
        " ".join("".join(license_node.itertext()).split())[:800]
        if license_node is not None
        else None
    )
    return article, license_text


def epmc(doc, ids):
    candidates = [
        r
        for r in doc["resultList"]["result"]
        if all(
            str(r.get(k, "")).lower() == v.lower()
            for k, v in ids.items()
            if k in ("doi", "pmid", "pmcid")
        )
    ]
    if len(candidates) != 1:
        raise ValueError("No unique Europe PMC match to all supplied identifiers")
    r = candidates[0]
    notices = [
        dict(
            type=v.get("type"),
            id=v.get("id"),
            source=v.get("source"),
            reference=v.get("reference"),
        )
        for v in r.get("commentCorrectionList", {}).get("commentCorrection", [])
    ]
    return dict(
        doi=r.get("doi"),
        pmid=r.get("pmid"),
        pmcid=r.get("pmcid"),
        title=r.get("title"),
        journal=r.get("journalInfo", {}).get("journal", {}).get("title"),
        open_access=r.get("isOpenAccess") == "Y",
        license=r.get("license"),
        notices=notices,
        types=r.get("pubTypeList", {}).get("pubType", []),
    )


def arxiv(data, arx):
    root = ET.fromstring(data)
    works = root.findall("{*}entry")
    if len(works) != 1:
        raise ValueError("No unique arXiv record")
    el = works[0]
    actual = el.findtext("{*}id", "").split("/abs/")[-1]
    if actual != arx and re.sub("v[0-9]+$", "", actual) != arx:
        raise ValueError("arXiv identifier mismatch")
    return dict(
        arxiv=actual,
        title=el.findtext("{*}title"),
        updated=el.findtext("{*}updated"),
        doi=el.findtext("{*}doi"),
        notices=[],
    )


class Lookup:
    def __init__(self, fetch=retrieve, *, references=0):
        if type(references) is not int or not 0 <= references <= 100:
            raise ValueError("Use a reference budget between 0 and 100")
        self.reference_limit = references
        self.reference_cache = {}
        self.fetch = fetch
        self.cache = {}
        self.last = 0

    def request(self, url, limit=5000000):
        if url not in self.cache:
            if self.fetch is retrieve:
                delay = (3.1 if "arxiv.org" in url else 0.4) - (
                    time.monotonic() - self.last
                )
                if delay > 0:
                    time.sleep(delay)
            self.last = time.monotonic()
            data = self.fetch(url, limit)
            if limit > 5000000 or len(data) > 300000:
                return data
            self.cache[url] = data
        return self.cache[url]

    def check_references(self, record):
        """Inspect only public Crossref DOIs. Count results and failures, never follow the links recursively."""
        if not self.reference_limit or "reference_check" in record:
            return
        cross = record["providers"].get("Crossref", {})
        refs = cross.get("reference_dois", {})
        examined = []
        for doi, positions in refs.items():
            if doi not in self.reference_cache:
                if len(self.reference_cache) >= self.reference_limit:
                    continue
                url = CROSS + quote(doi, safe="/")
                result = dict(
                    doi=doi, url=url, utc=datetime.now(timezone.utc).isoformat()
                )
                try:
                    raw = self.request(url)
                    result.update(sha256=hashlib.sha256(raw).hexdigest(), size=len(raw))
                    info = crossref(json.loads(raw), doi)
                    result["notices"] = [
                        v for v in info["notices"] if v["direction"] == "updated-by"
                    ]
                except (
                    ValueError,
                    TypeError,
                    IndexError,
                    OSError,
                    KeyError,
                    HTTPException,
                    AttributeError,
                ) as exc:
                    result["error"] = str(exc)[:180]
                self.reference_cache[doi] = result
            examined.append(dict(self.reference_cache[doi], entries=positions))
        record["reference_check"] = dict(
            deposited_entries=cross.get("reference_entries", 0),
            distinct_dois=len(refs),
            attempted=len(examined),
            checked=sum("notices" in r for r in examined),
            records=examined,
            scope="Crossref reference-list order, DOI matches only. Check publication and notice dates and each citation in context.",
        )

    def resolve(self, ids, folder=None, prior=None):
        record = dict(providers={}, errors=[], requests=[], ids=ids.copy())

        def get(url, limit=5000000):
            request = dict(url=url, utc=datetime.now(timezone.utc).isoformat())
            record["requests"].append(request)
            b = self.request(url, limit)
            request.update(sha256=hashlib.sha256(b).hexdigest(), size=len(b))
            return b

        def store(provider, result):
            additions = {}
            for k in ("doi", "pmid", "pmcid"):
                if not result.get(k):
                    continue
                kind, val = identifier(result[k])
                if kind != k or record["ids"].get(k, val) != val:
                    raise ValueError("Conflicting returned identifier")
                additions[k] = val
            record["ids"].update(additions)
            record["providers"][provider] = result

        def attempt(provider, method):
            try:
                store(provider, method())
            except (
                ValueError,
                OSError,
                KeyError,
                IndexError,
                TypeError,
                AttributeError,
                HTTPException,
                ET.ParseError,
            ) as e:
                record["errors"].append(provider + " · " + str(e)[:220])

        if prior is not None:
            record = prior
        if (
            prior is None
            and "arxiv" in ids
            and not any(k in ids for k in ("pmid", "doi", "pmcid"))
        ):
            attempt(
                "arXiv",
                lambda: arxiv(
                    get(
                        "https://export.arxiv.org/api/query?id_list="
                        + quote(ids["arxiv"])
                    ),
                    ids["arxiv"],
                ),
            )
        keys = record["ids"]
        query = (
            "EXT_ID:" + keys["pmid"] + " AND SRC:MED"
            if "pmid" in keys
            else "PMCID:" + keys["pmcid"]
            if "pmcid" in keys
            else "DOI:" + keys["doi"]
            if "doi" in keys
            else None
        )
        if prior is None and query:
            preferred = next(keys[k] for k in ("pmcid", "pmid", "doi") if k in keys)
            convert_url = (
                IDCONV
                + "?ids="
                + quote(preferred, safe="/")
                + "&format=json&tool=PubpeerCheck"
            )
            attempt("PMC IDs", lambda: convert(json.loads(get(convert_url)), keys))
            if "PMC IDs" not in record["providers"] or "doi" not in keys:
                url = (
                    EPMC
                    + "search?query="
                    + quote(query, safe=":/")
                    + "&format=json&resultType=core"
                )
                attempt("Europe PMC", lambda: epmc(json.loads(get(url)), keys))
        if prior is None and "doi" in keys:
            doi = keys["doi"]
            attempt(
                "Crossref",
                lambda: crossref(json.loads(get(CROSS + quote(doi, safe="/"))), doi),
            )
        em = record["providers"].get("Europe PMC", {})
        if (
            folder
            and keys.get("pmcid")
            and ("PMC IDs" in record["providers"] or em.get("open_access"))
        ):
            pid = keys["pmcid"]
            endpoints = [
                OAI
                + "?verb=GetRecord&identifier=oai:pubmedcentral.nih.gov:"
                + pid[3:]
                + "&metadataPrefix=pmc",
                EPMC + pid + "/fullTextXML",
            ]
            for url in endpoints:
                try:
                    b = get(url, 20000000)
                    article, license_text = full_article(b, keys)
                    folder.mkdir(parents=True)
                    with (folder / "article.xml").open("xb") as f:
                        f.write(article)
                    if article != b:
                        with (folder / "response.oai").open("xb") as f:
                            f.write(b)
                    record["article"] = dict(
                        file=str(Path("sources") / folder.name / "article.xml"),
                        url=url,
                        sha256=hashlib.sha256(article).hexdigest(),
                        license=license_text or em.get("license"),
                        extraction="JATS from OAI envelope"
                        if article != b
                        else "Original response",
                    )
                    break
                except (
                    ValueError,
                    OSError,
                    KeyError,
                    HTTPException,
                    ET.ParseError,
                ) as exc:
                    record["errors"].append("Full text · " + str(exc)[:220])
        self.check_references(record)
        return record


def publication(raw, metadata, *, service=None):
    """Avoid attributing an unrelated publication notice to an XML article."""
    k, v = identifier(raw)
    ids = {k: v}

    def conflicts(supplied):
        for item in metadata.values():
            known = defaultdict(set)
            for field in item.get("article_ids", []):
                key = field["type"].casefold()
                val = field["value"].strip().casefold()
                if key in ("pmc", "pmcid"):
                    val = "pmc" + val.removeprefix("pmc")
                    key = "pmcid"
                known[key].add(val)
            if any(
                key in known and known[key] != {value.casefold()}
                for key, value in supplied.items()
            ):
                return True
        return False

    unavailable = "Article identifiers conflict. Verify the supplied ID and study version. Notices withheld."
    if conflicts(ids):
        return dict(ids=ids, errors=[unavailable], identity_conflict=True)
    record = service.resolve(ids) if service else dict(ids=ids)
    if conflicts(record["ids"]):
        return dict(
            ids=ids,
            errors=[unavailable],
            identity_conflict=True,
            requests=record.get("requests", []),
        )
    return record


def summary(result):
    messages = []
    for provider, item in result.get("providers", {}).items():
        for notice in item.get("notices", []):
            target = (
                notice.get("doi") or notice.get("reference") or notice.get("id") or ""
            )
            kind = str(notice.get("type") or "Update").replace("-", " ").capitalize()
            direction = {
                "updated-by": "linked to this work",
                "update-to": "issued by this record for another work",
            }.get(notice.get("direction"), "relationship to verify")
            messages.append(
                " · ".join(
                    str(x) for x in (kind + " " + direction, target, provider) if x
                )
            )
        for category in item.get("types", []):
            if re.search(r"retract|correction|concern|erratum", category, re.I):
                messages.append(provider + " " + category)
    if result.get("identity_conflict"):
        return list(result["errors"])
    if result.get("errors"):
        messages.append("Incomplete lookup. Review the service log.")
    if not messages:
        messages.append(
            "No linked notice returned. Check the publisher."
            if set(result.get("providers", {})) & {"Crossref", "Europe PMC"}
            else "Status not checked"
        )
    ref = result.get("reference_check")
    if ref:
        messages.append(
            f"Cited works · {ref['checked']} of {ref['distinct_dois']} distinct DOIs checked across {ref['deposited_entries']} deposited references. Check dates and citation context."
        )
        for row in ref["records"]:
            for notice in row.get("notices", []):
                messages.append(
                    "Cited DOI "
                    + row["doi"]
                    + " · "
                    + str(notice.get("type") or "update")
                    + " · "
                    + str(notice.get("doi") or "see service log")
                )
        if ref["checked"] < ref["attempted"]:
            messages.append(
                "Some cited works could not be checked. Review the service log."
            )
    return messages


def record_name(ids):
    return " · ".join(k.upper() + " " + v for k, v in ids.items())


def inventory(inputs):
    rows = []
    files = {}
    for i, token in enumerate(inputs, 1):
        path = Path(token)
        if len(token) < 1024 and path.is_symlink():
            raise ValueError("No linked inputs")
        if len(token) < 1024 and path.is_file():
            origin = str(path.resolve())
            if origin in files:
                raise ValueError("Duplicate export file")
            files[origin] = sha(path)
            for j, row in enumerate(parse(path), 1):
                rows.append(dict(row, source=origin, ordinal=j))
                if len(rows) > MAX:
                    raise ValueError("Split the library into at most 500 entries")
            if sha(path) != files[origin]:
                raise ValueError("Library changed while reading")
        else:
            k, v = identifier(token)
            rows.append(dict(entry({k: v}), source="argument", ordinal=i))
    if not 1 <= len(rows) <= MAX:
        raise ValueError("Supply 1–500 library entries")
    return rows, files


def group(rows):
    """Connected identifier components, preserving conflicts and unresolved entries."""
    seen = {}
    parent = list(range(len(rows)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, r in enumerate(rows):
        for item in r["ids"].items():
            root = find(seen.setdefault(item, i))
            parent[find(i)] = root
    groups = defaultdict(list)
    for i, r in enumerate(rows):
        groups[find(i)].append(r)
    for items in groups.values():
        ids = {}
        for r in items:
            for k, v in r["ids"].items():
                if k in ids and v != ids[k]:
                    r["notes"].append(
                        "Conflicting "
                        + k
                        + " for shared identifier. Manual resolution required."
                    )
                ids[k] = v
        yield dict(
            ids=ids,
            entries=items,
            title=next((r["title"] for r in items if r["title"]), ""),
            notes=list(dict.fromkeys(v for r in items for v in r["notes"])),
        )


def catalog(rows, service, out, fetch_open=False):
    for row in rows:
        row["submitted_ids"] = row["ids"].copy()
    pending = list(group(rows))
    for item in pending:
        # A lookup may return additional IDs. Merge aliases before fetching
        # any article, but never use an inferred title to force a match.
        if service and item["ids"] and not item["notes"]:
            item["lookup"] = service.resolve(item["ids"])
            for row in item["entries"]:
                row["ids"] = {**row["ids"], **item["lookup"]["ids"]}
    final = list(group(rows))
    for i, item in enumerate(final, 1):
        item["id"] = f"study-{i:03d}"
        if service and item["ids"] and not item["notes"]:
            prior = next(
                (
                    x["lookup"]
                    for x in pending
                    if x.get("lookup", {}).get("ids") == item["ids"]
                ),
                None,
            )
            item["lookup"] = service.resolve(
                item["ids"], out / "sources" / item["id"] if fetch_open else None, prior
            )
            if not item["title"]:
                item["title"] = next(
                    (
                        r.get("title")
                        for r in item["lookup"]["providers"].values()
                        if r.get("title")
                    ),
                    "",
                )
        item["title"] = " ".join(item["title"].split())[:600]
        item["status"] = summary(item.get("lookup", {}))
        if not item["ids"]:
            item["notes"].append(
                "Missing or unsupported identifier. Retained for review."
            )
        if not item["title"]:
            item["title"] = record_name(item["ids"]) or "Unidentified record"
        if fetch_open and not item.get("lookup", {}).get("article"):
            item["notes"].append("No verified open XML retrieved")
    return final


def display(studies, out):
    def esc(v):
        return escape(str(v))

    panels = []
    for s in studies:
        article = s.get("lookup", {}).get("article")
        n = len(s["entries"])
        meta = " · ".join(
            [
                s["id"],
                str(n) + (" source entry" if n == 1 else " source entries"),
                record_name(s["ids"]),
            ]
        )
        notes = s["status"] + s["notes"] + s.get("lookup", {}).get("errors", [])
        panels.append(
            "<article><small>"
            + esc(meta)
            + "</small><h2>"
            + esc(s["title"])
            + "</h2>"
            + "".join("<p>" + esc(v) + "</p>" for v in notes)
            + (
                "<strong>Open XML saved for review</strong>"
                if article
                else "<span>No full text saved</span>"
            )
            + "</article>"
        )
    page = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>Source inventory</title><style>
body{max-width:900px;margin:auto;padding:28px;color:#183148;font:16px/1.55 system-ui;overflow-wrap:anywhere}
h1{line-height:1.14;margin:10px 0}h2{font-size:20px;line-height:1.3;margin:7px 0}p{margin:3px 0 9px}
article{padding:21px 0;border-top:1px solid #c9d7dd}small,a,strong{color:#036764;font-weight:650}
span{color:#8b5417}nav{margin:18px 0}
</style><body><small>PUBPEERCHECK &nbsp; / &nbsp; SOURCE INVENTORY</small>
<h1>Verify publication updates and access before screening</h1>
<p>Notices may refer to another version or to a correction of a different paper. Inspect the direction, DOI and publisher record. Missing links do not establish a clean history.</p>
<nav><a href="library.json">Lookup records</a> &nbsp; · &nbsp; <a href="plan.json">Draft batch plan</a></nav>"""
    total = sum(bool(s.get("lookup", {}).get("article")) for s in studies)
    (out / "index.html").write_text(
        page
        + "<p><b>"
        + counted(len(studies), "record")
        + "</b> · "
        + counted(total, "full text")
        + f" saved · {len(studies) - total} without full text</p>"
        + "".join(panels)
        + "</body></html>"
    )


def main(argv):
    p = argparse.ArgumentParser(prog="./scripts/run --library", description=__doc__)
    p.add_argument(
        "inputs",
        nargs="+",
        help="DOI, PMID, PMCID, arXiv ID or .bib, .ris, .csv, .json, .txt",
    )
    p.add_argument("--out", type=Path, required=True)
    p.add_argument(
        "--lookup",
        action="store_true",
        help="Send verified public identifiers to bibliographic services",
    )
    p.add_argument(
        "--fetch-open",
        action="store_true",
        help="With --lookup, save verified open PMC or Europe PMC XML for review",
    )
    p.add_argument(
        "--references",
        type=int,
        default=0,
        metavar="N",
        help="With --lookup, check notices on up to N distinct cited DOIs across the whole library (0–100)",
    )
    a = p.parse_args(argv)
    os.umask(0o077)
    try:
        if (a.fetch_open or a.references) and not a.lookup:
            raise ValueError("Open XML retrieval or citation checks require --lookup")
        if not 0 <= a.references <= 100:
            raise ValueError("Use --references between 0 and 100")
        if a.out.exists() or a.out.is_symlink():
            raise ValueError("Choose a new output directory")
        rows, files = inventory(a.inputs)
        if a.lookup and len(rows) > 100:
            raise ValueError("Use up to 100 entries for online lookup")
        a.out.mkdir(parents=True)
        studies = catalog(
            rows,
            Lookup(references=a.references) if a.lookup else None,
            a.out,
            a.fetch_open,
        )
        record = dict(
            inputs=files,
            created_utc=datetime.now(timezone.utc).isoformat(),
            online=a.lookup,
            reference_budget=a.references,
            script_sha256=sha(Path(__file__)),
            studies=studies,
        )
        plan = []
        for s in studies:
            citation = record_name(s["ids"]) or "Identifier pending"
            article = s.get("lookup", {}).get("article")
            status = (
                "Open XML saved. Verify before use." if article else "Metadata only."
            )
            plan.append(
                dict(
                    id=s["id"],
                    title=s["title"],
                    record=citation,
                    availability=" ".join([status, *s["status"], *s["notes"]]),
                    files=[article["file"]] if article else [],
                )
            )
        (a.out / "library.json").write_text(
            json.dumps(record, indent=2, ensure_ascii=False) + "\n"
        )
        (a.out / "plan.json").write_text(
            json.dumps(dict(studies=plan), indent=2, ensure_ascii=False) + "\n"
        )
        display(studies, a.out)
        seal(a.out)
        print(
            " · ".join(
                (
                    counted(len(rows), "entry", "entries"),
                    counted(len(studies), "record"),
                    counted(sum(bool(s["files"]) for s in plan), "full text"),
                )
            )
            + f". Review {a.out / 'index.html'} before any batch."
        )
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
        p.error(str(exc))
