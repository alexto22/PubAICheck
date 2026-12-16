"""Static training and holdout evidence, with no execution of notebook contents."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from model_review import Flow

EXAMPLES = [
    (
        """from sklearn.preprocessing import StandardScaler as Scale
fit = Scale()
z = fit.fit_transform(data)
train, test = train_test_split(z)""",
        ["preprocessing"],
    ),
    (
        """s = PCA(n_components=3)
s.fit(features)
x = s.transform(features)
fold = StratifiedKFold(n_splits=3)
for u,v in fold.split(x,y):
    pass""",
        ["preprocessing"],
    ),
    (
        """x,y = SMOTE().fit_resample(x,y)
xt,xv,yt,yv = train_test_split(x,y)""",
        ["resampling"],
    ),
    (
        """x = SelectKBest(k=6).fit_transform(X,y)
xt,xv,yt,yv = train_test_split(x,y)""",
        ["selection"],
    ),
    (
        """xt,xv,yt,yv = train_test_split(x,y)
m.fit(xt, yt)
s = m.score(xt, yt)
h = m.score(xv, yv)""",
        ["training metric"],
    ),
    (
        """xt,xv,yt,yv = train_test_split(x,y)
m = SVC().fit(xt,yt)
prediction = m.predict(xt)
printme = accuracy_score(yt,prediction)""",
        ["training metric"],
    ),
    (
        """xt,xv,yt,yv = train_test_split(x,y)
m.fit(xt, yt)
accuracy_score(yt,m.predict(xt))""",
        ["training metric"],
    ),
    (
        """xt,xv,yt,yv = train_test_split(x,y)
m.fit(xt, yt,validation_data=(xv,yv))""",
        ["validation input"],
    ),
    (
        """xt,xv,yt,yv = train_test_split(x,y)
m.fit(xt, yt,eval_set=[(xv,yv)])""",
        ["validation input"],
    ),
    (
        """xt,xv,yt,yv = train_test_split(x,y)
s = StandardScaler()
train = s.fit_transform(xt)
test = s.transform(xv)
m.fit(train, yt,validation_data=(extra_x,extra_y))
yhat=m.predict(test)
accuracy_score(yv,yhat)""",
        [],
    ),
    (
        """scaled = StandardScaler().fit_transform(x)
scaled = another_data
train,test=train_test_split(scaled)""",
        [],
    ),
    (
        """a=StandardScaler().fit_transform(x)
u,v=train_test_split(b)""",
        [],
    ),
    (
        """a=Normalizer().fit_transform(x)
u,v=train_test_split(a)""",
        [],
    ),
    (
        """def a():
    z=StandardScaler().fit_transform(x)
def b():
    u,v=train_test_split(z)""",
        [],
    ),
    (
        """# z = StandardScaler().fit_transform(x)
"u,v=train_test_split(z)"
""",
        [],
    ),
    (
        """xt,xv,yt,yv = train_test_split(x,y)
m.fit(xt,yt)
xtr,ytr = SMOTE().fit_resample(xt,yt)
score = m.score(xv,yv)""",
        [],
    ),
]


def test():
    for text, want in EXAMPLES:
        actual = []
        Flow(lambda rule, *_, results=actual: results.append(rule)).inspect("", text)
        assert actual == want, (text, actual, want)
    # Distinct source lines count as distinct uses even if the calls look alike.
    separate = []
    Flow(lambda rule, source, use: separate.append((rule, use[0]))).inspect(
        "", EXAMPLES[2][0] + "\n" + EXAMPLES[4][0]
    )
    assert separate == [
        ("resampling", "line 2"),
        ("resampling", "line 3"),
        ("training metric", "line 5"),
    ]
    with TemporaryDirectory() as d:
        root = Path(d)
        source = root / "analysis.ipynb"
        external = root / "should-not-exist"
        malicious = f'open({str(external)!r},"w").write("failed")'
        source.write_text(
            json.dumps(
                dict(
                    cells=[
                        dict(cell_type="markdown", source=EXAMPLES[0][0]),
                        dict(
                            cell_type="code",
                            source=[
                                "z = StandardScaler().fit_transform(x)\n",
                                malicious,
                            ],
                            execution_count=7,
                            outputs=[{"text": EXAMPLES[0][0]}],
                        ),
                        dict(
                            cell_type="code",
                            source="u, v = train_test_split(z)",
                            execution_count=6,
                        ),
                        dict(
                            cell_type="code",
                            source="%timeit unknown()",
                            execution_count=None,
                        ),
                    ]
                )
            )
        )
        py = root / "analysis.py"
        # One resampling step and one split shared by the two evaluations.
        py.write_text(
            "\n".join([malicious, EXAMPLES[2][0].splitlines()[0], EXAMPLES[4][0]])
        )
        out = root / "review"
        subprocess.run(
            [ROOT / "scripts/run", py, source, "--out", out],
            check=True,
            capture_output=True,
        )
        subprocess.run([ROOT / "scripts/check", out], check=True, capture_output=True)
        assert not external.exists()
        report = json.loads((out / "screening.json").read_text())["model"]
        assert len(report) == 3
        metric = next(row for row in report if row["kind"] == "training metric")
        assert (
            len(metric["holdout_context"]) == 1
            and "m.score(xv, yv)" in metric["holdout_context"][0]["statement"]
        )
        nb = next(row for row in report if row["kind"] == "preprocessing")
        assert nb["steps"][0]["location"] == "cell 2 · line 1"
        assert nb["steps"][1]["location"] == "cell 3 · line 1"
        audit = json.loads((out / "audit.json").read_text())
        assert len([i for i in audit["gaps"] if i["check"] == "model code"]) == 2
        assert all(r["details"]["review_only"] for r in audit["signals"])
        assert 'data-kind="Models"' in (out / "worklist.html").read_text()
    print(
        "PASS explicit model transformations, held-out validation, independent splits, static notebook scope and no execution"
    )


if __name__ == "__main__":
    test()
