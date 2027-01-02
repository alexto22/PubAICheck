from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from prepared_extended import *

rng = np.random.default_rng(22)
a = rng.uniform(0, 255, (32, 90)).astype(np.float32)
assert scorestrip(a, np.rot90(a, 2))[0][1] == 180
assert scorestrip(a, rng.uniform(0, 255, a.shape).astype(np.float32))[0][0] < 0.87
s = np.float32(rng.normal(120, 15, (64, 64)))
assert wellscore(s, np.rot90(s))[1] == 270
assert fieldscore(s, s)[0] > 0.99
z = np.zeros((175, 290, 3), np.uint8)
for y in [70, 150]:
    for k in [0, 1]:
        z[y - 15 - k * 14 : y, 20 + k * 30 : 40 + k * 30, k] = 235
assert chartmatches(z)
assert not chartmatches(z[:80])
assert list(bridges([(1, 2, 90), (2, 3, 180)])) == [(1, 3, 270, 2)]
g = np.full((70, 180), 255, np.uint8)
for k in range(5, 180, 10):
    g[20:40, k : k + 4] = 0
assert not infer_period(g, 18, 1000)["flag"] and infer_period(g, 18, 500)["flag"]
print("controls passed")

from tempfile import TemporaryDirectory
from prepared import check
from PIL import Image

with TemporaryDirectory() as tmp:
    root = Path(tmp)
    Image.fromarray(a.astype("uint8")).save(root / "a.png")
    Image.fromarray(np.rot90(a, 2).astype("uint8")).save(root / "b.png")
    (root / "article.txt").write_text("Mouse study", encoding="utf8")
    d = dict(
        images=[[n, "2a", "band", 0, 0, 90, 32] for n in ("a.png", "b.png")],
        numbers=[],
        article="article.txt",
        linked=[
            ["Methods", "massdose", group, [1, "mg", 20, unit]]
            for group, unit in [("A", "g"), ("B", "kg")]
        ],
    )
    result = check(root, d)
    leads = result["extended"]["leads"]
    assert any(h[0].startswith("body mass") for h in leads)
    assert result["extended"]["counts"]["band"] == 1
    assert len(result["sha256"]) == 3
    assert not result["extended"]["gaps"]
    for bad in ({"article": "../article.txt"}, {"charts": ["../a.png"]}):
        try:
            check(root, dict(d, **bad))
        except (ValueError, FileNotFoundError):
            pass
        else:
            raise AssertionError("Unexpected file access")
