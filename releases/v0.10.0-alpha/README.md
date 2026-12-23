# PubAICheck v0.10.0-alpha

PubpeerCheck is now **PubAICheck**. The repository and the Codex command `$pubpeercheck` keep their existing names. Install the ZIP into a fresh skill folder and recreate the Python environment.

- Recover more short and edited random sequences in the synthetic replay. Both groups reached 40/40, up from 24/40 and 12/40 in v0.7.
- Reduce alerts on repeated numerical patterns, short coincidences and clean synthetic workbooks. The three control groups produced 76 fewer alerts.
- Retain the same verified real-paper detections as v0.7, with 314/478 known targets and 16/24 reconstructed discovery targets. No previously scored detection was lost.
- Run standalone. The Audit Science companion is excluded from the distribution. Audit Science remains a separate benchmark comparison.

These results cover 54 of 85 measurements in a development replay. The discovery cases were previously exposed. Background duplication and sample-size inflation remain unresolved. Alerts on unverified papers require manual review.

[Installation](https://github.com/alexto22/PubpeerCheck/tree/v0.10.0-alpha#install) · [Benchmark methods and scores](https://github.com/alexto22/PubpeerCheck/tree/v0.10.0-alpha/benchmarks/v0.10)
