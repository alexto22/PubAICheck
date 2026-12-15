"""Flag date-shaped entries in explicitly identified gene columns, never repair names."""

import datetime
import re
from collections import Counter

from openpyxl.utils import get_column_letter

MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)"
DAY = r"(?:0?[1-9]|[12][0-9]|3[01])"
PAT = re.compile(
    rf"(?:{DAY}[- /]{MONTH}|{MONTH}[- /]{DAY})(?:[- /](?:[0-9]{{2}}|[0-9]{{4}}))?", re.I
)
ISO = re.compile(r"(?:19|20)\d{2}[-/]\d{1,2}[-/]\d{1,2}(?: 00:00:00)?")
KEYS = {
    "gene",
    "genes",
    "genename",
    "genenames",
    "genesymbol",
    "genesymbols",
    "symbol",
    "symbols",
    "hgncsymbol",
    "mgiid",
    "featuregene",
}
STATS = {
    "score",
    "scores",
    "logfoldchanges",
    "pvals",
    "pvalsadj",
    "log2foldchange",
    "pvalue",
    "padj",
    "logfc",
    "adjpval",
    "avglog2fc",
}


def name(x):
    return re.sub("[^a-z0-9]", "", str(x).strip().lower())


class GeneColumns:
    def __init__(self):
        self.columns = {}

    def push(self, i, row):
        if i <= 12:
            names = [name(v) if isinstance(v, str) else "" for v in row]
            markers = bool(set(names) & KEYS)
            statheaders = len(set(names) & STATS) >= 2
            if markers or statheaders:
                for j, k in enumerate(names):
                    if k in KEYS or (
                        statheaders
                        and k in ("name", "names", "feature", "features", "id")
                    ):
                        self.columns.setdefault(
                            j,
                            dict(
                                header=str(row[j])[:80],
                                header_row=i,
                                nonblank=0,
                                hits=0,
                                samples=[],
                                literals=Counter(),
                            ),
                        )
        for j, c in self.columns.items():
            if (
                i <= c["header_row"]
                or j >= len(row)
                or row[j] is None
                or not str(row[j]).strip()
            ):
                continue
            v = row[j]
            c["nonblank"] += 1
            if isinstance(v, datetime.date):
                s = v.isoformat()
                kind = "date cell as decoded"
            elif (
                isinstance(v, str)
                and len(v) < 35
                and (PAT.fullmatch(v.strip()) or ISO.fullmatch(v.strip()))
            ):
                s = v
                kind = "date-like text"
            else:
                continue
            c["hits"] += 1
            c["literals"][s] += 1
            if len(c["samples"]) < 200:
                c["samples"].append(
                    dict(cell=get_column_letter(j + 1) + str(i), literal=s, kind=kind)
                )

    def finish(self, a, source):
        for j, c in self.columns.items():
            col = get_column_letter(j + 1)
            literals = c.pop("literals")
            c["distinct"] = len(literals)
            c["repeated_labels"] = [
                dict(literal=v, rows=n) for v, n in literals.most_common(100) if n > 1
            ]
            c["sample_truncated"] = c["hits"] > len(c["samples"])
            if hasattr(a, "cover"):
                a.cover.setdefault("gene columns", []).append(
                    dict(
                        source=source,
                        column=col,
                        header=c["header"],
                        rows_examined=c["nonblank"],
                        date_entries=c["hits"],
                    )
                )
            if not c["hits"]:
                continue
            c["check"] = (
                "Verify a gene identifier field in the original bytes or cell styles. Compare rank, stable ID and effect against the pre-export file. Never infer the lost symbol or a person's actions from a date string."
            )
            a.hit(
                "date-like entries in gene column",
                [source + "!" + col + str(c["header_row"])],
                c,
            )
