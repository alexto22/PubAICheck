"""Inspect worksheet expressions as inert tokens. Never evaluate a cell or follow a link."""

from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation

from openpyxl.formula import Tokenizer
from openpyxl.formula.tokenizer import TokenizerError
from openpyxl.formula.translate import Translator, TranslatorError
from openpyxl.utils import coordinate_to_tuple, get_column_letter, range_boundaries

RANDOM = {"RAND", "RANDARRAY", "RANDBETWEEN"}
SUMMARY = {
    "AVERAGE",
    "AVERAGEA",
    "AVERAGEIF",
    "AVERAGEIFS",
    "MEDIAN",
    "STDEV",
    "STDEV.S",
    "STDEV.P",
    "STDEVP",
    "SUM",
    "SUMIF",
    "SUMIFS",
    "VAR",
    "VAR.S",
    "VAR.P",
}
GUIDE = {
    "random function": "Confirm whether these cells are examples, draws, resampling, imputation or display jitter. Trace any dependency to the reported measurements.",
    "summary offset": "Verify background subtraction, calibration, centering, disclosed offsets and the actual plotted cells.",
    "summary scale": "Check dilution, conversion factors, normalization and whether the same rule was applied to comparable groups.",
    "literal among formulas": "Check for a boundary, manually entered standard or legitimate exception. Matching neighbours cannot establish editing history.",
    "decimal conversion": "Decimal scaling can be a unit conversion. Check the original units.",
}


def operand(items, index, step):
    if not 0 <= index < len(items):
        return None
    if (
        step < 0
        and items[index].type == "OPERATOR-POSTFIX"
        and items[index].value == "%"
    ):
        index -= 1
        pct = True
    else:
        pct = False
    if not 0 <= index < len(items):
        return None
    token = items[index]
    if token.type != "OPERAND" or token.subtype != "NUMBER":
        return None
    if step > 0 and index + 1 < len(items) and items[index + 1].value == "%":
        pct = True
    value = Decimal(token.value)
    if not value.is_finite() or abs(value.adjusted()) > 100:
        return None
    return value / 100 if pct else value


def classify(expression):
    """Report adjacent arithmetic, never infer the net effect of a compound formula."""
    tokens = [v for v in Tokenizer(expression).items if v.type != "WHITE-SPACE"]
    stack = []
    functions = set()
    arithmetic = []
    for i, v in enumerate(tokens):
        if v.subtype == "OPEN":
            stack.append(i)
            if v.type == "FUNC":
                functions.add(v.value[:-1].upper().removeprefix("_XLFN."))
        if v.subtype != "CLOSE" or not stack:
            continue
        start = stack.pop()
        if v.type != "FUNC":
            continue
        name = tokens[start].value[:-1].upper().removeprefix("_XLFN.")
        if name not in SUMMARY:
            continue
        for j, step in ((start - 1, -1), (i + 1, 1)):
            if j < 0 or j >= len(tokens) or tokens[j].type != "OPERATOR-INFIX":
                continue
            op = tokens[j].value
            if op not in ("+", "-", "*", "/"):
                continue
            val = operand(tokens, j + step, step)
            if val is None:
                continue
            if op in ("+", "-"):
                if not val and (op == "+" or step > 0):
                    continue
                kind = "summary offset"
            elif val == 1 and (op == "*" or step > 0):
                continue
            elif (
                val > 0
                and val.normalize().as_tuple().digits == (1,)
                and (op == "*" or step > 0)
            ):
                kind = "decimal conversion"
            else:
                kind = "summary scale"
            arithmetic.append(
                dict(
                    kind=kind,
                    function=name,
                    operator=op,
                    literal=str(val),
                    side="right" if step > 0 else "left",
                )
            )
    if functions & RANDOM:
        return "random function", dict(
            functions=sorted(functions & RANDOM), arithmetic=arithmetic
        )
    if arithmetic:
        return next(
            (e["kind"] for e in arithmetic if e["kind"] != "decimal conversion"),
            "decimal conversion",
        ), dict(arithmetic=arithmetic)
    return None, {}


