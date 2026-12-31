"""Targeted read-only inspection of file contents and metadata."""

import gzip
import hashlib
import io
from zipfile import ZipFile

import numpy as np
from defusedxml import ElementTree as ET
from openpyxl import load_workbook
from PIL import Image


def archive_ok(path):
    with ZipFile(path) as z:
        if (
            len(z.infolist()) > 15000
            or sum(i.file_size for i in z.infolist()) > 500_000_000
        ):
            raise ValueError("archive size limit")
        if len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("ambiguous duplicate member names")


def workbook(a, p, name):
    f = load_workbook(p, read_only=True, data_only=True, keep_links=False)
    meta = a.meta[name]
    meta["sheets"] = []
    try:
        with ZipFile(p) as z:
            meta["external_links"] = sum(
                x.startswith("xl/externalLinks/externalLink") and x.endswith(".xml")
                for x in z.namelist()
            )
            meta["macros"] = "xl/vbaProject.bin" in z.namelist()
            for s in f:
                label = name + "::" + s.title
                item = s._worksheet_path

                def inspect():
                    with z.open(item) as stream:
                        meta[item] = a.formulas.inspect_xml(name, s, stream, ET)
                    if meta[item]["counts"]["uncached"]:
                        from verify import counted

                        missing = counted(
                            meta[item]["counts"]["uncached"], "formula result"
                        )
                        a.skip(
                            "Excel",
                            label,
                            f"{missing} missing from cache. No formula execution. Sample cells · "
                            + ", ".join(meta[item]["uncached_sample"]),
                        )

                a.formulas.visibility[label] = (False, set(), set())
                a.attempt("formula inspection", label, inspect)
                import scale_checks
                a.attempt("baseline denominator",label,lambda: scale_checks.sheet_leads(a,name,s))
                a.attempt(
                    "statistical table", label, lambda: a.text_screen.worksheet(name, s)
                )
                a.attempt(
                    "ordered numbers",
                    label,
                    lambda: a.fp.table(label, s.iter_rows(values_only=True)),
                )
                meta["sheets"].append(
                    dict(
                        sheet=s.title,
                        state=s.sheet_state,
                        rows=s.max_row,
                        columns=s.max_column,
                        member=item,
                    )
                )
            media(a, z, name, "xl/media/")
    finally:
        f.close()


def media(a, z, name, prefix):
    for item in z.namelist():
        if item.startswith(prefix) and not item.endswith("/"):

            def load():
                with Image.open(io.BytesIO(z.read(item))) as im:
                    a.gallery.add(name + "::" + item, im)

            a.attempt("embedded image", name + "::" + item, load)


def fcs(a, p, name):
    import flowio

    fd = flowio.FlowData(str(p), only_text=True)
    if fd.event_count * fd.channel_count > 25_000_000:
        raise ValueError("over 25 million FCS values. Process in bounded batches")
    if int(fd.text.get("nextdata", "0")):
        a.skip("FCS", name, "only first data set read")
    f = flowio.FlowData(str(p))
    channels = [c["pnn"] for c in f.channels.values()]
    a.meta[name].update(
        events=f.event_count,
        channels=channels,
        acquisition={
            k: f.text[k]
            for k in ("date", "btim", "etim", "cyt", "datatype", "byteord")
            if k in f.text
        },
    )
    if len(set(channels)) < len(channels) or len(channels) < 3 or f.event_count < 10:
        raise ValueError("need unique detector names, 3 detectors and 10 events")
    indices = np.argsort(channels)
    data = np.asarray(f.events).reshape(f.event_count, -1)[:, indices].astype("<f8")
    if not np.all(np.isfinite(data)):
        raise ValueError("nonfinite FCS data")
    data[data == 0] = 0
    rows = np.ascontiguousarray(data).view(np.dtype(("V", 8 * len(channels)))).ravel()
    if sum(arr.nbytes for _, _, arr in a.flow) + rows.nbytes > 350_000_000:
        raise ValueError("FCS memory cap")
    for other, cols, v in a.flow:
        if cols != sorted(channels):
            a.skip("FCS pair", [other, name], "detector sets differ")
            continue
        a.cover["FCS pairs"] += 1
        shared, ix, iy = np.intersect1d(v, rows, return_indices=True)
        n = len(shared)
        if n >= 10:
            a.hit(
                "exact multichannel event overlap",
                [other, name],
                dict(
                    shared_unique=n,
                    events=[len(v), len(rows)],
                    channels=sorted(channels),
                    ordered_equal=bool(np.array_equal(v, rows)),
                    example_event_numbers=[
                        [int(x + 1), int(y + 1)] for x, y in zip(ix[:6], iy[:6])
                    ],
                ),
            )
    a.flow.append((name, sorted(channels), rows))


