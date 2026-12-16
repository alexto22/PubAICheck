# Development checks target the additions to automatic screening

These tools are for maintainers. The installed skill and distributable skill archive work without Node, a PubBug checkout or a PubBug account. Use synthetic inputs only in this comparison.

## Compare selected detector behavior

From this repository root with the analysis interpreter and Node 24, use a separate reviewed copy of each reference revision. Keep generated files outside the repository.

```sh
export PUBPEERCHECK_PYTHON="$PWD/.venv/bin/python"
"$PUBPEERCHECK_PYTHON" -B benchmarks/compare.py \
  --baseline /path/to/previous-pubpeercheck \
  --pubbug /path/to/reviewed-pubbug \
  --out /path/to/new-test-folder
```

The reference for the previous automatic behavior is [PubpeerCheck 7500721](https://github.com/alexto22/PubpeerCheck/tree/75007215bd85c22536aaf190466e22689db62993). The comparison reads only the eight [pinned modules](pin.json) from [PubBug bcc1caa](https://github.com/dnncha/pubbug/tree/bcc1caa090725979751f8b8b1f119720918ccbdb/src/lib). Both test drivers check their SHA-256 digests before execution. Review code before changing the pin. Never substitute an arbitrary source tree or accept a new digest automatically.

The harness uses a fixed seed, literal text, workbook expressions, three supplied curves and Python excerpts. It invokes each PubpeerCheck version through its own run and check commands. The external comparison uses the selected raw TypeScript detectors before any later preflight, challenge or human decisions. It does not measure the web application, community review, document layout extraction or cross-paper discovery.

- A target is a deliberately planted relationship worth manual checking. A control is an ordinary, ambiguous or out-of-scope example for that same detector. Compare target recovery and control alerts separately.
- Each text or code fixture is a separate file. Workbook scores depend on the marked cell. Curve scores depend on both full ranges. Additional alerts count extra hits on the same scored unit. Other sheet-level or digit observations remain in the detailed logs.
- Output includes `scores.json`, per-engine records, scans and the synthetic packet. Local runtime includes file ingest, legacy detectors and reporting. The TypeScript runtime covers selected detector calls. Do not compare these runtimes as end-to-end speed.
- This is a regression set used during development. It favors the new scope, excludes existing image and sequence strengths and supplies no estimate of sensitivity or specificity on scientific publications.

## Cross-check numeric bounds independently

```sh
"$PUBPEERCHECK_PYTHON" -B benchmarks/numerical.py
```

The calculation uses only generated inputs and requires base R with Rscript. It checks printed-statistic probabilities and endpoints against R for t, z, F, χ² and Pearson r, including upper and lower tails. Pearson r uses different computational routes in Python and R. It also samples the interior and corners of rounded fractional df intervals and checks count displays under rounding and truncation. These checks assess numerical implementation. A separate reader must still verify the transcription, design and assumptions.
