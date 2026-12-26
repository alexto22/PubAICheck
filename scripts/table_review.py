"""Reduce table review work after detection. Every moved item retains its ID and source."""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import csv
from hashlib import file_digest
import math
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile
import re
import unicodedata

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter, range_boundaries

# A heading alone cannot explain an alert. Only consider the checks below.
# Keep every original ID, whether it is active, linked or contextual.
MARGINAL = {
    "arithmetic_progression",
    "small_diff_set",
    "within_col_value_duplication",
}
OVERLAP = {
    "small_diff_set",
    "identical_column",
    "within_col_value_duplication",
    "arithmetic_progression",
}
ROW_DIGITS = "row_pair_digit_coupling"
KINDS = (
    MARGINAL
    | OVERLAP
    | {
        "sum_constant",
        "exact_linear",
        "many_equal_pairs",
        ROW_DIGITS,
        "constant_offset",
    }
)
# Limits apply to additional review only. On exhaustion the alert stays live.
MAX_CELLS = 2_000_000
MAX_FILE = 32 * 1024 ** 2


def _normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _role(header, values):
    """Require both semantic and numerical evidence over the entire visible column."""
    name = _normalize(header)
    if not name or len(name) > 140 or len(values) < 5:
        return
    if not all(
        type(x) in (int, float)
        and math.isfinite(x)
        and 0 <= x <= 2 ** 53 - 1
        and int(x) == x
        for x in values
    ):
        return
    name = re.sub(r"[_-]+", " ", name)
    name = " ".join(name.split())
    index = re.fullmatch(
        r"(?:(?:patient|case|row|sample|specimen|participant|study|record|subject|"
        r"reader|replicate|serial|observation|animal|lesion|residue|atom|label|amino acid) )?"
        r"(?:id|identifier|index|no\.?|number|#)|(?:amino acid|residue) position|编号|序号",
        name,
    )
    # "No. <entity>" also appears above serial numbers, unlike "No. of ...".
    numbered = re.fullmatch(
        r"no\. *(?:[a-z]+ )?(?:patient|case|row|sample|specimen|participant|record|subject|"
        r"observation|animal|less?ion)",
        name,
    )
    if index or (
        numbered
        and values[0] in (0, 1)
        and not re.search(r"\b(of|per|in|with|at|by)\b", name)
    ):
        # Exported subsets may omit IDs. Check ordering across the sheet,
        # then require a gapless unit step inside the reported span.
        if all(a < b for a, b in zip(values, values[1:])) or all(
            a > b for a, b in zip(values, values[1:])
        ):
            return "index"
        return
    levels = set(values)
    # A small count, an integer-valued measurement or a flat line is not
    # sufficient evidence for a code.
    codes = re.findall(r"(?<![\w.])(\d+)\s*[:=]\s*[^\s,;)]", name)
    binary_key = sorted(codes) == ["0", "1"]
    # A single state is only meaningful if both states are explicitly defined.
    # Do not demote the separate identical-column or formula checks.
    if binary_key and levels < {0, 1}:
        return "binary"
    if not 2 <= len(levels) <= 6:
        return
    if levels == {0, 1} and (
        binary_key
        or re.fullmatch(
            r"(?:binary|yes/no|case/control|sex|gender|is [a-z]+|[a-z]+ flag|"
            r"censor(?:ed|ship)?|diagnosis|outcome|status|event|presence|阳性|性别)",
            name,
        )
    ):
        return "binary"
    if max(levels) <= 5 and re.fullmatch(
        r"(?:(?:r\d+|reader ?\d+|patient|treatment|study|diagnostic|true|predicted) )?"
        r"(?:group|arm|category|class|grade|stage|magnification level|isup(?: grade)?|pi ?rads(?: score)?|"
        r"likert(?: scale)?|分组|分级|类别)(?: code)?",
        name,
    ):
        return "category"


def _span(text):
    match = re.fullmatch(r"([1-9]\d{0,6})-([1-9]\d{0,6})", str(text))
    if match:
        a, b = map(int, match.groups())
        if a <= b:
            return a, b


def _columns(d):
    if d["kind"] == ROW_DIGITS:
        return (_span(d["block"]["cols"])[1] - 1,)
    if "col_idx" in d:
        return (d["col_idx"],)
    return d.get("col_a_idx"), d.get("col_b_idx")


