"""Read released Python code as inert text. Trace a few explicit train/test relationships.

Never import a study module, open a path mentioned by it or run a notebook cell.
Only direct, local data flow is supported. A static trace does not prove that a
path ran, that held-out rows overlapped, or that a published estimate used it.
"""

import ast
import json
import warnings
from collections import Counter

TRANSFORMS = {
    "resampling": set(
        "SMOTE ADASYN BorderlineSMOTE SVMSMOTE RandomOverSampler SMOTETomek SMOTEENN".split()
    ),
    "preprocessing": set(
        "StandardScaler MinMaxScaler RobustScaler MaxAbsScaler QuantileTransformer PowerTransformer TfidfVectorizer CountVectorizer SimpleImputer KNNImputer PCA".split()
    ),
    "selection": set(
        "SelectKBest SelectPercentile SelectFpr SelectFdr SelectFwe SelectFromModel RFE RFECV SequentialFeatureSelector".split()
    ),
}
FOLDS = set(
    "KFold RepeatedKFold StratifiedKFold GroupKFold StratifiedGroupKFold TimeSeriesSplit LeaveOneOut".split()
)
METRICS = set(
    "accuracy_score balanced_accuracy_score f1_score precision_score recall_score roc_auc_score precision_recall_curve mean_squared_error mean_absolute_error r2_score classification_report confusion_matrix".split()
)
ADVICE = {
    "resampling": (
        "Verify resampling before the split",
        "Check whether synthetic or repeated observations reached both sets. Reproduce the split before resampling each training fold.",
    ),
    "preprocessing": (
        "Verify a transformation fitted before splitting",
        "Check whether test observations supplied scaling, imputation, vocabulary or projection parameters. Refit in training folds only.",
    ),
    "selection": (
        "Verify feature selection before splitting",
        "Trace selection to the training rows and outcomes. Check whether selection was nested in each training fold.",
    ),
    "training metric": (
        "Check a metric computed on training observations",
        "Training diagnostics are legitimate. Identify the actual held-out evaluation and see which estimate the paper reports.",
    ),
    "validation input": (
        "Check which split guided validation",
        "An intentional validation set can guide model selection. Verify whether the paper claims this same set as an untouched final test or uses a separate test.",
    ),
}
SCOPE = "Textual order and named values only. Verify execution order, actual samples, independent evaluation and the published claim. No study code was run."


def name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Call):
        return name(node.func)
    return ""


def leaves(node):
    if isinstance(node, (ast.List, ast.Tuple)):
        return [n for el in node.elts for n in leaves(el)]
    return [node.id] if isinstance(node, ast.Name) else []


def segments(path):
    if path.stat().st_size > 8_000_000:
        raise ValueError("8 MB Python or notebook file limit")
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".py":
        yield "", text, None
        return
    nb = json.loads(text)
    language = nb.get("metadata", {}).get("language_info", {}).get("name", "python")
    if str(language).casefold() not in ("python", "python3"):
        raise ValueError("Only Python notebook cells are supported")
    if not isinstance(nb.get("cells"), list):
        raise ValueError("Missing notebook cells")
    for i, c in enumerate(nb["cells"], 1):
        if not isinstance(c, dict) or c.get("cell_type") != "code":
            continue
        source = c["source"]
        if isinstance(source, list):
            source = "".join(source)
        if not isinstance(source, str):
            raise ValueError("Expected code cell text")
        yield f"cell {i} · ", source, c.get("execution_count")


