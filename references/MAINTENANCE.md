# Maintenance and provenance

Run these commands from the PubAICheck root directory with Python 3.12. If you already have a working environment, use its interpreter or create a separate environment in a new directory.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r scripts/requirements.txt
.venv/bin/python -m pip install reportlab
./scripts/doctor
```

The launchers default to `.venv/bin/python`. To use another interpreter, set `PUBPEERCHECK_PYTHON` to its absolute path. For a separate PDF environment, set `PUBPEERCHECK_REPORT_PYTHON` to an interpreter with openpyxl, Pillow, pypdfium2 and ReportLab. The PDF builder accepts three TrueType font paths via `fonts=`.

On Windows, run `.venv\Scripts\python.exe -X utf8 scripts/doctor.py --tests` in the configured environment. The tests invoke the equivalent Python entry points for shell wrappers. If Rscript is unavailable, check the explicit coverage gaps. The synthetic report test uses system Arial on Windows and macOS.

## Upstream components

Source snapshots retained with their own MIT licences under scripts/vendor. The adapter uses selected components. Installing other agent skills is unnecessary.

| Repository | Pinned revision | Use |
|---|---|---|
| [PaperConan](https://github.com/zixixr/paperconan) | 8d116455b23e858651250d8ed23ba41c1a87ab0d | Table scan, evidence and review filters |
| [HoneyMeta Geng](https://github.com/HoneyMeta/geng-skills) | d0455b8a53fc87a101e66eb06ac14c3effcbbecf | Archived upstream code, inactive in forensic scans |
| [1anj](https://github.com/1anj/academic-integrity-skill) | 135073a3afa614c95f6b329d3dc75b26c6046e74 | Blot lane screen and shared functions |
| [PubBug](https://github.com/dnncha/pubbug/tree/bcc1caa090725979751f8b8b1f119720918ccbdb) | bcc1caa090725979751f8b8b1f119720918ccbdb | Comparison design, statistical and worksheet checks, model review, public-ID intake and a literal phrase inventory |

The new checks run in the existing Python environment. The release contains no PubBug runtime, account integration, background process or submission feature. The [phrase strings](../scripts/vendor/pubbug/terms.json) come from [phrases.ts](https://github.com/dnncha/pubbug/blob/bcc1caa090725979751f8b8b1f119720918ccbdb/src/lib/forensics/phrases.ts) under the [PubBug MIT licence](../scripts/vendor/pubbug/LICENSE). They are context only. The [upstream review checklist](https://github.com/dnncha/pubbug/blob/bcc1caa090725979751f8b8b1f119720918ccbdb/docs/audit-checks.md) credits [The Catalogue of Errors](https://github.com/isitcredible/research_skills/tree/87942f74d22d914a6bedc32e804b007180e83c4f). Its [licence notice](../scripts/vendor/pubbug/CHECKLIST-LICENSE) is retained.

The archived Geng parser is outside the active scan and regression scope. Native Rscript, if available, supplies additional reproducible streams with --vanilla.

Use the local launcher for analysis. Upstream download commands are separate network operations. For a public eligible study only, in scripts/vendor run the isolated Python with -B -m paperconan fetch PUBLIC_DOI --json to list candidates. Verify repository ownership, study linkage, version, licence and notices. Use --download CAND_ID --out NEW_DIRECTORY only for a verified public candidate within the request. Do not send private data, titles or identifiers to remote services. When a provider is unavailable, check the public publisher and repository records directly. Log all URLs and gaps.

Keep new releases staged, review diffs and licences, rerun tests with new synthetic controls and compare coverage before promotion. Smoke and regression checks verify code paths under known conditions. No clinical or field performance, sensitivity, specificity, or public adjudication is established.

## Regression suites

`./scripts/doctor --tests` checks the package and runs the offline suites, including `reporting`, `screening`, `extraction`, `model` and `intake`. These use synthetic packets and simulated services. They exercise control cases, source positions, consistent IDs and the absence of code execution. Keep developer comparisons outside the runtime. Recheck fresh copies of both launchers and regenerated manifests before distribution.

Run these commands from the PubAICheck root directory. Substitute your interpreter path if you chose a different environment.

```sh
.venv/bin/python -B tests/acceptance.py
.venv/bin/python -B tests/extended.py
.venv/bin/python -B tests/guardrails.py
.venv/bin/python -B tests/linked.py
.venv/bin/python -B tests/challenge.py
```

Each creates disposable synthetic inputs and outputs. For the first, second and fourth, pass an existing empty folder to retain them. The first suite covers end-to-end file intake, transformed imagery, event subsets, read overlap, known controls, malformed files and source preservation. The extended suite covers transcribed arithmetic, exclusion of methods-only signals, vector geometry, count matrices and RNG grid boundaries. The R test runs only when Rscript is available. The guardrails suite changes its own disposable inputs and output to test integrity verification. The challenge suite checks a fixed field with 13 transformations and six independent fields, plus 21 seeded Python/NumPy streams and a seed outside the configured grid. Synthetic tests are part of development. None estimate external accuracy.

For historical reproducibility of the archived upstream checks only, obtain the pinned repositories above in a separate temporary environment. Copy PaperConan tests build_fixture.py and test_{grim,grim_e2e,block_value_duplication,row_relations,relations_tolerance,within_row_shared_fraction}.py and HoneyMeta tests test_{v16,v17,table_math,summary_tables,numbering}.py into a common tests directory. Place HoneyMeta's testdoc next to that directory and copy scripts/vendor/geng to the adjacent scripts directory. With pytest 9.2.0 and xlwt 1.3.0 available, put the skill's scripts/vendor on PYTHONPATH and run python -m pytest -q tests there. Review any new upstream code before execution. The 135 selected tests check the pinned table and reporting engines. They do not validate every upstream option.

Run the remaining PubAICheck suites in the same isolated environment.

```sh
.venv/bin/python -B tests/relations.py
.venv/bin/python -B tests/field.py
.venv/bin/python -B tests/decisions.py
.venv/bin/python -B tests/reconciliation.py
.venv/bin/python -B tests/presentation.py
.venv/bin/python -B tests/batch.py
.venv/bin/python -B tests/jats.py
.venv/bin/python -B tests/identifiers.py
.venv/bin/python -B tests/collection.py
.venv/bin/python -B tests/reader.py
```

They cover a changed cell, legitimate unit transformations, rounded and segmented streams, wrong offsets, uncomputed formulas, adjacent groups, panel geometry, blank planes, two transforms in one pair, and reader selection.

## Local readiness check

Run `./scripts/doctor` after installation or after moving PubAICheck. It checks dependencies, command loading and the package manifest without changing files. Run `./scripts/doctor --tests` to include all synthetic suites. The checks report dependency version differences. A matching digest verifies file contents against a trusted manifest but cannot authenticate its origin.

## Test independent discovery and rechecking together

The 0.5 package adds tests/replays.py, tests/public_figures.py, tests/ledgers.py, tests/streams.py, tests/calibration.py, tests/sweeps.py and tests/patterns.py to the earlier suites. They exercise short fragments, transformed series, decoy grids, hard negatives, explicit group mapping, graphic geometry, image controls, independent checks and changes made after sealing. The published reference check compares all 25 rounded entries of a [documented normal sample](https://www.mathworks.com/help/matlab/ref/double.randn.html). See [practice](PRACTICE.md) for project and method credits. No version of MATLAB is required or identified.

Before changing a detector, run the same locked inputs and rejection tests with the old and new versions. Score by independent case and correct source location. Separate leads from confirmed numerical matches and interpretation. Include ordinary procedures such as plotting jitter and known simulations. Report control outcomes, unavailable engines, runtime, coverage caps and losses. Freeze results and file hashes before reading the withheld key. Never recycle a newly explained miss into the independent score. Any study benchmark, source material, private label or adjudication file belongs outside the distributable skill.

## AI review workflow

The v0.14 release retains the 0.11.0-dev scan identifier for compatibility with the tested verification rules. Identify the release by MANIFEST.json and its file hashes. A coverage snapshot describes review work separately from the detector manifest. The following public instructions informed the workflow. They are design references only. No additional scanner, model, network call, posting or automatic second opinion is enabled.

- [PaperConan](https://github.com/zixixr/paperconan/blob/main/skills/paperconan/SKILL.md) informed asset accounting and separation of human or AI discoveries from detector records.
- [Academic Integrity Skill](https://github.com/1anj/academic-integrity-skill/blob/main/SKILL.md) informed assay checks and correction planning.
- [Geng Skills](https://github.com/HoneyMeta/geng-skills/blob/main/SKILL.md) informed direct visual inspection, statistical interpretation and reference verification.
- [PubBug](https://github.com/dnncha/pubbug/blob/main/.agents/skills/pubbug-peer-audit-loop/SKILL.md) informed comparison provenance and regression review.
- [Audit Science](https://github.com/marcusbuffett/science-audit/blob/main/AGENTS.md) informed the independent challenge procedure only. Its companion remains excluded.
- [Academic Integrity Hunter](https://github.com/NeoSpecies/AcademicIntegrityHunter/blob/main/SKILL.md) informed the review of rounding and digit signals. No aggregate suspicion score is used.