def _candidate(hit):
    """Never lower priority on an incomplete or ambiguous detector record."""
    d = hit.get("details")
    if not isinstance(d, dict) or not isinstance(d.get("kind"), str):
        return False
    kind = d["kind"]
    loc = hit.get("locations")
    block = d.get("block")
    if (
        kind not in KINDS
        or hit.get("test") != "table / " + kind
        or not isinstance(loc, (list, tuple))
        or len(loc) != 2
        or not all(isinstance(x, str) and x for x in loc)
        or not isinstance(block, dict)
        or not isinstance(d.get("rule"), str)
        or not d["rule"]
        or any(not isinstance(d.get(k, ""), str) for k in ("col", "col_a", "col_b"))
        or "context_unavailable" in hit
    ):
        return False
    numeric = {
        "exact_linear": ("slope", "intercept"),
        "sum_constant": ("sum",),
        "arithmetic_progression": ("step",),
        "within_col_value_duplication": ("dup_value",),
    }
    for key in numeric.get(kind, ()):
        value = d.get(key)
        if type(value) not in (float, int) or not -(2 ** 53) < value < 2 ** 53:
            return False
    rows, cols = _span(block.get("rows")), _span(block.get("cols"))
    if kind == ROW_DIGITS:
        pair = (d.get("row_a_idx"), d.get("row_b_idx"))
        return bool(
            rows
            and cols
            and cols[1] <= 16384
            and type(d.get("n")) is int
            and 12 <= d["n"] <= cols[1] - cols[0] + 1
            and all(type(r) is int and rows[0] <= r + 1 <= rows[1] for r in pair)
            and pair[0] < pair[1]
        )
    idx = _columns(d)
    pair = kind in {
        "constant_offset",
        "many_equal_pairs",
        "small_diff_set",
        "identical_column",
        "sum_constant",
        "exact_linear",
    }
    return bool(
        rows
        and cols
        and type(d.get("n")) is int
        and 1 <= d["n"] <= rows[1] - rows[0] + 1
        and len(idx) == (2 if pair else 1)
        and all(type(i) is int and cols[0] <= i + 1 <= cols[1] <= 16384 for i in idx)
        and len(set(idx)) == len(idx)
    )


def _decisions(hits):
    """Merge direct twins only. Never merge through a chain of overlaps."""
    by_key = {}
    result = {}
    # Prefer the longer span and the fitted equation over its sum restatement.
    for h in sorted(
        hits, key=lambda x: (-x["details"]["n"], x["details"]["kind"] == "sum_constant")
    ):
        d = h["details"]
        kind = d["kind"]
        block = d["block"]
        first, last = _span(block["rows"])
        if kind not in OVERLAP | {"sum_constant", "exact_linear"}:
            continue
        signature = d["rule"]
        if kind == "within_col_value_duplication":
            signature = d["dup_value"]
        elif kind == "arithmetic_progression":
            signature = d["step"]
        elif kind == "exact_linear":
            if not math.isclose(d["slope"], -1, rel_tol=1e-12):
                continue
            signature = d["intercept"]
        elif kind == "sum_constant":
            signature = d["sum"]
        key = (
            *h["locations"],
            _columns(d),
            d.get("col"),
            d.get("col_a"),
            d.get("col_b"),
        )
        if kind in {"sum_constant", "exact_linear"}:
            k = (key, first, last, d["n"], "mirror")
            if kind == "exact_linear":
                by_key[k] = h["id"], signature
            elif k in by_key and math.isclose(
                by_key[k][1], signature, rel_tol=0, abs_tol=1e-12
            ):
                result[h["id"]] = (
                    "duplicate",
                    "Same equation written as a sum.",
                    by_key[k][0],
                )
            continue
        k = (key, kind, signature, last)
        # Same columns and result, same end row. A second header interpretation
        # can trim the first data row. Require the sample count to agree as well.
        parent = by_key.get((k, first, d["n"])) or by_key.get(
            (k, first - 1, d["n"] + 1)
        )
        if parent:
            result[h["id"]] = (
                "duplicate",
                "Same check on the same or nested rows.",
                parent,
            )
        else:
            by_key[k, first, d["n"]] = h["id"]
    return result


def _header_spans(path, member, columns):
    """Use explicit horizontal Excel merges only. Never forward-fill a blank heading."""
    if len(columns) < 2:
        return {}
    with ZipFile(path) as z:
        if member not in z.namelist() or z.getinfo(member).file_size > 4 * 1024 ** 2:
            return {}
        xml = z.read(member)
    if b"mergeCell" not in xml or b"<!" in xml or b"\0" in xml:
        return {}
    spans = {}
    for el in ET.fromstring(xml).iterfind("./{*}mergeCells/{*}mergeCell"):
        ref = el.get("ref", "")
        if not re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]*:[A-Z]{1,3}[1-9][0-9]*", ref):
            continue
        left, top, right, bottom = range_boundaries(ref)
        if top == bottom and top <= 12 and left < right <= 16384:
            spans.setdefault(top, []).append((left - 1, right - 1, ref))
    return spans


def _forced_difference(x, y, limit):
    """The detector rounds to four places. Prove both limits under *every* pairing.

    Every match has a difference from the Cartesian product of the levels.
    Sorting both lists minimises the spread of paired differences. If that
    spread is more than a rounding bin, no permutation gives one rounded level.
    """
    if len(x) != len(y) or not x:
        return False
    left, right = set(x), set(y)
    if (
        max(len(left), len(right)) > limit
        or len({a - b for a in left for b in right}) > limit
    ):
        return False
    aligned = [a - b for a, b in zip(sorted(x), sorted(y))]
    return max(aligned) - min(aligned) > 1e-4 + 8 * max(
        math.ulp(z) for z in (*left, *right, *aligned)
    )