class Flow:
    """Propagate simple assignments within straight-line blocks only."""

    def __init__(self, report, held_out=None):
        self.report = report
        self.held_out = held_out
        self.alias = {}
        self.objects = {}
        self.fitted = {}
        self.values = {}
        self.trained = {}
        self.blocked = 0

    def reads(self, node):
        if isinstance(node, ast.Name):
            return self.values.get(node.id, set())
        if isinstance(node, (ast.List, ast.Tuple)):
            return set().union(*(self.reads(el) for el in node.elts))
        if isinstance(node, ast.Call) and self.direct(node) in (
            "predict",
            "predict_proba",
            "decision_function",
            "fit_transform",
            "fit_resample",
            "transform",
        ):
            return self.handle(node)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in ("copy", "reshape", "ravel", "astype", "to_numpy")
        ):
            return self.reads(node.func.value)
        return set()

    def clear(self, key):
        for d in (self.alias, self.objects, self.values, self.trained, self.fitted):
            d.pop(key, None)

    def direct(self, c):
        if not isinstance(c, ast.Call):
            return ""
        return self.alias.get(name(c.func), name(c.func))

    def locate(self, node):
        # Keep the statement's position. Never export arbitrary notebook outputs.
        return self.prefix + "line " + str(node.lineno), self.lines[
            node.lineno - 1
        ].strip()[:240]

    def handle(self, call):
        method = self.direct(call)
        obj = call.func.value if isinstance(call.func, ast.Attribute) else None
        var = obj.id if isinstance(obj, ast.Name) else None
        cls = self.objects.get(var, self.direct(obj))
        where = self.locate(call)
        args = call.args
        keywords = {k.arg: k.value for k in call.keywords}
        x = args[0] if args else keywords.get("X", keywords.get("x"))
        facts = self.reads(x)
        task = next((k for k, v in TRANSFORMS.items() if cls in v), None)
        if method in ("fit_transform", "fit_resample", "fit") and task:
            tag = (task, *where)
            if var:
                self.fitted[var] = (name(x), tag)
            return set() if method == "fit" else facts | {tag}
        if method == "transform" and var in self.fitted:
            original, tag = self.fitted[var]
            return facts | {tag} if original and name(x) == original else facts
        if method == "train_test_split" or (method == "split" and cls in FOLDS):
            combined = set().union(*(self.reads(arg) for arg in args))
            for rule, loc, source in sorted(combined):
                if rule in TRANSFORMS:
                    self.report(rule, (loc, source), where)
            return set()
        if method == "fit":
            if var:
                self.trained[var] = (name(x), where)
            for k in ("validation_data", "eval_set"):
                if k in keywords:
                    for role, loc, source in sorted(self.reads(keywords[k])):
                        if role == "holdout":
                            self.report("validation input", (loc, source), where)
        if (
            method
            in ("score", "evaluate", "predict", "predict_proba", "decision_function")
            and var in self.trained
        ):
            train, source = self.trained[var]
            if self.held_out and any(k == "holdout" for k, _, _ in facts):
                if method in ("score", "evaluate"):
                    self.held_out(source, where)
                else:
                    return {("held-out predictions", *source)}
            if train and train == name(x) and any(k == "train" for k, _, _ in facts):
                if method in ("score", "evaluate"):
                    self.report("training metric", source, where)
                else:
                    return {("training predictions", *source)}
        if method in METRICS:
            args = [*args, *keywords.values()]
            trace = set().union(*(self.reads(arg) for arg in args))
            for rule, loc, source in sorted(trace):
                if (
                    self.held_out
                    and rule == "held-out predictions"
                    and any(k == "holdout" for k, _, _ in trace)
                ):
                    self.held_out((loc, source), where)
                if rule == "training predictions" and any(
                    k == "train" for k, _, _ in trace
                ):
                    self.report("training metric", (loc, source), where)
        if method in ("copy", "reshape", "ravel", "astype", "to_numpy"):
            return self.reads(obj)
        return set()

    def statements(self, body):
        for s in body:
            if isinstance(s, (ast.Import, ast.ImportFrom)):
                for item in s.names:
                    key = item.asname or item.name
                    self.clear(key)
                    self.alias[key] = item.name.split(".")[-1]
                continue
            if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                inner = Flow(self.report, self.held_out)
                inner.alias = self.alias.copy()
                inner.prefix, inner.lines = self.prefix, self.lines
                inner.statements(s.body)
                self.blocked += inner.blocked
                self.clear(s.name)
                continue
            if isinstance(s, (ast.For, ast.AsyncFor)) and isinstance(s.iter, ast.Call):
                self.handle(s.iter)
            if not isinstance(s, (ast.Assign, ast.AnnAssign, ast.Expr, ast.Return)):
                if isinstance(
                    s,
                    (
                        ast.If,
                        ast.While,
                        ast.For,
                        ast.AsyncFor,
                        ast.Try,
                        ast.TryStar,
                        ast.With,
                        ast.AsyncWith,
                        ast.Match,
                    ),
                ):
                    # Do not propagate identifiers across an unknown branch.
                    self.values.clear()
                    self.trained.clear()
                    self.fitted.clear()
                    self.objects.clear()
                    self.blocked += 1
                for target in ast.walk(s):
                    if isinstance(target, ast.Name) and isinstance(
                        target.ctx, (ast.Store, ast.Del)
                    ):
                        self.clear(target.id)
                continue
            value = s.value
            if value is None:
                continue
            is_call = isinstance(value, ast.Call)
            result = self.handle(value) if is_call else self.reads(value)
            targets = (
                s.targets
                if isinstance(s, ast.Assign)
                else [s.target]
                if isinstance(s, ast.AnnAssign)
                else []
            )
            for target in targets:
                names = leaves(target)
                method = self.direct(value)
                for index, key in enumerate(names):
                    self.clear(key)
                    self.values[key] = result
                    if is_call and method == "fit" and value.args and len(names) == 1:
                        self.trained[key] = (name(value.args[0]), self.locate(value))
                    elif (
                        is_call
                        and method == "train_test_split"
                        and len(names) == 2 * len(value.args)
                    ):
                        self.values[key] = {
                            ("holdout" if index % 2 else "train", *self.locate(value))
                        }
                    elif is_call and (
                        method in FOLDS
                        or any(method in kinds for kinds in TRANSFORMS.values())
                    ):
                        self.objects[key] = method

    def inspect(self, prefix, text):
        if len(text) > 600000 or len(text.splitlines()) > 15000:
            raise ValueError("Split long code sections for manual review")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(text)
        if sum(1 for _ in ast.walk(tree)) > 85000:
            raise ValueError("Code structure limit")
        self.prefix = prefix
        self.lines = text.splitlines()
        self.statements(tree.body)