def address(row, col):
    return get_column_letter(col) + str(row)


class Formulas:
    def __init__(self, a):
        self.a = a
        self.sheets = {}
        self.records = []
        self.budget = 50000
        self.visibility = {}
        self.chars = 0

    def observe(self, name, coord, formula, cache):
        sheet = self.sheets.setdefault(name, Counter())
        if self.budget <= 0 or self.chars > 4000000 or len(formula) > 8192:
            sheet["over_limit"] += 1
            return False
        self.chars += len(formula)
        self.budget -= 1
        try:
            kind, evidence = classify(formula)
        except (
            TokenizerError,
            IndexError,
            ValueError,
            InvalidOperation,
            OverflowError,
        ):
            sheet["unparsed"] += 1
            return False
        sheet["inspected"] += 1
        if kind:
            self.record(name, coord, kind, formula, cache, evidence)
        return True

    def record(self, name, coord, kind, formula, cache, evidence):
        sheet = self.sheets[name]
        sheet[kind] += 1
        if len(self.records) >= 3000:
            sheet["record_limit"] += 1
            return
        if sheet.get("delimited_text"):
            evidence["storage"] = (
                "Delimited text resembling a formula. This is not a live Excel cell."
            )
        self.records.append(
            dict(
                source=name,
                cell=coord,
                kind=kind,
                formula=formula,
                stored_value=cache,
                condition=GUIDE[kind],
                **evidence,
            )
        )

    def inspect_xml(self, source, sheet, stream, et):
        """Use the existing worksheet metadata pass. Skip hidden regions and unresolved shared bodies."""
        counts = Counter()
        examples = []
        uncached = []
        name = source + "::" + sheet.title
        coverage = self.sheets[name] = Counter()
        hidden_rows, hidden_cols = set(), set()
        show = sheet.sheet_state == "visible"
        shared = {}
        expressions = {}
        constants = {}
        hidden_row = False
        cells = 0
        for event, e in et.iterparse(stream, events=("start", "end")):
            kind = e.tag.rsplit("}", 1)[-1]
            if event == "start":
                if kind == "row":
                    hidden_row = e.get("hidden") in ("true", "1")
                    if hidden_row:
                        counts["hidden_row"] += 1
                        hidden_rows.add(int(e.get("r", "0")))
                if kind == "col" and e.get("hidden") in ("true", "1"):
                    counts["hidden_col"] += 1
                    hidden_cols.update(
                        range(
                            max(1, int(e.get("min", "1"))),
                            min(16384, int(e.get("max", "16384"))) + 1,
                        )
                    )
                continue
            if kind == "row":
                e.clear()
                continue
            if kind != "c":
                continue
            cells += 1
            formula = e.find("{*}f")
            coord = e.get("r")
            cache = e.findtext("{*}v")
            if formula is not None:
                counts["formula"] += 1
                if not cache:
                    counts["uncached"] += 1
                    if coord and len(uncached) < 10:
                        uncached.append(coord)
                if len(examples) < 10:
                    examples.append(coord)
            pos = coordinate_to_tuple(coord) if coord else None
            if not show or hidden_row or not pos or pos[1] in hidden_cols:
                if formula is not None:
                    coverage["excluded_hidden_or_unlocated"] += 1
            elif formula is not None:
                expr = ("=" + formula.text) if formula.text else None
                origin = None
                if formula.get("t") == "shared" and formula.get("si") is not None:
                    sid = formula.get("si")
                    try:
                        if (
                            expr is not None
                            and formula.get("ref")
                            and len(expr) <= 8192
                            and self.budget > 0
                        ):
                            box = range_boundaries(formula.get("ref"))
                            if all(v is not None for v in box):
                                shared[sid] = (
                                    coord,
                                    box,
                                    Translator(expr, origin=coord),
                                )
                        elif expr is None and sid in shared and self.budget > 0:
                            origin, (left, top, right, bottom), trans = shared[sid]
                            if left <= pos[1] <= right and top <= pos[0] <= bottom:
                                expr = trans.translate_formula(coord)
                                coverage["translated_shared"] += 1
                    except (
                        TranslatorError,
                        TokenizerError,
                        ValueError,
                        TypeError,
                        IndexError,
                    ):
                        shared.pop(sid, None)
                if expr is None:
                    coverage["unresolved_shared_or_empty"] += 1
                else:
                    previous = len(self.records)
                    if self.observe(name, coord, expr, cache) and cells <= 500000:
                        expressions[pos] = expr
                    if origin and previous < len(self.records):
                        self.records[-1]["shared_formula_origin"] = origin
            elif e.get("t", "n") == "n" and cache and cells <= 500000:
                constants[pos] = cache
            e.clear()
        self.visibility[name] = (show, hidden_rows, hidden_cols)
        if expressions:
            if cells > 500000:
                coverage["neighbour_limit"] += 1
            self.outliers(name, expressions, constants)
        return dict(
            counts=counts, formula_cells_sample=examples, uncached_sample=uncached
        )

    def outliers(self, name, expressions, constants):
        # Compare formulas translated from opposite neighbours to the same cell.
        for (r, c), expr in expressions.items():
            for dr, dc in ((1, 0), (0, 1)):
                mid = (r + dr, c + dc)
                far = (r + 2 * dr, c + 2 * dc)
                if mid not in constants or far not in expressions:
                    continue
                try:
                    dest = address(*mid)
                    left = Translator(expr, origin=address(r, c)).translate_formula(
                        dest
                    )
                    right = Translator(
                        expressions[far], origin=address(*far)
                    ).translate_formula(dest)
                except (TranslatorError, TokenizerError, ValueError, IndexError):
                    continue
                if left == right and left != expr and left != expressions[far]:
                    self.record(
                        name,
                        dest,
                        "literal among formulas",
                        None,
                        constants[mid],
                        dict(
                            neighbours=[address(r, c), address(*far)],
                            projected_formula=left,
                        ),
                    )
                    del constants[mid]

    def finish(self):
        groups = defaultdict(list)
        for record in self.records:
            if record["kind"] == "decimal conversion":
                continue
            source = record["source"]
            loc = coordinate_to_tuple(record["cell"])
            key = (
                source,
                record["kind"],
                str(record.get("functions")),
                str(record.get("arithmetic")),
            )
            if record["kind"] == "literal among formulas":
                key += loc
            groups[key].append(record)
        for group in groups.values():
            example = group[0]
            label = example["kind"]
            addresses = [r["source"] + "!" + r["cell"] for r in group]
            self.a.hit(
                "formula / " + label,
                addresses,
                dict(
                    label=f"Check {label} in {len(group)} cell"
                    + ("s" if len(group) != 1 else ""),
                    condition=example["condition"],
                    example=example.copy(),
                    occurrences=len(group),
                    note="Inspect each listed expression in screening.json. Grouping is for review only.",
                ),
            )
            for r in group:
                r["signal"] = self.a.hits[-1]["id"]
        for source, counts in self.sheets.items():
            for key in (
                "over_limit",
                "unparsed",
                "unresolved_shared_or_empty",
                "record_limit",
                "neighbour_limit",
            ):
                if counts.get(key):
                    self.a.skip(
                        "formula",
                        source,
                        f"{key} ({counts[key]}). Verify the affected worksheet.",
                    )
        self.a.cover["formulas"] = dict(
            sheets=self.sheets,
            groups=len(groups),
            stored=len(self.records),
            scope="Inspect expressions without evaluating them. Unresolved caches and hidden regions require separate verification.",
        )
        return self.records
