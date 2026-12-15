"""Local PDF and PNG layout for reviewed findings. All coordinates use a top origin."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pypdfium2 as pdf
from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

nav, teal, ink, mut, accent = "#102B44", "#006865", "#213B50", "#506678", "#A44320"


class Deck:
    def __init__(self, directory, title, fonts=None):
        directory = Path(directory)
        base = Path("/System/Library/Fonts/Supplemental")
        fonts = fonts or [
            base / ("Arial" + suffix + ".ttf") for suffix in ("", " Bold", " Italic")
        ]
        for face, path in zip("ABI", fonts, strict=True):
            fm.registerFont(TTFont(face, str(path)))
        directory.mkdir(parents=True, exist_ok=False)
        self.out = directory
        self.file = directory / "Evidence.pdf"
        self.c = canvas.Canvas(str(self.file), pagesize=(960, 540))
        self.c.setTitle(title)

    def txt(self, x, y, s, z=17, f="A", col=ink, w=876, right=False):
        for i, line in enumerate(s.split("\n")):
            width = fm.stringWidth(line, f, z)
            left = x - width if right else x
            baseline = y + i * z * 1.27
            if (
                width > w
                or left < 0
                or left + width > 960
                or not z <= baseline <= 540 - z * 0.25
            ):
                raise ValueError(f"Page {self.c.getPageNumber()} text overflow: {line}")
            if any(ord(ch) not in fm.getFont(f).face.charWidths for ch in line):
                raise ValueError(f"Missing glyph in {line!r}. Supply suitable fonts.")
            self.c.setFillColor(HexColor(col))
            self.c.setFont(f, z)
            draw = self.c.drawRightString if right else self.c.drawString
            draw(x, 540 - baseline, line)

    def cover(self, label, title, subtitle, scope):
        self.txt(48, 110, label, 15, "B", teal)
        self.txt(46, 199, title, 49, "B", nav)
        self.txt(48, 335, subtitle, 22)
        self.txt(48, 472, scope, 15, "I", mut)
        self.c.showPage()

    def head(self, label, title):
        self.txt(40, 34, label, 12, "B", teal)
        self.txt(40, 80, title, 31, "B", nav)

    def foot(self, question, source):
        self.txt(40, 466, question, 18, "B", teal)
        self.txt(40, 516, source, 11, "I", mut, 845)
        self.txt(920, 516, str(self.c.getPageNumber()), 12, "B", mut, right=True)
        self.c.showPage()

    def pic(self, path, box, x, y, w, page=1):
        path = Path(path)
        if path.suffix.lower() == ".pdf":
            with pdf.PdfDocument(path) as doc:
                pg = doc[page - 1]
                im = pg.render(scale=3200 / pg.get_width()).to_pil().copy()
        else:
            with Image.open(path) as source:
                im = source.copy()
        if box is not None:
            bounds = tuple(round(i * im.width / 800) for i in box)
            l, t, r, b = bounds
            if not (0 <= l < r <= im.width and 0 <= t < b <= im.height):
                raise ValueError("Crop outside source")
            im = im.crop(bounds)
        h = w * im.height / im.width
        if not (0 <= x < x + w <= 960 and 90 <= y < y + h <= 442):
            raise ValueError("Panel outside evidence area")
        self.c.drawImage(ImageReader(im), x, 540 - y - h, w, h, mask="auto")
        return h

    def table(self, x, y, cols, rows, gap=33, z=16, hi=()):
        if x + sum(cols) > 960 or y + (len(rows) - 1) * gap + 9 > 442:
            raise ValueError("Table exceeds evidence area")
        for j, row in enumerate(rows):
            color = teal if not j else accent if j in hi else nav
            for k, (v, width) in enumerate(zip(row, cols, strict=True)):
                pos = x + (sum(cols[: k + 1]) - 6 if k else 0)
                self.txt(
                    pos,
                    y + gap * j,
                    str(v),
                    z if j else z - 2,
                    "B" if not j or j in hi else "A",
                    color,
                    width - 8,
                    k > 0,
                )
            self.c.setStrokeColor(HexColor("#B6C8CF"))
            self.c.setLineWidth(0.65)
            self.c.line(x, 540 - y - gap * j - 9, x + sum(cols), 540 - y - gap * j - 9)

    def save(self):
        self.c.save()
        with (
            pdf.PdfDocument(self.file) as doc,
            ZipFile(self.out / "Slides.zip", "x", ZIP_DEFLATED) as archive,
        ):
            for j, p in enumerate(doc, 1):
                path = self.out / f"Slide-{j:02}.png"
                p.render(scale=2).to_pil().save(path)
                archive.write(path, path.name)

    def excerpt(self, path, box, x, y, w, *, circles=(), outlines=()):
        """Display original pixels with declared vector marks in crop-local coordinates."""
        path = Path(path)
        with Image.open(path) as source:
            if box is None:
                box = (0, 0, *source.size)
            left, top, right, bottom = box
            if not (
                0 <= left < right <= source.width and 0 <= top < bottom <= source.height
            ):
                raise ValueError("Excerpt outside original")
            im = source.crop(box)
        scale = w / im.width
        h = im.height * scale
        if not (0 <= x < x + w <= 960 and 82 <= y < y + h <= 454):
            raise ValueError(
                f"Excerpt exceeds evidence area on page {self.c.getPageNumber()}"
            )
        self.c.drawImage(ImageReader(im), x, 540 - y - h, w, h, mask="auto")
        self.c.saveState()
        self.c.setLineWidth(1.8)
        self.c.setStrokeColor(HexColor("#D84B0A"))
        for a, b, rx, ry in circles:
            if not (
                0 <= a - rx < a + rx <= im.width and 0 <= b - ry < b + ry <= im.height
            ):
                raise ValueError("Circle outside crop")
            self.c.ellipse(
                x + (a - rx) * scale,
                540 - y - (b + ry) * scale,
                x + (a + rx) * scale,
                540 - y - (b - ry) * scale,
            )
        for points, color in outlines:
            self.c.setStrokeColor(HexColor(color))
            pen = self.c.beginPath()
            for i, (a, b) in enumerate(points):
                if not (0 <= a <= im.width and 0 <= b <= im.height):
                    raise ValueError("Outline outside crop")
                (pen.lineTo if i else pen.moveTo)(x + a * scale, 540 - y - b * scale)
            pen.close()
            self.c.drawPath(pen)
        self.c.restoreState()
        return h

    def grid(
        self,
        x,
        y,
        widths,
        rows,
        *,
        highlight=(),
        z=16,
        gap=30,
        left=(0,),
        hot="#FFF1A5",
    ):
        """Aligned table, first row as heading. Highlight indices are zero based."""
        if (
            x < 0
            or x + sum(widths) > 930
            or y < 84
            or y + gap * len(rows) > 455
            or gap < z * 1.25
        ):
            raise ValueError("Table exceeds evidence area or lacks vertical space")
        self.c.saveState()
        self.c.setLineWidth(0.65)
        self.c.setStrokeColor(HexColor("#CCD3D8"))
        for r, row in enumerate(rows):
            x0 = x
            top = 540 - y - r * gap
            for k, (txt, width) in enumerate(zip(row, widths, strict=True)):
                hit = (r, k) in highlight
                if not r or hit:
                    self.c.setFillColor(HexColor(hot if hit else "#EFF2F4"))
                    self.c.rect(x0, top - gap, width, gap, fill=1, stroke=0)
                self.c.rect(x0, top - gap, width, gap, fill=0, stroke=1)
                right = k not in left
                self.txt(
                    x0 + width - 8 if right else x0 + 8,
                    540 - top + gap / 2 + z * 0.34,
                    str(txt),
                    z if r else z - 1,
                    "B" if hit or not r else "A",
                    nav if r else mut,
                    width - 15,
                    right,
                )
                x0 += width
        self.c.restoreState()
        return y + len(rows) * gap

    def takeaway(self, text, links):
        """One short takeaway and clickable references. Follow-up lines belong in the body."""
        from urllib.parse import urlsplit

        self.txt(40, 478, text, 18, "B", teal, w=880)
        self.c.setStrokeColor(HexColor("#CED8DE"))
        self.c.setLineWidth(0.75)
        self.c.line(40, 44, 920, 44)
        x = 40
        for label, url in links:
            target = urlsplit(url)
            if target.scheme not in ("https", "http") or not target.hostname:
                raise ValueError("Use a public URL")
            width = fm.stringWidth(label, "A", 12)
            self.txt(x, 519, label, 12, "A", "#245B83", w=888 - x)
            self.c.linkURL(url, (x, 16, x + width, 33), relative=0, thickness=0)
            x += width + 23
        self.txt(920, 519, str(self.c.getPageNumber()), 12, "B", mut, right=True)
        self.c.showPage()