def _profiles(rows, columns, spans=None):
    """One bounded pass. No forward filling through new headers or mixed tables."""
    samples = {i: [] for i in columns}
    headers = {}
    grouped = {}
    for num, row in enumerate(rows, 1):
        for l, r, ref in (spans or {}).get(num, ()):
            if (
                l >= len(row)
                or not isinstance(row[l], str)
                or not row[l].strip()
                or row[l].startswith("=")
                or len(row[l]) > 140
            ):
                continue
            for i in columns.intersection(range(l, r + 1)):
                if i in samples and not samples[i]:
                    grouped[i] = (num, ref, row[l])
        for i in list(samples):
            if i >= len(row) or row[i] is None or row[i] == "":
                continue
            v = row[i]
            if isinstance(v, str):
                if samples[i] or num > 12 or len(v) > 140 or v.startswith("="):
                    del samples[i]
                else:
                    headers[i] = (num, v)
            elif (i not in headers and i not in grouped) or type(v) not in (int, float):
                del samples[i]
            else:
                samples[i].append((num, v))
    result = {}
    for i, pairs in samples.items():
        values = [v for _, v in pairs]
        line, name = headers.get(i, (0, ""))
        role = _role(name, values)
        if (
            not role
            and i in grouped
            and values
            and len(set(values)) <= 6
            and all(math.isfinite(x) and abs(x) < 2 ** 53 for x in values)
        ):
            line, ref, title = grouped[i]
            name = f"{get_column_letter(i+1)} under {ref} ({title})"
            role = "grouped"
        if role:
            result[i] = (
                role,
                line,
                name,
                [n for n, _ in pairs],
                values,
                set(values) if role != "index" else None,
            )
    return result


def _csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.reader(
            stream, delimiter="\t" if path.suffix.lower() == ".tsv" else ","
        ):
            yield [int(s) if re.fullmatch(r"\d{1,15}", s) else s for s in row]


