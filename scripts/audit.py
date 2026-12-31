"""PubAICheck scientific integrity screening. Never modify input files."""

import argparse
import scale_checks
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from importlib.metadata import distributions
from pathlib import Path
from zipfile import ZipFile

BASE = Path(__file__).resolve().parent
V = BASE / "vendor"
sys.path.extend(str(p) for p in (V, V / "integrity"))
import blot_gel_lane_audit
from reporting import TextScreen
from model_review import ModelReview
from formulas import Formulas
from curve_screen import CurveScreen
import claims
import paperconan
import profiles
import raw
import scout
from discovery import Discovery
import vision
from fingerprints import Fingerprints
from linkage import Linkage
from PIL import Image
from reports import publish
from verify import counted, seal

PICTURES = {".png", ".jpeg", ".jpg", ".tiff", ".tif", ".bmp", ".webp"}
TABLES = {".csv", ".tsv", ".xlsx", ".xlsm", ".xls", ".xlsb", ".pdf", ".docx"}


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save(path, obj):
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )


class Audit:
    def __init__(self, args, tmp):
        self.args = args
        self.out = args.out
        self.tmp = tmp
        self.hits = []
        self.scale_leads = []
        self.gaps = []
        self.meta = {}
        self.ids = {}
        self.images = 0
        self.flow = []
        self.readsets = []
        self.curves = {}
        self.matrices = []
        self.cover = {
            "sparse pairs": 0,
            "FCS pairs": 0,
            "FASTQ pairs": 0,
            "sequence_overlap": [],
            "blots": [],
        }
        self.gallery = vision.Gallery(self)
        self.blot_previews = {}
        self.fp = Fingerprints(self)
        self.links = Linkage(self)
        self.discovery = Discovery(self)
        self.marker_inventory = []
        from agreement import Agreement

        self.agreement = Agreement(self)
        self.text_screen = TextScreen(self)
        self.model_review = ModelReview(self)
        self.formulas = Formulas(self)
        self.curve_screen = CurveScreen(self)

    def hit(self, test, locations, details, image=None):
        self.hits.append(
            dict(
                id=f"E{len(self.hits) + 1:05d}",
                test=test,
                locations=locations,
                details=details,
                image=image,
            )
        )

    def skip(self, test, source, reason):
        self.gaps.append(dict(check=test, source=source, reason=reason))

    def attempt(self, test, source, func):
        try:
            return func()
        except (Exception, SystemExit) as e:
            self.skip(test, source, f"{type(e).__name__} {e}")

    def image(self, p, name):
        if p.suffix.lower() in (".tif", ".tiff"):
            self.attempt("TIFF tags", name, lambda: raw.tiff(self, p, name))
        with Image.open(p) as im:
            self.meta[name].update(mode=im.mode, size=list(im.size))
            self.gallery.add(name, im)
            if p.suffix.lower() in (".png",".jpeg",".jpg",".webp"):
                self.attempt("axis endpoints",name,lambda: scale_checks.image_leads(self,name,im))
            if p in self.args.blot and len(self.blot_previews) < 32:
                self.blot_previews[name] = vision.gray(im)
            elif p in self.args.blot:
                self.skip("blot", name, "32 strips already retained for comparison.")
            if self.args.channels and im.mode in ("RGB", "RGBA"):
                for channel, plane in zip("RGB", im.split()[:3]):
                    if plane.getextrema()[0] != plane.getextrema()[1]:
                        self.gallery.add(name + " channel " + channel, plane)
        if p in self.args.blot:
            r = blot_gel_lane_audit.run([str(p)], self.args.lanes, 3.0, 6)
            self.cover["blots"].append(name)
            for x in r["findings"]:
                self.hit(x["method"], [name, x["location"]], x["statistics"])

    def ingest(self, p):
        name = str(p)
        ext = p.suffix.lower()
        stat = p.stat()
        self.meta[name] = m = dict(bytes=stat.st_size, modified_ns=stat.st_mtime_ns)
        if stat.st_size > self.args.max_mb * 1000000:
            raise ValueError("larger than --max-mb, skipped before hashing")
        m["sha256"] = sha(p)
        for k, v in self.meta.items():
            if k != name and v.get("sha256") == m["sha256"]:
                self.hit("identical bytes", [k, name], dict(sha256=m["sha256"]))
                break
        if ext in (".xlsx", ".xlsm", ".xlsb", ".docx", ".pptx"):
            raw.archive_ok(p)
        if p in self.args.claims:
            claims.run(self, p, name)
            return
        if p.name in ("matrix.mtx", "matrix.mtx.gz"):
            if self.args.mode == "deep":
                profiles.run(self, p, name)
            else:
                self.skip(
                    "sparse counts", name, "use deep mode with features and barcodes"
                )
            return
        if p.name in (
            "features.tsv",
            "barcodes.tsv",
            "features.tsv.gz",
            "barcodes.tsv.gz",
        ) and any(
            str(p.parent / t) in self.selected for t in ("matrix.mtx", "matrix.mtx.gz")
        ):
            m["role"] = "sparse matrix companion"
            return
        if ext in (".py", ".ipynb"):
            self.attempt("model code", name, lambda: self.model_review.ingest(p))
            return
        if ext in (".txt",".md"):
            self.attempt("outcome scale",name,lambda: scale_checks.text_leads(self,p))
        if ext in (".txt", ".md", ".tex", ".docx", ".nxml", ".xml"):
            self.attempt("statistical text", name, lambda: self.text_screen.document(p))
        if ext in TABLES:
            if name in self.prepared:
                key,digest=self.prepared[name]
                if digest!=m["sha256"]:raise ValueError("Input changed during table scan")
            else:
                key = f"in{len(self.ids):04d}" + ext
                stage = self.tmp / key
                shutil.copyfile(p, stage)
                if sha(stage) != m["sha256"]:
                    stage.unlink()
                    raise ValueError("file changed during staging")
            self.ids[key] = name
        if ext in (".xlsx", ".xlsm"):
            raw.workbook(self, p, name)
        elif ext in (".xls", ".xlsb"):
            from python_calamine import CalamineWorkbook

            with CalamineWorkbook.from_path(str(p)) as wb:
                for s in wb.sheet_names:
                    self.fp.table(
                        name + "::" + s,
                        wb.get_sheet_by_name(s).to_python(skip_empty_area=False),
                    )
        elif ext in (".csv", ".tsv"):

            def table_statistics():
                with p.open(encoding="utf-8-sig", newline="") as stream:
                    self.text_screen.grid(
                        name,
                        "delimited table",
                        csv.reader(stream, delimiter="\t" if ext == ".tsv" else ","),
                    )

            self.attempt("statistical table", name, table_statistics)
            with p.open(encoding="utf-8-sig", newline="") as f:
                self.fp.table(
                    name, csv.reader(f, delimiter="\t" if ext == ".tsv" else ",")
                )
        elif ext == ".svg":
            import markers

            if self.args.mode == "quick":
                self.skip("marker geometry", name, "use full or deep mode")
            else:
                self.attempt(
                    "marker geometry", name, lambda: markers.svg(self, p, name)
                )
        elif ext == ".pdf":
            raw.pdf(self, p, name)
        elif ext in (".docx", ".pptx"):
            with ZipFile(p) as z:
                raw.media(
                    self, z, name, "word/media/" if ext == ".docx" else "ppt/media/"
                )
            if ext == ".pptx":
                self.skip(
                    "PPTX",
                    name,
                    "embedded images only. Check slide crops, labels and transforms manually",
                )
        elif ext in (".tex", ".txt", ".md", ".xml", ".nxml"):
            m["role"] = (
                "JATS text and structured tables"
                if m.get("article_tables")
                else "statistical text only. Check context manually"
                if m.get("screened_characters")
                else "hash only. Check extraction and source manually"
            )
        elif ext in PICTURES:
            self.image(p, name)
        elif ext == ".fcs" or name.lower().endswith(
            (".fq", ".fastq", ".fq.gz", ".fastq.gz")
        ):
            if self.args.mode != "deep":
                self.skip("raw events or reads", name, "use --mode deep")
            elif ext == ".fcs":
                raw.fcs(self, p, name)
            else:
                raw.reads(self, p, name)
        else:
            self.skip("contents", name, "unsupported format. Hash only")

    def table_process(self):
        d = self.out / "tables"
        cmd = [
            sys.executable,
            "-B",
            "-E",
            "-s",
            "-X", "utf8", "-m",
            "paperconan",
            str(self.tmp),
            "--out",
            str(d),
            "--profile",
            "forensic",
            "--no-html",
        ]
        r = subprocess.run(
            cmd, cwd=V, capture_output=True, encoding='utf-8', timeout=self.args.timeout
        )
        return r

    def pc(self):
        if not self.ids:return
        if self.prepared and set(self.ids.values())!=set(self.prepared):
            raise ValueError("Staged table list changed")
        d=self.out/"tables"
        r=self.worker.result() if self.worker else self.table_process()
        (self.out / "table-engine.log").write_text(r.stdout + r.stderr)
        if not (d / "scan.json").is_file():
            raise RuntimeError("No scan.json. See table-engine.log")
        z = json.loads((d / "scan.json").read_text())
        self.cover["PaperConan"] = {
            "status": z["scan_status"],
            **z["coverage"],
            "omitted": z.get("findings_omitted"),
            "exit": r.returncode,
        }

        # The worksheet parser and table engine can report the same absent
        # cache. Keep both records, but count that coverage limitation once.
        def already_reported(item):
            if (
                not isinstance(item, dict)
                or item.get("reason") != "formula_cache_missing"
            ):
                return False
            file = self.ids.get(item.get("file"))
            sheet = item.get("sheet")
            if not file or not sheet:
                return False
            meta = self.meta[file]
            for info in meta.get("sheets", []):
                if info["sheet"] != sheet:
                    continue
                detail = meta.get(info.get("member"), {})
                if detail.get("counts", {}).get("uncached", 0) != item.get("count"):
                    return False
                if not any(
                    g["check"] == "Excel" and g["source"] == file + "::" + sheet
                    for g in self.gaps
                ):
                    return False
                left = set(detail.get("uncached_sample", []))
                right = set(item.get("cells") or [])
                return bool(left and right and (left <= right or right <= left))
            return False

        limits = z["coverage"].get("limitations") or []
        duplicate = sum(already_reported(v) for v in limits)
        if duplicate:
            self.cover["PaperConan"]["cache_warnings_already_reported"] = duplicate
        if (
            z["scan_errors"]
            or r.returncode
            or z.get("findings_omitted")
            or z["coverage"].get("truncated")
            or len(limits) > duplicate
            or z["coverage"].get("sheets_skipped")
            or z["coverage"].get("blocks_skipped")
        ):
            self.skip(
                "table engine",
                "tables/scan.json",
                "Check coverage, scan errors and omitted entries",
            )
        if not z["coverage"]["blocks_analyzed"]:
            self.skip("table engine", "all tables", "No eligible blocks detected")
        compact = (
            self.attempt(
                "table prefilter",
                "tables/scan.json",
                lambda: paperconan.distill_findings_for_review(z),
            )
            or []
        )
        save(self.out / "prefilter.json", compact)
        self.cover["prefilter"] = dict(
            Counter(str(x.get("prefilter")) for x in compact)
        )
        for i, b in enumerate(z["relations_blocks"]):
            for group in paperconan.BLOCK_FINDING_GROUPS:
                for j, x in enumerate(b.get(group, [])):
                    self.pc_item(
                        x,
                        [self.ids.get(b["file"], b["file"]), b["sheet"]],
                        f"relations_blocks/{i}/{group}/{j}",
                        b["block"],
                        group,
                    )
        for group in (
            "cross_sheet_findings",
            "digit_distribution",
            "decimal_endings",
            "decimal_tail_clusters",
        ):
            for j, x in enumerate(z[group]):
                loc = [
                    self.ids.get(x[k], x[k])
                    for k in ("file_a", "file_b", "file", "label")
                    if x.get(k)
                ]
                self.pc_item(x, loc, f"{group}/{j}", {}, group)

    def pc_item(self, x, loc, ptr, block, group):
        loc = [
            self.ids.get(str(t).split("::")[0], t)
            + (
                "::" + t.split("::", 1)[1]
                if "::" in str(t) and str(t).split("::")[0] in self.ids
                else ""
            )
            if isinstance(t, str)
            else t
            for t in loc
        ]
        detail = {
            k: v
            for k, v in x.items()
            if k
            in (
                "kind",
                "rule",
                "n",
                "p",
                "p_adj",
                "sheet",
                "sheet_a",
                "sheet_b",
                "row_a",
                "row_b",
                "col_a",
                "col_b",
                "col_idx",
                "step",
                "dup_value",
                "slope",
                "intercept",
                "sum",
                "col_a_idx",
                "col_b_idx",
                "row_a_idx",
                "row_b_idx",
                "col",
                "label",
                "prefilter_reason",
                "profile_action",
                "false_positive_context",
            )
        }
        detail.update(pointer="tables/scan.json#/" + ptr, block=block)
        self.hit("table / " + str(x.get("kind", group)), loc, detail)

    def run(self, files):
        from concurrent.futures import ThreadPoolExecutor
        self.worker=None
        self.prepared={}
        with ThreadPoolExecutor(1) as pool:
            tables=[p for p in files if p.suffix.lower() in TABLES]
            if (not self.args.claims and any(p.suffix.lower()==".xlsx" and p.stat().st_size>16000000 for p in tables)
                    and all(p.stat().st_size<=self.args.max_mb*1000000 and p.name not in ("matrix.mtx","matrix.mtx.gz") for p in tables)):
                try:
                    for i,p in enumerate(tables):
                        ext=p.suffix.lower()
                        if ext in (".xlsx",".xlsm",".xlsb",".docx"):raw.archive_ok(p)
                        key=f"in{i:04d}"+ext
                        shutil.copyfile(p,self.tmp/key)
                        self.prepared[str(p)]=(key,sha(self.tmp/key))
                except Exception:
                    for item in self.tmp.glob("in*"):item.unlink()
                    self.prepared.clear()
                else:
                    self.worker=pool.submit(self.table_process)
            self.run_stages(files)

    def run_stages(self,files):
        self.selected = set(map(str, files))
        for p in files:
            self.attempt("ingest", str(p), lambda: self.ingest(p))
        self.fp.finish()
        self.attempt("series groups", "tables", self.links.finish)
        self.attempt("shape discovery", "numeric series", lambda: scout.scout(self))
        replays = self.attempt(
            "generator discovery", "all series", self.discovery.finish
        )
        self.attempt("short column matches", "tables", self.links.order_check.finish)
        self.attempt("nearby headers", "tables", self.links.annotate)
        self.cover["selection"] = dict(
            requested_files=len(files),
            unsupported=[g["source"] for g in self.gaps if g["check"] == "contents"],
            eligible_table_inputs=len(self.ids),
            raw_flow_files=len(self.flow),
            fastq_files=len(self.readsets),
            sparse_matrices=len(self.matrices),
            manual_only=[
                "claim interpretation and independent reproduction",
                "authorship and intent",
                "AI image generation",
                "clinical or biological plausibility",
                "population identity and clinical linkage",
            ],
        )

        self.attempt("PaperConan", "staged tables", self.pc)
        self.attempt("registration", "gallery", self.gallery.scan)
        if self.args.blot:
            from patches import lane_links

            self.attempt("blot lane linkage", "strips", lambda: lane_links(self))
        # Append after the original checks to preserve their IDs and decisions.
        screening = {
            "replays": replays,
            "decoys": self.discovery.controls,
            "interspersed": getattr(self.discovery, "subsets", []),
            "markers": self.marker_inventory,
            "short_prefixes": getattr(self, "short_prefixes", []),
        }
        for key, screen in (
            ("agreement", self.agreement),
            ("text", self.text_screen),
            ("formulas", self.formulas),
            ("profiles", self.curve_screen),
            ("model", self.model_review),
        ):
            screening[key] = self.attempt(key + " screening", "scan", screen.finish)
        if self.args.publication:
            from library import Lookup, publication, summary

            service = (
                Lookup(references=self.args.references) if self.args.lookup else None
            )
            rec = publication(self.args.publication, self.meta, service=service)
            screening["publication"] = rec
            self.cover["publication"] = dict(ids=rec["ids"], status=summary(rec))
            for message in rec.get("errors", []):
                self.skip("publication metadata", self.args.publication, message)
        save(self.out / "screening.json", screening)
        for path, m in self.meta.items():
            if (
                "sha256" in m
                and self.attempt("rehash", path, lambda: sha(Path(path))) != m["sha256"]
            ):
                self.skip(
                    "INVALIDATED",
                    path,
                    "Source changed or unavailable. Discard dependent results and rerun",
                )
        for kind,locations,details in self.scale_leads:
            self.hit("Review / "+kind,locations,details)
        from alert_context import partition
        from table_review import route
        self.hits, observations = partition(self.hits, self.meta)
        self.hits, archived, self.cover["table_review"] = route(self.hits, self.meta)
        observations.extend(archived)
        data = dict(
            observations=observations,
            version="2.0",
            skill_version="0.11.0-dev",
            utc=datetime.now(timezone.utc).isoformat(),
            args=vars(self.args),
            inputs=self.meta,
            staged_aliases=self.ids,
            coverage=self.cover,
            gaps=self.gaps,
            signals=self.hits,
            python=sys.version,
            dependencies={d.name: d.version for d in distributions()},
            code={
                str(p.relative_to(BASE)): sha(p)
                for p in sorted(BASE.rglob("*"))
                if p.is_file()
                and (
                    p.suffix in (".py", ".R", ".txt")
                    or p.name == "terms.json"
                    or p.name
                    in (
                        "run",
                        "check",
                        "compare",
                        "trace",
                        "panels",
                        "reconcile",
                        "present",
                        "batch",
                        "jats",
                        "challenge",
                        "map-groups",
                    )
                )
            },
        )
        save(self.out / "audit.json", data)
        publish(self.out, data, screening)
        seal(self.out)
        print(
            " | ".join(
                (
                    counted(len(self.meta), "file"),
                    counted(len(self.hits), "screening observation"),
                    counted(len(archived), "check linked or saved as context", "checks linked or saved as context"),
                    counted(len(self.gaps), "limitation"),
                    str(self.out / "worklist.html"),
                )
            )
        )


