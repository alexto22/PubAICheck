"""Build a private visual index of sealed broad-scan image exhibits for triage."""

import argparse
import json
import os
from html import escape
from pathlib import Path
from urllib.parse import quote

from issues import require
from PIL import Image, ImageDraw, ImageFont
from verify import seal, sha, verify


def collect(runs, out):
    entries = []
    outputs = []
    seen = set()
    for root in runs:
        require(root.is_dir() and not root.is_symlink(), "Expected local run directory")
        parent = root.resolve()
        folders = [parent]
        if (parent / "inventory.json").is_file():
            folders = []
            for rec in json.loads((parent / "inventory.json").read_text())["studies"]:
                if "audit_sha256" not in rec:
                    continue
                folder = (parent / rec["id"]).resolve()
                require(
                    folder.parent == parent
                    and sha(folder / "audit.json") == rec["audit_sha256"],
                    "Invalid batch entry",
                )
                folders.append(folder)
        require(
            out != parent and parent not in out.parents,
            "Keep the index outside source runs",
        )
        for folder in folders:
            require(folder not in seen, "Duplicate input run")
            seen.add(folder)
            errors, _, _ = verify(folder)
            require(not errors, " ".join(errors))
            src = folder / "audit.json"
            doc = json.loads(src.read_text())
            outputs.append(
                dict(
                    run=str(folder),
                    sha256=sha(src),
                    gaps=len(doc["gaps"]),
                    signals=len(doc["signals"]),
                )
            )
            for h in doc["signals"]:
                if not h.get("image"):
                    continue
                f = (folder / h["image"]).resolve()
                require(
                    folder in f.parents and f.suffix.lower() == ".png",
                    "Unexpected exhibit",
                )
                entries.append(
                    dict(
                        run=str(folder),
                        signal=h["id"],
                        test=h["test"],
                        path=str(f),
                        sha256=sha(f),
                        locations=h["locations"],
                    )
                )
    require(outputs, "No usable runs")
    return outputs, entries


def build(out, runs, items, cols, rows, width):
    out.mkdir(parents=True)
    font = ImageFont.load_default(size=15)
    lead = [
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'"><title>Visual index</title>
    <style>body{font:16px/1.45 system-ui;color:#183247;padding:2vw}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,505px),1fr));gap:20px}a,small{color:#066761}img{width:100%;height:auto}article{border-top:1px solid #9fb4bd;padding:16px 0;overflow-wrap:anywhere}input{padding:10px;font:inherit;width:min(400px,85%);margin-bottom:20px}p{max-width:85ch}summary{cursor:pointer}span{font-size:13px}</style>
    <small>SCIENTIFIC FORENSICS &nbsp; / &nbsp; PRIVATE INDEX</small><h1>Which regions match?</h1>"""
    ]
    lead.append(
        f'<p>{len(items)} image exhibits across {len(runs)} checked runs. Only alerts with a saved preview are shown. Click the image for the full exhibit. Confirm panel labels and compare the unmarked source. A preview cannot establish reuse.</p><input type="search" aria-label="Filter exhibits" placeholder="Find by file, run or ID"><main>'
    )
    h = int(width * 0.37) + 33
    for j, x in enumerate(items):
        page, ix = divmod(j, cols * rows)
        if ix == 0:
            sheet = Image.new(
                "RGB",
                (cols * width, min(rows, (len(items) - j + cols - 1) // cols) * h),
                "white",
            )
            draw = ImageDraw.Draw(sheet)
        y, col = divmod(ix, cols)
        left = col * width
        top = y * h
        title = (
            f"{j + 1:03d}   /   "
            + Path(x["run"]).name
            + "    "
            + x["signal"]
            + "    "
            + x["test"]
        )
        while draw.textlength(title, font=font) > width - 15:
            title = title[:-1]
        draw.text((left + 5, top + 5), title, font=font, fill="#183247")
        with Image.open(x["path"]) as im:
            im.thumbnail((width - 8, h - 32), Image.Resampling.LANCZOS)
            sheet.paste(im, (left + 4, top + 27))
        x.update(page=page + 1, position=ix + 1)
        url = quote(os.path.relpath(x["path"], out))
        locations = "<br>".join(escape(str(r)) for r in x["locations"])
        lead.append(
            "<article><b>"
            + escape(title)
            + '</b><a href="'
            + url
            + '"><img loading="lazy" alt="Comparison" src="'
            + url
            + '"></a><details><summary>Sources</summary><span>'
            + locations
            + "</span></details></article>"
        )
        if ix == cols * rows - 1 or j == len(items) - 1:
            sheet.save(out / f"index-{page + 1:03d}.png")
    lead.append(
        """</main><script>document.querySelector("input").oninput=function(){for(let item of document.querySelectorAll("article"))item.hidden=!item.textContent.toLowerCase().includes(this.value.toLowerCase())}</script></html>"""
    )
    (out / "index.html").write_text("".join(lead))
    (out / "contact.json").write_text(
        json.dumps(
            dict(
                runs=runs,
                items=items,
                columns=cols,
                rows=rows,
                tile_width=width,
                script_sha256=sha(Path(__file__)),
            ),
            indent=2,
        )
    )
    seal(out)


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runs", type=Path, nargs="+")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--columns", type=int, choices=range(1, 5), default=3)
    p.add_argument("--rows", type=int, choices=range(1, 9), default=5)
    p.add_argument("--width", type=int, default=520)
    a = p.parse_args()
    try:
        require(
            not a.out.exists() and not a.out.is_symlink() and 300 <= a.width <= 1200,
            "Choose a fresh destination and width 300 to 1200",
        )
        runs, items = collect(a.runs, a.out.resolve())
        build(a.out, runs, items, a.columns, a.rows, a.width)
        print(
            len(items),
            "saved exhibits indexed from",
            len(runs),
            "scans. Check registration at full resolution.",
        )
    except (OSError, TypeError, KeyError, ValueError) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