def _context(h, profiles):
    d = h["details"]
    kind = d["kind"]
    if kind not in MARGINAL:
        return
    first, last = _span(d["block"]["rows"])
    labels = []
    used = []
    grouped = []
    for i in _columns(d):
        if i not in profiles:
            return
        role, line, name, positions, values, levels = profiles[i]
        if line >= first or (role == "index") != (kind == "arithmetic_progression"):
            return
        start, end = bisect_left(positions, first), bisect_right(positions, last)
        if end - start < d["n"]:
            return
        if role == "grouped":
            if (
                kind != "small_diff_set"
                or end - start != d["n"]
                or last - first + 1 != d["n"]
            ):
                return
            grouped.append(values[start:end])
        if role == "index":
            # Missing rows are not IDs. Monotonic integer endpoints prove that
            # the non-blank labels within this specific hit have no gaps.
            if (
                end - start != d["n"]
                or abs(d["step"]) != 1
                or values[end - 1] - values[start] != (d["n"] - 1) * d["step"]
            ):
                return
        elif kind == "small_diff_set":
            used.append((positions, start, end, levels))
        # With two states at least half must match. The same reasoning
        # does not apply to a dominant grade or to a last-digit alert.
        elif (
            role != "binary"
            or levels != {0, 1}
            or d["n"] < 7
            or end - start != d["n"]
            or d["dup_value"] not in levels
        ):
            return
        labels.append(
            name
            if role == "grouped"
            else f"{get_column_letter(i+1)}{line} ({name}, {role})"
        )
    if used:
        # Match the detector's exact ceiling. Only set aside differences
        # that are necessarily few for these two observed code ranges,
        # even if every possible pairing of the levels had occurred.
        left, right = (item[3] for item in used)
        possible = {x - y for x in left for y in right}
        if d["n"] < 8 or len(possible) > min(6, d["n"] // 3):
            return
        if grouped:
            if len(grouped) != 2 or not _forced_difference(
                *grouped, min(6, d["n"] // 3)
            ):
                return
            return (
                "category",
                "The available values force a short list of differences even if the rows are rearranged. "
                + ", ".join(labels),
                None,
            )
        if last - first + 1 != d["n"]:
            a, b = (set(rows[start:end]) for rows, start, end, _ in used)
            if len(a & b) != d["n"]:
                return
    message = {
        "arithmetic_progression": "Consecutive identifiers",
        "small_diff_set": "Differences between category codes take few values",
        "within_col_value_duplication": "At least half the entries must share one of two codes",
    }[kind]
    return (
        "index" if role == "index" else "category",
        message + " — " + ", ".join(labels),
        None,
    )


_GRID = re.compile(
    r"(?:x:\s*)?(?:(?:2θ|2 theta)(?:\s*\(?\s*(?:degree|degrees|°|deg)\s*\)?)?|"
    r"wavelength\s*\((?:nm|μm)\)|(?:binding )?energy\s*\(ev\)|distance\s*\((?:nm|μm|mm|cm)\)|"
    r"frequency\s*\((?:hz|khz|mhz)\)|time\s*\((?:s|ms|sec|min|minutes|h|hrs|hours)\)|days?|hours?)"
)


def _grid_name(d):
    return d["kind"] == "arithmetic_progression" and _GRID.fullmatch(
        _normalize(d.get("col", ""))
    )


def _identifier(title):
    return bool(
        re.search(
            r"(?:^|[\s_.-])(?:id|no\.?|identifier|index|code|number|#)$",
            _normalize(str(title)),
        )
    )


def _coded_header(value):
    # Counts can show forced coincidences too. This is never a reason to
    # discount the concentration of values or a low diversity on its own.
    if not isinstance(value, str) or len(value) > 140 or value.startswith("="):
        return False
    title = _normalize(value).replace("_", " ")
    return bool(
        re.fullmatch(
            r"(?:total [a-z ]+ (?:number|count)|no\. [a-z ]+ (?:in|per) [a-z ]+|"
            r"(?:(?:true|predicted|reader \d+|patient|study|treatment) )?(?:grade|group|class|arm|category|stage|status|event|sex|gender|pi ?rads(?: score)?|magnification level|censorship|is female)|"
            r"(?:[a-z]+ )?group\s*\(0\s*=.+1\s*=.+\))",
            title,
        )
    )


def _axis(d, rows):
    """Require a named grid, independent response and literal values at source precision."""
    i = d["col_idx"]
    first, last = _span(d["block"]["rows"])
    if (
        d["n"] < 5
        or last - first + 1 != d["n"]
        or not d["step"]
        or i + 2 > _span(d["block"]["cols"])[1]
    ):
        return
    header = rows.get(first - 1, ())
    if len(header) <= i + 1 or not all(
        isinstance(c, str) and c.strip() and not c.startswith("=")
        for c in header[i : i + 2]
    ):
        return
    if _identifier(header[i + 1]):
        return
    if _normalize(header[i]) != _normalize(d["col"]) or _GRID.fullmatch(
        _normalize(header[i + 1])
    ):
        return
    x = []
    y = []
    for j in range(first, last + 1):
        r = rows.get(j, ())
        if len(r) <= i + 1 or any(
            type(v) not in (int, float) or not math.isfinite(v) for v in r[i : i + 2]
        ):
            return
        x.append(r[i])
        y.append(r[i + 1])
    # Allow floating-point subtraction error only. Preserve constant and
    # linear response columns and gaps for human review.
    def grid(v, step):
        eps = 8 * max(math.ulp(a) for a in v)
        return abs(step) > eps and all(
            abs((b - a) - step) <= eps for a, b in zip(v, v[1:])
        )

    if len(set(y)) < 3 or grid(y, y[1] - y[0]) or not grid(x, d["step"]):
        return
    return (
        "axis",
        f"{get_column_letter(i+1)}{first-1} ({header[i]}) is a regular grid beside {header[i+1]}. The neighbouring values vary.",
        None,
    )


def _sample_pair(d):
    return (
        d["kind"] == "identical_column"
        and d["n"] >= 5
        and all(
            _normalize(d.get(k, "")) in {"n", "sample size"} for k in ("col_a", "col_b")
        )
    )


def _sample_sizes(d, rows):
    """Require parallel mean, uncertainty and N headings and a constant count."""
    first, last = _span(d["block"]["rows"])
    cols = _columns(d)
    if min(cols) < 2 or abs(cols[0] - cols[1]) < 3 or last - first + 1 != d["n"]:
        return

    def triplet(row, i):
        if i >= len(row):
            return False
        a, b, c = (_normalize(str(x)).replace(".", "") for x in row[i - 2 : i + 1])
        return (
            a in {"mean", "average"}
            and b in {"sd", "sem", "std", "standard deviation", "standard error"}
            and c in {"n", "sample size"}
        )

    for line in [first - 1, first - 2]:
        if all(triplet(rows.get(line, ()), i) for i in cols):
            break
    else:
        return
    codes = set()
    for row_id in range(line + 1, last + 1):
        row = rows.get(row_id, ())
        for i in cols:
            if i >= len(row) or any(
                type(v) not in (int, float) or not math.isfinite(v)
                for v in row[i - 2 : i + 1]
            ):
                return
            n = row[i]
            if row[i - 1] < 0 or n < 1 or n != int(n):
                return
            codes.add(n)
    if len(codes) == 1:
        cells = " and ".join(f"{get_column_letter(i+1)}{line}" for i in cols)
        return (
            "sample_size",
            f"Both N columns report {int(next(iter(codes)))} alongside the mean and its uncertainty ({cells}). Check the measurements separately.",
            None,
        )


def _equal_columns(hits, sheet, rows, decisions, groups):
    """Link full, exact column matches on the same rows. Never group a rounded or partial match."""
    by_span = defaultdict(list)
    referenced = {parent for _, _, parent in decisions.values() if parent}
    for h in hits:
        if h["id"] in referenced:
            continue
        d = h["details"]
        if d["kind"] != "identical_column" or h["id"] in decisions:
            continue
        first, last = _span(d["block"]["rows"])
        if last - first + 1 == d["n"]:
            by_span[first, last].append(h)
    for (first, last), tests in by_span.items():
        if len(tests) < 2:
            continue
        indexes = {i for h in tests for i in _columns(h["details"])}
        if len(indexes) * (last - first + 1) > MAX_CELLS:
            continue
        signatures = {}
        classes = {}
        for idx in sorted(indexes):
            values = []
            for r in range(first, last + 1):
                line = rows.get(r, ())
                if (
                    idx >= len(line)
                    or type(line[idx]) not in (int, float)
                    or not math.isfinite(line[idx])
                ):
                    break
                values.append(line[idx])
            else:
                classes[idx] = signatures.setdefault(tuple(values), idx)
        equal = defaultdict(list)
        for h in tests:
            a, b = _columns(h["details"])
            if a in classes and b in classes and classes[a] == classes[b]:
                equal[classes[a]].append(h)
        for group in equal.values():
            cols = sorted({k for h in group for k in _columns(h["details"])})
            if len(cols) < 3:
                continue
            # Never present untested pairs as outputs of the detector.
            ids = [h["id"] for h in group]
            ranges = [
                f"{sheet}!{get_column_letter(x+1)}{first}:{get_column_letter(x+1)}{last}"
                for x in cols
            ]
            groups[ids[0]] = dict(
                kind="columns",
                members=ids,
                ranges=ranges,
                columns=len(cols),
                rows=last - first + 1,
            )
            for key in ids[1:]:
                decisions[key] = (
                    "block",
                    f"Part of the same set of {len(cols)} identical columns. Check all column labels.",
                    ids[0],
                )


def _coordinate_role(d):
    # Standard molecular coordinate exports can contain several tables per sheet.
    # Identify a *complete* six-column schema, not any header with the word "number".
    start, end = _span(d["block"]["cols"])
    return (
        end - start == 5
        and d["n"] >= 8
        and (_columns(d), d["kind"])
        in {
            ((start - 1,), "arithmetic_progression"),
            ((start,), "within_col_value_duplication"),
            ((start, start + 1), "small_diff_set"),
        }
    )


def _coordinate_codes(d, rows):
    start, end = _span(d["block"]["cols"])
    first, last = _span(d["block"]["rows"])
    if first < 3 or last - first + 1 != d["n"]:
        return

    def labels(i):
        return [_normalize(str(cell)) for cell in rows.get(i, ())[start - 1 : end]]

    line = labels(first - 2)
    if (
        line[:3] != ["center number", "atomic number", "atomic type"]
        or len(line) < 4
        or not line[3].startswith("coordinates")
        or labels(first - 1)[3:] != ["x", "y", "z"]
    ):
        return
    numbers = set()
    for i in range(first, last + 1):
        values = rows.get(i, ())[start - 1 : end]
        if len(values) != 6 or not all(
            type(x) in (float, int) and math.isfinite(x) for x in values
        ):
            return
        serial, number, code = values[:3]
        if (
            serial != i - first + 1
            or number != int(number)
            or not 1 <= number <= 118
            or code != 0
        ):
            return
        numbers.add(number)
    if len(numbers) < 2:
        return
    if d["kind"] == "arithmetic_progression":
        if d["step"] == 1:
            return (
                "index",
                "Center numbers count the atoms in order. Check the coordinates separately.",
                None,
            )
        return
    if d["kind"] == "within_col_value_duplication" and d["dup_value"] not in numbers:
        return
    if d["kind"] == "small_diff_set" and len(numbers) > min(6, d["n"] // 3):
        return
    return (
        "category",
        "Atomic numbers identify elements. Atomic type is fixed at zero. Check the coordinates separately.",
        None,
    )


def _leading_zero(d, rows):
    """The detector compares ones and tenths. Both are uninformative below 0.1."""
    a, b = d["row_a_idx"] + 1, d["row_b_idx"] + 1
    start, end = _span(d["block"]["cols"])
    n = d["n"]
    if d["rule"] != (
        f"rows {a} and {b}: first decimal digit matches {n}/{n}; "
        f"ones+decimal matches {n}/{n}; coarse 10-step differences 0/{n}"
    ):
        return
    if any(len(rows.get(i, ())) < end for i in (a, b)):
        return
    count = 0
    for x, y in zip(rows[a][start - 1 : end], rows[b][start - 1 : end]):
        if x is None and y is None:
            continue
        # Mirror the small epsilon used by the upstream decimal check.
        if not all(type(z) in (int, float) and abs(z) * 10 + 1e-8 < 1 for z in (x, y)):
            return
        count += 1
    if count == n:
        return (
            "constraint",
            f"In rows {a} and {b}, every compared value is between −0.1 and 0.1. The ones and tenths digits are always zero. Later digits can differ.",
            None,
        )


def _pair_headers(rows, first, cols):
    # Use a direct local heading, or the first line of an export. If there
    # is an intervening label, a formula or a table break, leave it active.
    pairs = []
    for c in cols:
        for i in range(first - 1, max(0, first - 3001), -1):
            line = rows.get(i, ())
            x = line[c] if c < len(line) else None
            if isinstance(x, str):
                pairs.append(x)
                break
            if i > 1 and x is None and not any(v is not None and v != "" for v in line):
                pairs.append(None)
                break
        else:
            pairs.append(None)
    return pairs


def _bound(d, rows, allowance):
    """For named codes or counts, explain a pair count only if the data force it.

    Require integer codes or counts, matching nonempty row pairs and the detector's
    actual count. Any narrower set of differences or even one extra equal row
    could indicate a relationship and stays visible.
    """
    if d["kind"] == ROW_DIGITS:
        return _leading_zero(d, rows)
    if d["kind"] not in ("small_diff_set", "many_equal_pairs"):
        return
    a, b = _columns(d)
    start, end = _span(d["block"]["rows"])
    n = d["n"]
    span = end - start + 1
    if n < 6 or span > allowance[0]:
        return
    allowance[0] -= span
    if not all(_coded_header(v) for v in _pair_headers(rows, start, (a, b))):
        return
    left, right = Counter(), Counter()
    actual = set()
    eq = 0
    for i in range(start, end + 1):
        row = rows.get(i, ())
        if max(a, b) >= len(row):
            return
        x, y = row[a], row[b]
        if any(
            type(z) not in (int, float) or not -(2 ** 24) < z < 2 ** 24 or int(z) != z
            for z in (x, y)
            if z is not None
        ):
            return
        if x is None or y is None:
            continue
        left[x] += 1
        right[y] += 1
        actual.add(y - x)
        eq += int(x == y)
        if max(len(left), len(right)) > 6:
            return
    if sum(left.values()) != n:
        return
    paired = (
        f"Only {n} of {span} rows contain both values. Review missing entries separately. "
        if n != span
        else ""
    )
    if d["kind"] == "small_diff_set":
        if not (n >= 8 and 2 <= len(actual) <= min(6, n // 3)):
            return
        if d["rule"] != f"col[{b}] - col[{a}] only takes {len(actual)} discrete values":
            return
        # With integer values a constant difference is possible iff the
        # frequency distributions match after translating their minima.
        shift = min(right) - min(left)
        if all(right[x + shift] == count for x, count in left.items()):
            return
        if actual != {y - x for x in left for y in right}:
            return
        return (
            "constraint",
            paired
            + f"All {len(actual)} possible differences occur. The count stays within this check’s limits even if the paired values are reordered.",
            None,
        )
    if (
        d["rule"] != f"col[{a}] == col[{b}] in {eq}/{n} rows"
        or not max(6, (n + 1) // 2) <= eq < n
    ):
        return
    # At least A + B - n copies of a shared value must coincide.
    for value, count in left.items():
        if count + right[value] - n == eq:
            return (
                "constraint",
                paired
                + f"The value {int(value)} occurs {count} and {right[value]} times in {n} rows. At least {eq} matches are unavoidable. Exactly {eq} occur.",
                None,
            )


def _paired_counts(hits, sheet, rows, decisions, groups, allowance):
    """Report the number of equal pairs and all differences in a single comparison."""
    pair_tests = defaultdict(dict)
    linked = {parent for _, _, parent in decisions.values() if parent}
    for h in hits:
        d = h["details"]
        if (
            h["id"] in decisions
            or h["id"] in linked
            or d["kind"] not in ("small_diff_set", "many_equal_pairs")
        ):
            continue
        first, last = _span(d["block"]["rows"])
        if d["n"] == last - first + 1 and d["n"] >= 8:
            pair_tests[first, last, _columns(d)][d["kind"]] = h
    for (first, last, cols), tests in pair_tests.items():
        n = last - first + 1
        if len(tests) != 2 or n > allowance[0]:
            continue
        allowance[0] -= n
        a, b = cols
        if any(
            not isinstance(v, str)
            or len(v.strip()) < 2
            or v.startswith("=")
            or (_identifier(v) and not _coded_header(v))
            for v in _pair_headers(rows, first, cols)
        ):
            continue
        diffs = Counter()
        for i in range(first, last + 1):
            row = rows.get(i, ())
            if max(cols) >= len(row):
                break
            x, y = row[a], row[b]
            if any(
                type(z) not in (int, float)
                or not -(2 ** 24) < z < 2 ** 24
                or int(z) != z
                for z in (x, y)
            ):
                break
            diffs[int(y - x)] += 1
        else:
            eq = diffs[0]
            if not (
                max(6, (n + 1) // 2) <= eq < n and 2 <= len(diffs) <= min(6, n // 3)
            ):
                continue
            left = tests["many_equal_pairs"]
            right = tests["small_diff_set"]
            if (
                left["details"]["rule"] != f"col[{a}] == col[{b}] in {eq}/{n} rows"
                or right["details"]["rule"]
                != f"col[{b}] - col[{a}] only takes {len(diffs)} discrete values"
            ):
                continue
            ranges = [
                f"{sheet}!{get_column_letter(c+1)}{first}:{get_column_letter(c+1)}{last}"
                for c in cols
            ]
            leader, child = left["id"], right["id"]
            groups[leader] = dict(
                kind="differences",
                members=[leader, child],
                ranges=ranges,
                rows=n,
                columns=2,
                equal=eq,
                frequencies=[[v, diffs[v]] for v in sorted(diffs)],
            )
            decisions[child] = (
                "block",
                "The same comparison shows all differences, including how many times the two columns match.",
                leader,
            )


def _flat_offsets(hits, sheet, rows, decisions, groups, allowance):
    """Show a cluster of flat lines once. Still ask why the values never vary."""
    edges = defaultdict(list)
    for h in hits:
        d = h["details"]
        if d["kind"] != "constant_offset" or h["id"] in decisions:
            continue
        first, last = _span(d["block"]["rows"])
        if last - first + 1 == d["n"] and d["n"] >= 5:
            edges[first, last].append(h)
    for (first, last), pairs in edges.items():
        if len(pairs) < 2:
            continue
        columns = {i for h in pairs for i in _columns(h["details"])}
        cost = len(columns) * (last - first + 1)
        if cost > allowance[0]:
            continue
        allowance[0] -= cost
        flat = {}
        for c in columns:
            start = rows.get(first, ())
            if (
                c >= len(start)
                or type(start[c]) not in (float, int)
                or not math.isfinite(start[c])
            ):
                continue
            if all(
                len(rows.get(i, ())) > c
                and type(rows[i][c]) in (float, int)
                and rows[i][c] == start[c]
                for i in range(first, last + 1)
            ):
                flat[c] = start[c]
        links = defaultdict(set)
        matched = []
        for h in pairs:
            a, b = _columns(h["details"])
            if a not in flat or b not in flat or flat[a] == flat[b]:
                continue
            if h["details"]["rule"] != f"col[{b}] = col[{a}] + {flat[b]-flat[a]:.6g}":
                continue
            links[a].add(b)
            links[b].add(a)
            matched.append((a, h["id"]))
        while links:
            todo = [next(iter(links))]
            component = set()
            while todo:
                idx = todo.pop()
                if idx in component:
                    continue
                component.add(idx)
                todo.extend(links.pop(idx))
            if len(component) < 3:
                continue
            ids = [k for a, k in matched if a in component]
            cols = sorted(component)
            ranges = [
                f"{sheet}!{get_column_letter(c+1)}{first}:{get_column_letter(c+1)}{last}"
                for c in cols
            ]
            groups[ids[0]] = dict(
                kind="flat",
                members=ids,
                ranges=ranges,
                values=[flat[c] for c in cols],
                rows=last - first + 1,
                columns=len(cols),
            )
            for key in ids[1:]:
                decisions[key] = (
                    "block",
                    "Both columns are constant. Review their values with the other flat columns in this range.",
                    ids[0],
                )


def _inspect(name, sheets, meta, budget, decisions, skipped, groups):
    path = Path(name)
    ext = path.suffix.lower()
    if ext not in (".xlsx", ".xlsm", ".csv", ".tsv"):
        skipped["unsupported source"] += 1
        return
    if path.stat().st_size > MAX_FILE or budget[0] <= 0:
        skipped["review limit"] += 1
        return
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != meta.get("sha256"):
            skipped["unverified source"] += 1
            return
    book = None
    try:
        if ext.startswith(".xls"):
            book = load_workbook(
                path, read_only=True, data_only=False, keep_links=False
            )
        for sheet, hits in sheets.items():
            columns = {i for h in hits for i in _columns(h["details"])}
            columns.update(
                h["details"]["col_idx"] + 1
                for h in hits
                if _grid_name(h["details"]) and h["details"]["col_idx"] < 16383
            )
            columns.update(
                _span(h["details"]["block"]["cols"])[1] - 1
                for h in hits
                if _coordinate_role(h["details"])
            )
            if book is not None:
                info = next(m for m in meta["sheets"] if m["sheet"] == sheet)
                counts = meta[info["member"]]["counts"]
                ws = book[sheet]
                if (
                    ws.sheet_state != "visible"
                    or counts.get("hidden_row")
                    or counts.get("hidden_col")
                ):
                    skipped["hidden cells"] += 1
                    continue
                # Worksheet dimensions are optional. A missing or understated
                # dimension must not turn a prefix into a whole-column decision.
                if ws.max_row and (
                    ws.max_row * (max(columns) + 1) > budget[0] or ws.max_row > 100000
                ):
                    skipped["review limit"] += 1
                    continue
                ws.reset_dimensions()
                rows = ws.iter_rows(max_col=max(columns) + 1, values_only=True)
            else:
                rows = _csv_rows(path)

            context_rows = {}
            include_counts = any(
                h["details"]["kind"]
                in (
                    "identical_column",
                    "small_diff_set",
                    "many_equal_pairs",
                    ROW_DIGITS,
                    "constant_offset",
                )
                or _grid_name(h["details"])
                or _coordinate_role(h["details"])
                for h in hits
            )

            def limited():
                for i, row in enumerate(rows, 1):
                    budget[0] -= max(len(row), len(columns))
                    if budget[0] < 0 or i > 100000:
                        raise ValueError("review limit")
                    if include_counts:
                        context_rows[i] = row
                    yield row

            spans = {}
            if book is not None and any(
                h["details"]["kind"] == "small_diff_set" for h in hits
            ):
                spans = _header_spans(path, info["member"], columns)
            profiles = _profiles(limited(), columns, spans)
            for h in hits:
                d = h["details"]
                decision = (
                    _sample_sizes(d, context_rows)
                    if _sample_pair(d)
                    else _axis(d, context_rows)
                    if _grid_name(d)
                    else (
                        _coordinate_codes(d, context_rows)
                        if _coordinate_role(d)
                        else None
                    )
                    or _context(h, profiles)
                )
                decision = decision or _bound(d, context_rows, budget[1])
                if decision:
                    decisions[h["id"]] = decision
            _equal_columns(hits, sheet, context_rows, decisions, groups)
            _flat_offsets(hits, sheet, context_rows, decisions, groups, budget[1])
            _paired_counts(hits, sheet, context_rows, decisions, groups, budget[1])
    finally:
        if book is not None:
            book.close()


def route(hits, inputs):
    """Return review items, archived originals and counts without renumbering."""
    sources = defaultdict(lambda: defaultdict(list))
    # These records are also the destination of independent detector links.
    # Keep them in the primary ledger even when the numbers are repeated.
    anchors = {
        "replay_index",
        "agreement_index",
        "curve_pair_indices",
        "repeated_prefix",
    }
    available = [
        h
        for h in hits
        if isinstance(h.get("details"), dict)
        and not anchors.intersection(h["details"])
        and "context_unavailable" not in h
        and isinstance(h.get("locations"), (tuple, list))
        and all(isinstance(x, str) for x in h["locations"])
    ]
    candidates = [h for h in available if _candidate(h)]
    decisions = _decisions(candidates)
    for h in candidates:
        if h["id"] not in decisions and (
            h["details"]["kind"] in MARGINAL
            or h["details"]["kind"]
            in ("identical_column", "many_equal_pairs", ROW_DIGITS, "constant_offset")
        ):
            path, sheet = h["locations"]
            sources[path][sheet].append(h)
    groups = {}
    skipped = Counter()
    budget = [MAX_CELLS, [MAX_CELLS]]
    for name, sheets in sources.items():
        try:
            _inspect(name, sheets, inputs[name], budget, decisions, skipped, groups)
        except Exception as exc:
            # An unavailable label, hash or value is never a reason to dismiss a hit.
            skipped[type(exc).__name__] += 1
    from table_blocks import blocks

    rectangles = blocks(available, inputs, decisions, skipped)
    rectangles.update(groups)
    active, archive = [], []
    for h in hits:
        if h["id"] not in decisions:
            active.append(h)
            continue
        why, reason, parent = decisions[h["id"]]
        archive.append(dict(h, routing=why, context_reason=reason, duplicate_of=parent))
    summary = dict(
        blocks=rectangles,
        block=0,
        before=len(hits),
        active=len(active),
        index=0,
        category=0,
        sample_size=0,
        axis=0,
        constraint=0,
        duplicate=0,
        skipped=dict(skipped),
    )
    summary.update(Counter(x["routing"] for x in archive))
    return active, archive, summary


def validate(data, archived):
    """Rebuild decisions from the raw records and verified files, including duplicate links."""
    keys = [h["id"] for h in data["signals"] + data["observations"]]
    if len(keys) != len(set(keys)):
        raise ValueError("Overlapping evidence IDs")
    combined = list(data["signals"])
    for item in archived:
        combined.append(
            {
                k: v
                for k, v in item.items()
                if k not in {"routing", "context_reason", "duplicate_of"}
            }
        )
    combined.sort(key=lambda h: int(h["id"][1:]))
    active, expected, summary = route(combined, data["inputs"])
    if (
        summary != data["coverage"]["table_review"]
        or expected != archived
        or active != data["signals"]
    ):
        raise ValueError("Review decisions cannot be reproduced")
