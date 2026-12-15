# PubpeerCheck v0.3.0-alpha

**Alpha release.** Independent benchmarks have yet to establish how often the skill misses real problems or flags harmless patterns. Verify each finding against the original evidence.

PubpeerCheck is an independent project with no affiliation to PubPeer.

A Codex skill for reviewing scientific data, figures and reporting. The local scanner records reproducible observations. Reviewers check the experimental claim, alternative explanations and impact before drawing conclusions.

- [Skill instructions](SKILL.md)
- [Twelve-layer review framework](references/FRAMEWORK.md)
- [Methods, formats and limits](references/METHODS.md)
- [Dependencies, upstream revisions and tests](references/MAINTENANCE.md)

## Reader access

Use the article, figures, released supplements and public source data. Keep private lab files outside the input folder. For an unpublished packet, explicitly label the review as simulated reader access and list the supplied files.

Show the figure and source values together. Explain which conclusion depends on them, test plausible alternatives and record what remains unknown. Give each independent issue its own page. See the [decision guide](references/DECISIONS.md) and [slide guide](references/SLIDES.md).

## Local use

Use Python 3.12 and optionally Rscript for R reference streams. From the repository root, create a fresh environment if needed.

```sh
python3.12 -m venv .venv
export FORENSICS_PYTHON="$PWD/.venv/bin/python"
"$FORENSICS_PYTHON" -m pip install -r scripts/requirements.txt
./scripts/doctor --tests
```

Keep research inputs and review outputs outside this repository. Choose a new output directory for every run.

```sh
./scripts/run /case/reader/article.pdf /case/reader/source.xlsx --mode full --out /case/scan
./scripts/check /case/scan --init-issues /case/issues.json
```

Use the [review workflow](references/REVIEW.md) to inspect each lead and record decisions. Keep unreviewed alerts separate from confirmed observations.

Full mode covers numerical reuse, selected seeded random streams, reporting consistency and image registration. Use deep mode for supported FCS, FASTQ and sparse count inputs. Synthetic tests do not establish real-world sensitivity or specificity. No score establishes intent.

## Third-party code

The bundled components retain their MIT licences and attribution. See [PaperConan](scripts/vendor/paperconan/LICENSE), [HoneyMeta Geng](scripts/vendor/geng/LICENSE) and [Academic Integrity Skill](scripts/vendor/integrity/LICENSE).
