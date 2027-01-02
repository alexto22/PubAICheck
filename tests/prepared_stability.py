"""Exercise the installed input/output contract with synthetic reader material."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

script = Path(__file__).resolve().parents[1] / "scripts" / "prepared.py"
with tempfile.TemporaryDirectory() as folder:
    base = Path(folder)
    root = base / "reader"
    root.mkdir()
    art = root / "article.txt"
    image = np.zeros((175, 290, 3), dtype=np.uint8)
    for y in (70, 150):
        for j in (0, 1):
            image[y - 15 - j * 14 : y, 20 + j * 30 : 40 + j * 30, j] = 235
    Image.fromarray(image).save(root / "plot.png")
    records = dict(
        images=[],
        charts=["plot.png"],
        article="article.txt",
        linked=[
            ["A", "massdose", "A", [1, "mg", 20, "g"]],
            ["B", "massdose", "B", [1, "mg", 20, "kg"]],
        ],
    )
    rows = [
        ["Table", "parts", "total", [10, 3, 4]],
        ["Plot", "axis", "ticks", [0, 1, 4]],
    ]
    cases = [
        ("utf-16", []),
        ("utf-8", []),
        ("utf-8-sig", []),
        ("utf-16-be", []),
        ("broken", []),
        ("unmarked", []),
        ("utf-16", [[], [0], [0, 1]]),
        ("broken", [[]]),
    ]
    for i, (enc, short) in enumerate(cases):
        data = {
            "broken": b"\xff\xfeA",
            "unmarked": b"A\0B\0",
            "utf-16-be": b"\xfe\xff" + "Mouse study".encode("utf-16-be"),
        }.get(enc)
        art.write_bytes(data if data else "Mouse study".encode(enc))
        bad = enc in {"broken", "unmarked"}
        src = base / "records.json"
        out = base / f"result{i}.json"
        additions = [["tick", "axis", "small", a] for a in short]
        src.write_text(
            json.dumps(dict(records, numbers=rows + additions)), encoding="utf8"
        )
        run = subprocess.run(
            [sys.executable, "-B", str(script), str(root), str(src), str(out)],
            capture_output=True,
            timeout=60,
        )
        assert out.is_file(), (enc, run.stderr)
        result = json.loads(out.read_bytes())
        assert run.returncode == (2 if bad or short else 0), enc
        assert len(result["numbers"]) == 2, result["numbers"]
        assert [g[0] for g in result["numberGaps"]] == list(range(2, 2 + len(short)))
        ext = result["extended"]
        assert bool(ext["gaps"]) == bad, ext
        assert any(x[0].startswith("matching colored") for x in ext["leads"])
        assert any(x[0].startswith("body mass") for x in ext["leads"]) == (not bad)
print("8 prepared stability cases passed")