def main():
    if sys.argv[1:2] == ["--library"]:
        from library import main as intake

        return intake(sys.argv[2:])
    p = argparse.ArgumentParser(
        description=__doc__,
        epilog="For bibliography intake use ./scripts/run --library --help",
    )
    p.add_argument("inputs", type=Path, nargs="*")
    p.add_argument(
        "--demo",
        action="store_true",
        help="Generate and review a small synthetic packet inside a new output folder",
    )
    p.add_argument(
        "--out", type=Path, required=True, help="new directory outside inputs"
    )
    p.add_argument("--mode", choices=["quick", "full", "deep"], default="full")
    p.add_argument(
        "--seeds",
        default=None,
        help="Explicit comma-separated seeds replace all defaults, including supplemental software streams",
    )
    p.add_argument(
        "--decoys",
        type=int,
        default=0,
        choices=range(0, 11),
        help="Repeat expanded discovery with N disjoint control grids. Adds runtime. No automatic decisions.",
    )
    p.add_argument("--window", type=int, default=12)
    p.add_argument(
        "--explore-offset",
        type=int,
        help="shape discovery offset, full 512, deep 16384, -1 disables",
    )
    p.add_argument("--offset", type=int, default=8)
    p.add_argument(
        "--atol",
        type=float,
        default=0.0,
        help="absolute tolerance in measurement units",
    )
    p.add_argument("--pages", type=int, default=40)
    p.add_argument(
        "--max-evidence",
        type=int,
        default=80,
        help="maximum number of alignment evidence sheets",
    )
    p.add_argument("--max-images", type=int, default=48)
    p.add_argument("--max-mb", type=int, default=200)
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument(
        "--channels",
        action="store_true",
        help="also compare nonconstant RGB channels of standalone images",
    )
    p.add_argument(
        "--claims",
        type=Path,
        action="append",
        default=[],
        help="integer_mean or percent claims CSV, also supplied as an input",
    )
    p.add_argument(
        "--publication",
        metavar="ID",
        help="Record a DOI, PMID, PMCID or arXiv ID. Offline by default.",
    )
    p.add_argument(
        "--lookup",
        action="store_true",
        help="Look up the public identifier for metadata and notices",
    )
    p.add_argument(
        "--references",
        type=int,
        default=0,
        metavar="N",
        help="With --lookup, check linked notices for up to N cited DOIs (0–100)",
    )
    p.add_argument("--blot", type=Path, action="append", default=[])
    p.add_argument("--lanes", type=int)
    from reader_access import require_source

    a = p.parse_args()
    # User-specified seeds and offsets are always honoured. Supplemental
    # software-default streams are a separate, named search universe.
    a.standard_grid = a.seeds is None
    if a.standard_grid:
        a.seeds = "0,1,2,3,7,10,11,12,21,42,99,100,123,321,777,1000,1234,2020,2021,2022,2023,2024,2025,2026,12345,123456,123456789"
    a.explicit_offset = a.explore_offset is not None
    a.long_offsets = (
        (65536 if a.mode == "deep" else 16384)
        if a.explore_offset is None
        else max(0, a.explore_offset)
    )
    if a.references and not a.lookup or not 0 <= a.references <= 100:
        p.error("--references requires --lookup and a budget between 0 and 100")
    if a.lookup and not a.publication:
        p.error("--lookup requires an explicit public --publication ID")
    if a.publication:
        from library import identifier

        try:
            identifier(a.publication)
        except ValueError as exc:
            p.error(str(exc))
    if a.explore_offset is None:
        a.explore_offset = 16384 if a.mode == "deep" else 512
    if a.decoys and (a.mode == "quick" or a.explore_offset < 0):
        p.error("Decoys require expanded generator discovery")
    if not -1 <= a.explore_offset <= 100000:
        p.error("explore-offset out of bounds")
    try:
        a.seeds = list(dict.fromkeys(map(int, a.seeds.split(","))))
    except ValueError:
        p.error("comma-separated integer seeds required")
    if (
        min(a.seeds) < 0
        or max(a.seeds) > 4294967295
        or not 8 <= a.window <= 200
        or not 0 <= a.offset <= 512
        or len(a.seeds) * (a.offset + 1) * 9 * a.window > 2500000
        or not 0 <= a.atol < 1e30
    ):
        p.error("invalid RNG grid or excessive memory")
    if min(a.pages, a.max_evidence, a.max_images, a.max_mb, a.timeout) < 1:
        p.error("use positive resource limits")
    if a.out.is_symlink():
        p.error("choose a new, unlinked output directory")
    a.out = a.out.resolve()
    if a.demo:
        if a.inputs or a.publication or a.claims or a.blot or a.out.exists():
            p.error(
                "--demo needs a fresh output folder and no external inputs or publication"
            )
        import demo

        os.umask(0o077)
        a.inputs = [demo.generate(a.out)]
        a.out = a.out / "scan"
    paths = set()
    for f in a.inputs:
        if f.is_symlink() or not f.exists():
            p.error(f"absent or linked input {f}")
        f = f.resolve()
        if f.is_dir() and (f == a.out or f in a.out.parents):
            p.error("output inside scanned directory")
        for item in [f] if f.is_file() else f.rglob("*"):
            if item.is_symlink():
                p.error(f"linked input {item}. Provide explicit source files")
            if item.is_file() and item.name != ".DS_Store":
                try:
                    require_source(item)
                except ValueError as exc:
                    p.error(str(exc))
                paths.add(item)
    a.claims = [x.resolve() for x in a.claims]
    if any(x not in paths for x in a.claims):
        p.error("include claims among inputs")
    a.blot = [x.resolve() for x in a.blot]
    if a.blot and (
        not a.lanes
        or not 2 <= a.lanes <= 128
        or any(x not in paths or x.suffix.lower() not in PICTURES for x in a.blot)
    ):
        p.error("specify input blot images and actual --lanes (2–128)")
    if not paths:
        p.error("no files")
    os.umask(0o077)
    if a.out.exists():
        p.error("choose a new --out directory")
    a.out.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as d:
        Audit(a, Path(d)).run(sorted(paths))


if __name__ == "__main__":
    main()
