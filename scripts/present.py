"""Create a private illustrated reader report from linked, reviewed findings."""

import argparse
import json
import os
import re
import tempfile
from contextlib import ExitStack
from datetime import date
from pathlib import Path

from reader_access import require_source
from zipfile import ZipFile

import openpyxl
import pypdfium2 as pdf
from evidence_slides import Deck, ink, mut, nav, teal
from issues import require, validate
from PIL import Image
from priorities import reader_items, route
from reportlab.pdfbase import pdfmetrics as fm
from verify import review_rows, sha, verify


def wrap(t, z, width, face="A", lines=2):
    result = []
    for para in t.splitlines():
        words = para.split()
        row = ""
        for word in words:
            test = (row + " " + word).strip()
            if row and fm.stringWidth(test, face, z) > width:
                result.append(row)
                row = word
            else:
                row = test
        if row:
            result.append(row)
    require(
        0 < len(result) <= lines
        and all(fm.stringWidth(a, face, z) <= width for a in result),
        f"Text needs editing for a readable slide ({lines} lines maximum): {t}",
    )
    return "\n".join(result)


def sentence(deck, x, y, t, width=880, size=16, face="A", color=ink, lines=2):
    for z in range(size, 13, -1):
        try:
            v = wrap(t, z, width, face, lines)
        except ValueError:
            if z == 14:
                raise
            continue
        deck.txt(x, y, v, z, face, color, width)
        return y + z * 1.27 * len(v.splitlines())


def title(deck, label, headline):
    require(
        len(label.splitlines()) == 1 and len(headline.splitlines()) == 1,
        "Use a single line for labels and headlines",
    )
    size = next(
        (j for j in range(31, 23, -1) if fm.stringWidth(headline, "B", j) <= 876), None
    )
    if size is None:
        question, sep, answer = headline.partition("? ")
        if sep and answer.strip():
            lines = [question + "?", answer.strip()]
        else:
            words = headline.split()
            require(len(words) >= 2, "Shorten headline")
            parts = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
            lines = min(parts, key=lambda pair: max(fm.stringWidth(s, "B", 23) for s in pair))
        require(all(fm.stringWidth(line, "B", 23) <= 876 for line in lines),
                "Shorten headline to fit two lines")
        deck.txt(40, 17, label, 12, "B", teal)
        deck.txt(39, 45, "\n".join(lines), 23, "B", nav)
        return
    deck.txt(40, 32, label, 12, "B", teal)
    deck.txt(39, 73, headline, size, "B", nav)


def resolve_file(spec, folder, scanned, registry):
    require_source(spec["file"], spec.get("access", ""))
    path = Path(spec["file"])
    p = (folder / path).resolve()
    require(
        p.is_file() and not (folder / path).is_symlink(),
        "Missing or linked exhibit " + str(p),
    )
    h = sha(p)
    require(
        h in scanned or (spec.get("sha256") == h and spec.get("origin", "").strip()),
        "Unscanned exhibit needs a pinned sha256 and origin",
    )
    registry[str(p)] = h
    return p


def table_rows(spec, path):
    cells = spec["rows"]
    require(
        2 <= len(cells) <= 10 and 2 <= len(cells[0]) <= 9,
        "Use a compact comparison of 2 to 10 rows",
    )
    require(all(len(r) == len(cells[0]) for r in cells), "Ragged table")
    values = {}
    wanted = set()
    for row in cells:
        for v in row:
            require(
                isinstance(v, str) and "\n" not in v,
                "Use literal labels or @B35 references",
            )
            if v.startswith("@"):
                require(
                    re.fullmatch("@[A-Z]{1,3}[1-9][0-9]{0,6}", v),
                    "Invalid worksheet cell",
                )
                wanted.add(v[1:])
    if wanted:
        from openpyxl.utils import coordinate_to_tuple

        require(
            path is not None and path.suffix.lower() in (".xlsx", ".xlsm"),
            "Specify an original workbook for referenced cells",
        )
        with ZipFile(path) as z:
            require(
                len(z.infolist()) <= 15000
                and sum(m.file_size for m in z.infolist()) <= 500000000,
                "Workbook exceeds safety cap",
            )
        rs, cs = zip(*(coordinate_to_tuple(i) for i in wanted))
        require(
            max(cs) <= 16384
            and max(rs) <= 1048576
            and (max(cs) - min(cs) + 1) * (max(rs) - min(rs) + 1) <= 2000000,
            "Use a smaller excerpt",
        )
        with ExitStack() as stack:
            b = openpyxl.load_workbook(
                path, read_only=True, data_only=True, keep_links=False
            )
            stack.callback(b.close)
            sheet = b[spec["sheet"]]
            for row in sheet.iter_rows(
                min_row=min(rs), max_row=max(rs), min_col=min(cs), max_col=max(cs)
            ):
                for c in row:
                    if getattr(c, "coordinate", None) in wanted:
                        require(
                            c.data_type != "e" and c.value is not None,
                            "Missing value at " + c.coordinate,
                        )
                        x = c.value
                        if type(x) == float and x.is_integer():
                            x = int(x)
                        values["@" + c.coordinate] = str(x)
        require(
            len(values) == len(wanted), "Missing cell or empty formula cache in exhibit"
        )
    return [[values.get(v, v) for v in row] for row in cells]