def reads(a, p, name):
    # Hash strings only. Do not write sample reads or instrument identifiers to reports.
    op = gzip.open if p.suffix.lower() == ".gz" else open
    data = set()
    seq = set()
    n = 0
    with op(p, "rb") as f:
        while n < 20000:
            h = f.readline()
            if not h:
                break
            s, plus, q = (f.readline().rstrip() for _ in range(3))
            if (
                not h.startswith(b"@")
                or not plus.startswith(b"+")
                or len(s) != len(q)
                or not s
            ):
                raise ValueError("expected four-line FASTQ")
            data.add(hashlib.sha256(h.split()[0] + b"\0" + s + b"\0" + q).digest())
            seq.add(hashlib.sha256(s).digest())
            n += 1
        if f.readline():
            a.skip("FASTQ", name, "first 20,000 records only")
    if not n:
        raise ValueError("empty FASTQ")
    a.meta[name].update(reads_checked=n, distinct_sequences=len(seq))
    for other, v, t in a.readsets:
        a.cover["FASTQ pairs"] += 1
        shared = len(data & v)
        a.cover["sequence_overlap"].append(
            dict(
                files=[other, name],
                unique_sequences=len(seq & t),
                identical_records=shared,
            )
        )
        if shared >= 10:
            a.hit(
                "FASTQ record overlap",
                [other, name],
                dict(
                    shared_distinct_records=shared, distinct_records=[len(v), len(data)]
                ),
            )
    a.readsets.append((name, data, seq))


def tiff(a, p, name):
    import tifffile

    with tifffile.TiffFile(p) as tf:
        page = tf.pages[0]
        a.meta[name].update(
            pages=len(tf.pages),
            shape=list(page.shape),
            dtype=str(page.dtype),
            tags={
                k: str(page.tags[k].value)[:150]
                for k in (
                    "DateTime",
                    "Software",
                    "XResolution",
                    "YResolution",
                    "ResolutionUnit",
                )
                if k in page.tags
            },
        )
        if len(tf.pages) > 1:
            a.skip(
                "TIFF", name, "first plane only. Check channels, time and Z separately"
            )


def pdf(a, p, name):
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(p))
    try:
        a.meta[name]["pages"] = len(doc)
        for i in range(min(len(doc), a.args.pages)):
            page = doc[i]
            label = name + " page " + str(i + 1)
            try:
                import vectors

                a.attempt(
                    "statistical text",
                    label,
                    lambda: a.text_screen.pdf(page, name, i + 1),
                )

                a.attempt("vector path", label, lambda: vectors.paths(a, page, label))
                if a.args.mode != "quick":
                    import markers
                    a.attempt("marker geometry",label,lambda:markers.pdf_paths(a,page,label))
                if a.args.mode != "quick" or i < 4:
                    pic = page.render(scale=min(2, 1500 / max(page.get_size())))
                    a.gallery.add(label, pic.to_pil().copy())
                else:
                    a.skip("page render", label, "quick limit")
                for j, obj in enumerate(
                    page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE])
                ):
                    loc = f"{label} object {j + 1}"

                    def read():
                        if np.prod(obj.get_px_size()) > 50000000:
                            raise ValueError("over 50 MP")
                        bmp = obj.get_bitmap()
                        a.gallery.add(loc, bmp.to_pil().copy())

                    a.attempt("PDF object", loc, read)
            except Exception as e:
                a.skip("PDF page", label, str(e))
            finally:
                page.close()
        if len(doc) > a.args.pages:
            a.skip("PDF", name, f"first {a.args.pages} pages only")
    finally:
        doc.close()
