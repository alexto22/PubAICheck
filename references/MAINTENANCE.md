# Maintenance and provenance

Use Python 3.12 on this Mac at ~/.local/share/scientific-forensics/v1/bin/python. Set FORENSICS_PYTHON to a compatible absolute interpreter path for a different environment. For a fresh install use a new isolated environment and scripts/requirements.txt from the skill root. Never replace an existing working environment in place.

```sh
python3.12 -m venv /path/to/new-environment
export FORENSICS_PYTHON=/path/to/new-environment/bin/python
"$FORENSICS_PYTHON" -m pip install -r scripts/requirements.txt
"$FORENSICS_PYTHON" -B tests/acceptance.py
```

## Upstream components

Source snapshots retained with their own MIT licences under scripts/vendor. The adapter uses selected components. Installing other agent skills is unnecessary.

| Repository | Pinned revision | Use |
|---|---|---|
| [PaperConan](https://github.com/zixixr/paperconan) | 8d116455b23e858651250d8ed23ba41c1a87ab0d | Table scan, evidence and review filters |
| [HoneyMeta Geng](https://github.com/HoneyMeta/geng-skills) | d0455b8a53fc87a101e66eb06ac14c3effcbbecf | Archived upstream code, inactive in forensic scans |
| [1anj](https://github.com/1anj/academic-integrity-skill) | 135073a3afa614c95f6b329d3dc75b26c6046e74 | Blot lane screen and shared functions |

The archived Geng parser is outside the active scan and regression scope. Native Rscript, if available, supplies additional reproducible streams with --vanilla.

Use the local launcher for analysis. Upstream download commands are separate network operations. For a public eligible study only, in scripts/vendor run the isolated Python with -B -m paperconan fetch PUBLIC_DOI --json to list candidates. Verify repository ownership, study linkage, version, licence and notices. Use --download CAND_ID --out NEW_DIRECTORY only for a verified public candidate within the request. Do not send private data, titles or identifiers to remote services. When a provider is unavailable, check the public publisher and repository records directly. Log all URLs and gaps.

Keep new releases staged, review diffs and licences, rerun tests with new synthetic controls and compare coverage before promotion. Smoke and regression checks verify code paths under known conditions. No clinical or field performance, sensitivity, specificity, or public adjudication is established.

## Regression suites

Use the isolated interpreter in place of python. Run from this directory's parent (the skill root).

```sh
python -B tests/acceptance.py
python -B tests/extended.py
python -B tests/guardrails.py
python -B tests/linked.py
python -B tests/challenge.py
```

Each creates disposable synthetic inputs and outputs. For the first, second and fourth, pass an existing empty folder to retain them. The first suite covers end-to-end file intake, transformed imagery, event subsets, read overlap, known controls, malformed files and source preservation. The extended suite covers transcribed arithmetic, exclusion of methods-only signals, vector geometry, count matrices and RNG grid boundaries. The R test runs only when Rscript is available. The guardrails suite changes its own disposable inputs and output to test integrity verification. The challenge suite checks a fixed field with 13 transformations and six independent fields, plus 21 seeded Python/NumPy streams and a seed outside the configured grid. Synthetic tests are part of development. None estimate external accuracy.

For historical reproducibility of the archived upstream checks only, obtain the pinned repositories above in a separate temporary environment. Copy PaperConan tests build_fixture.py and test_{grim,grim_e2e,block_value_duplication,row_relations,relations_tolerance,within_row_shared_fraction}.py and HoneyMeta tests test_{v16,v17,table_math,summary_tables,numbering}.py into a common tests directory. Place HoneyMeta's testdoc next to that directory and copy scripts/vendor/geng to the adjacent scripts directory. With pytest 9.2.0 and xlwt 1.3.0 available, put the skill's scripts/vendor on PYTHONPATH and run python -m pytest -q tests there. Review any new upstream code before execution. The 135 selected tests check the pinned table and reporting engines. They do not validate every upstream option.

Run these additional version 2 suites in the same isolated environment. Use the launcher defaults on this Mac or export FORENSICS_PYTHON first.

```sh
python -B tests/relations.py
python -B tests/field.py
python -B tests/decisions.py
python -B tests/reconciliation.py
python -B tests/presentation.py
python -B tests/batch.py
python -B tests/jats.py
python -B tests/prism.py
python -B tests/identifiers.py
python -B tests/collection.py
python -B tests/endpoints.py
```

They cover a changed cell, legitimate unit transformations, rounded and segmented streams, wrong offsets, uncomputed formulas, adjacent groups, panel geometry, blank planes, two transforms in one pair, and reader selection. The numeric runtime needs Python 3.11 or newer with the pinned dependencies. On this Mac the existing environment name v1 identifies the interpreter, not the skill version. The separate slide builder uses ReportLab, openpyxl, Pillow and pypdfium2 in the Codex primary Python runtime. Override FORENSICS_REPORT_PYTHON for another installation. It also needs three TrueType faces. Use fonts= for a different machine. Test by reopening a generated deck. Check hashes of focused outputs against their checksums.json. These manifests detect changes with a trusted copy. They are not signatures.

## Local readiness check

From the skill root run `./scripts/doctor` before a first use or after a move. It checks dependencies, command loading, optional R and the local package manifest without changing anything. Add `--tests` to run the synthetic suites. On another Mac set FORENSICS_PYTHON and FORENSICS_REPORT_PYTHON to absolute interpreter paths. An isolated report environment needs openpyxl, Pillow, pypdfium2 and reportlab. The verification log identifies version drift. A package digest is a consistency check, not a digital signature.