def picture(deck, spec, path, x, y, w, h):
    with Image.open(path) as src:
        box = spec.get("box") or [0, 0, *src.size]
    l, t, r, b = box
    require(0 <= l < r and 0 <= t < b, "Invalid image box")
    width = min(w, h * (r - l) / (b - t))
    height = width * (b - t) / (r - l)
    deck.excerpt(
        path,
        box,
        x + (w - width) / 2,
        y + (h - height) / 2,
        width,
        circles=spec.get("circles", ()),
        outlines=spec.get("outlines", ()),
    )


def render(deck, case, page, folder, scanned, exhibits, review_root=None):
    from counterevidence import validate_check
    validate_check(case,review_root)
    q = case["decision"]
    label = page["label"].strip()
    require(label and "TODO" not in label, "Add the actual article, panel and group")
    if route(case) == "Clarification":
        label = "OPEN QUESTION    /    " + label
    title(deck, label, q["headline"])
    sentence(deck, 40, 104, case["observation"], size=17)
    pictures = page.get("images", [])
    table = page.get("table")
    require(
        (table and len(pictures) <= 1) or (not table and 1 <= len(pictures) <= 2),
        "Choose a table, a pair of images, or an image plus table",
    )
    for j, pic in enumerate(pictures):
        pos = 40 if j == 0 else 490
        w = 340 if table else 430 if len(pictures) == 2 else 880
        path = resolve_file(pic, folder, scanned, exhibits)
        deck.txt(pos, 153, pic["caption"], 13, "B", mut, w)
        picture(deck, pic, path, pos, 160, w, 187)
    if table:
        x = 400 if pictures else 40
        w = 920 - x
        origin = (
            resolve_file(table, folder, scanned, exhibits) if "file" in table else None
        )
        data = table_rows(table, origin)
        caption = table["caption"].strip()
        require(caption, "Identify the source or calculation")
        deck.txt(x, 153, caption, 13, "B", mut, w)
        widths = table.get("widths")
        require(
            len(widths) == len(data[0]) and min(widths) > 20 and sum(widths) <= w,
            "Check column widths against available space",
        )
        highlights = {tuple(a) for a in table.get("highlight", [])}
        require(
            all(0 < r < len(data) and 0 <= c < len(widths) for r, c in highlights),
            "Highlight only visible data",
        )
        gap = min(33, 186 / len(data))
        size = min(16, int(gap * 0.72))
        while size > 12 and any(
            fm.stringWidth(
                val,
                "B" if (i, j) in highlights or not i else "A",
                size if i else size - 1,
            )
            > widths[j] - 15
            for i, row in enumerate(data)
            for j, val in enumerate(row)
        ):
            size -= 1
        deck.grid(
            x,
            160,
            widths,
            data,
            z=size,
            gap=gap,
            left=table.get("left", [0]),
            highlight=highlights,
        )
    # The next investigative step belongs in the private working brief.
    sentence(deck, 40, 380, q["countercheck"] + " " + case["limits"], size=15, lines=2)
    sentence(deck, 40, 449, q["why"], size=18, face="B", color=teal, lines=2)
    source_links = []
    for src in page.get("links", []):
        require(src["key"] in case["sources"], "Missing linked evidence source")
        source_links.append((src["text"], case["sources"][src["key"]]["record"]))
    if not source_links:
        caption = page.get("locator", case["location"])
        deck.foot("", caption)
    else:
        deck.takeaway("", source_links)


def draw_scope(deck, plan, stats):
    title(deck, "REVIEW SCOPE    /    " + plan["date"], "What the review covers")
    for y, head, key in [
        (116, "Material checked", "scope"),
        (230, "Limits on the conclusion", "limitations"),
    ]:
        deck.txt(40, y, head, 17, "B", teal)
        sentence(deck, 40, y + 30, plan[key], size=17, lines=3)
    deck.txt(40, 349, "What went into these pages", 17, "B", teal)
    sentence(deck, 40, 380, stats, size=16, lines=3)
    deck.foot(
        "These checks cannot tell us why a pattern occurred.", plan["title"]
    )


