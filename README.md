# Scientific Forensics

A Codex skill for reviewing scientific data, figures and reporting. The local scanner records reproducible observations. Reviewers check the experimental claim, alternative explanations and impact before drawing conclusions.

- [Skill instructions](SKILL.md)
- [Twelve-layer review framework](references/FRAMEWORK.md)
- [Methods, formats and limits](references/METHODS.md)
- [Dependencies, upstream revisions and tests](references/MAINTENANCE.md)

## Local use

Use Python 3.12 and optionally Rscript for R reference streams. From the repository root, create a fresh environment if needed.

```sh
python3.12 -m venv .venv
export FORENSICS_PYTHON="$PWD/.venv/bin/python"
"$FORENSICS_PYTHON" -m pip install -r scripts/requirements.txt
"$FORENSICS_PYTHON" -B tests/acceptance.py
```

Keep research inputs and review outputs outside this repository. Choose a new output directory for every run.

```sh
./scripts/run /path/to/inputs --mode full --out /path/to/new-review
./scripts/check /path/to/new-review
```

Open `index.html` locally, check coverage and limitations in `audit.json`, then record decisions in `review.json`. Run the check again with `--complete` to verify all decisions have been documented.

Full mode covers numerical reuse, selected seeded random streams, reporting consistency and image registration. Use deep mode for supported FCS, FASTQ and sparse count inputs. Synthetic tests do not establish real-world sensitivity or specificity. No score establishes intent.

## Third-party code

The bundled components retain their MIT licences and attribution. See [PaperConan](scripts/vendor/paperconan/LICENSE), [HoneyMeta Geng](scripts/vendor/geng/LICENSE) and [Academic Integrity Skill](scripts/vendor/integrity/LICENSE).