class ModelReview:
    def __init__(self, a):
        self.a = a
        self.records = []
        self.stats = Counter()
        self.remaining = 2_000_000

    def ingest(self, path):
        key = str(path)
        seen = set()
        alternatives = {}
        first = len(self.records)

        def held_out(source, use):
            candidates = alternatives.setdefault(source, [])
            if use not in candidates and len(candidates) < 5:
                candidates.append(use)

        def record(rule, source, use):
            if (rule, source, use) in seen:
                return
            seen.add((rule, source, use))
            if len(self.records) >= 500:
                self.stats["limit"] = 1
                return
            label, condition = ADVICE[rule]
            self.records.append(
                dict(
                    source=key,
                    kind=rule,
                    label=label,
                    condition=condition,
                    steps=[
                        dict(location=loc, statement=statement)
                        for loc, statement in (source, use)
                    ],
                    review_only=True,
                )
            )

        flow = Flow(record, held_out)
        previous = None
        unordered = False
        count = 0
        blocks = 0
        for prefix, source, index in segments(path):
            count += 1
            if count > 1000 or self.remaining < len(source):
                self.a.skip(
                    "model code",
                    key,
                    "1,000 cells per file or 2 million total characters",
                )
                break
            if prefix and (
                type(index) is not int or previous is not None and index <= previous
            ):
                unordered = True
            previous = index if type(index) is int else None
            self.remaining -= len(source)
            try:
                flow.inspect(prefix, source)
                self.stats["sections"] += 1
            except (SyntaxError, ValueError, OverflowError, RecursionError):
                self.stats["unreadable"] += 1
                self.a.skip(
                    "model code",
                    key,
                    "Skipped unparsed or oversized "
                    + (prefix.split(" · ")[0] or "script"),
                )
                blocks += flow.blocked
                flow = Flow(record, held_out)
        for row in self.records[first:]:
            if row["kind"] != "training metric":
                continue
            start = row["steps"][0]
            other = alternatives.get((start["location"], start["statement"]), [])
            if other:
                row["holdout_context"] = [
                    dict(location=loc, statement=statement) for loc, statement in other
                ]
                self.stats["with_held_out_evaluation"] += 1
        if not count:
            self.a.skip("model code", key, "No Python cells found")
        if unordered:
            self.a.skip(
                "model code",
                key,
                "Notebook execution order missing or inconsistent. Verify the run independently.",
            )
        blocks += flow.blocked
        if blocks:
            self.a.skip(
                "model code",
                key,
                f"{blocks} control-flow blocks outside simple static tracing",
            )
        self.a.meta[key]["role"] = "Static Python review only. " + SCOPE
        self.stats["files"] += 1

    def finish(self):
        if self.stats["limit"]:
            self.a.skip(
                "model code",
                "scan",
                "500 static traces. Inspect remaining code manually.",
            )
        for row in self.records:
            self.a.hit(
                "model / " + row["kind"],
                [row["source"] + " · " + step["location"] for step in row["steps"]],
                row.copy(),
            )
            row["signal"] = self.a.hits[-1]["id"]
        self.a.cover["model code"] = dict(
            self.stats, groups=len(self.records), scope=SCOPE
        )
        return self.records