def process(a):
    out = a.scan.resolve()
    errors, warnings, counts = verify(out, issues=a.issues)
    require(not errors, "Review inputs failed verification. " + str(errors))
    doc = json.loads((out / "audit.json").read_text())
    from reader_access import require_reader
    require_reader(doc, json.loads(a.issues.read_text()))
    ledger = review_rows(out, a.issues)
    checkfile = out / "audit.json"
    digest = sha(checkfile)
    marker = sha(a.issues)
    review_sha = sha(out / "review.json")
    validate(a.issues, digest, ledger, False)
    obj = json.loads(a.issues.read_text())
    require(obj["version"] == 2, "Use the v2 linked review")
    core, questions = reader_items(obj, ledger, a.issues.parent)
    eligible = {it["id"]: it for it in [*core, *questions]}
    if a.init_plan:
        require(out not in a.init_plan.resolve().parents, "Store plan outside scan")
        blank = dict(
            title="",
            date="",
            scope="",
            limitations="",
            audit_sha256=digest,
            pages=[
                dict(id=case["id"], label=case["location"], images=[], links=[])
                for case in eligible.values()
            ],
        )
        with a.init_plan.open("x") as f:
            json.dump(blank, f, indent=2)
        return
    target = a.out.resolve()
    require(
        out not in target.parents and not a.out.exists() and not a.out.is_symlink(),
        "Choose a new report directory outside the scan",
    )
    plan_path = a.plan.resolve()
    plan_sha = sha(plan_path)
    plan = json.loads(plan_path.read_text())
    require(plan["audit_sha256"] == digest, "Slide plan does not match audit")
    date.fromisoformat(plan["date"])
    for k in ("title", "scope", "limitations"):
        require(isinstance(plan[k], str) and plan[k].strip(), "Provide a specific " + k)
    chosen = [page["id"] for page in plan["pages"]]
    require(
        len(chosen) == len(set(chosen)) and set(chosen) == set(eligible),
        "Include each eligible finding and open question exactly once",
    )
    require(
        set(chosen[: len(core)]) == {c["id"] for c in core},
        "Start with the findings, then open questions",
    )
    scanned = {v["sha256"] for v in doc["inputs"].values() if v.get("sha256")}
    registry = {}
    pending = counts.get("unreviewed", 0)

    def count(n, noun):
        return f"{n} {noun}" + ("s" if n != 1 else "")

    if eligible:
        sections = []
        if core:
            sections.append(count(len(core), "finding"))
        if questions:
            sections.append(count(len(questions), "open question"))
        status = "These pages cover " + " and ".join(sections) + ". "
    else:
        status = "No finding met the reporting criteria. Other problems may have gone undetected. "
    if ledger:
        status += (
            f"Of {len(ledger):,} machine checks flagged for review, {pending:,} remain open. "
            if pending != 1
            else f"One of {len(ledger):,} machine checks still needs review. "
        )
    manual = sum(
        not i["signals"] and i.get("disposition", "unreviewed") == "unreviewed"
        for i in obj["issues"]
    )
    if manual:
        status += count(manual, "manual observation") + (
            " remains open. " if manual == 1 else " remain open. "
        )
    if doc["gaps"]:
        status += (
            "The technical log lists " + count(len(doc["gaps"]), "coverage limit") + "."
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        folder = Path(temp) / "review"
        deck = Deck(folder, plan["title"], plan.get("fonts"))
        for page in plan["pages"]:
            render(
                deck, eligible[page["id"]], page, plan_path.parent, scanned, registry, a.issues.parent
            )
        draw_scope(deck, plan, status)
        deck.save()
        with (
            pdf.PdfDocument(deck.file) as pdfdoc,
            ZipFile(folder / "Slides.zip") as bundle,
        ):
            require(
                len(pdfdoc) == len(chosen) + 1 == len(bundle.namelist()),
                "Incomplete PDF or PNGs",
            )
            for i, pg in enumerate(pdfdoc, 1):
                require(
                    len(pg.get_textpage().get_text_bounded()) > 20,
                    "Missing reader text",
                )
                name = f"Slide-{i:02d}.png"
                with Image.open(folder / name) as im:
                    require(im.size == (1920, 1080), "Wrong PNG dimensions")
                require(
                    bundle.read(name) == (folder / name).read_bytes(),
                    "PNG archive mismatch",
                )
        require(
            all(sha(Path(k)) == h for k, h in registry.items())
            and sha(a.issues) == marker
            and sha(out / "review.json") == review_sha
            and sha(plan_path) == plan_sha
            and sha(checkfile) == digest,
            "Source changed during rendering",
        )
        record = dict(
            audit=digest,
            issues=marker,
            ledger=review_sha,
            plan=plan_sha,
            sources=registry,
            decisions=chosen,
            warnings=warnings,
            remaining=pending,
            render_code={
                name: sha(Path(__file__).with_name(name))
                for name in ("present.py", "evidence_slides.py", "priorities.py")
            },
            outputs={p.name: sha(p) for p in folder.iterdir()},
        )
        (folder / "provenance.json").write_text(json.dumps(record, indent=2))
        require(not target.exists(), "Output already exists")
        folder.rename(target)
    print(status + " Inspect each rendered page before sharing.")


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scan", type=Path)
    p.add_argument("--issues", type=Path, required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--init-plan", type=Path)
    g.add_argument("--plan", type=Path)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    if bool(a.out) != bool(a.plan):
        p.error("Use --out with --plan only")
    try:
        process(a)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
