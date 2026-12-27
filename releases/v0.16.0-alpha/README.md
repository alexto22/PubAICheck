# PubAICheck v0.16.0-alpha

The scanner now compares short Western blot rows, including rows that share a frame. It checks for matching edges, band detail and lane order after resizing or reflection. A small existing alert no longer hides a match that covers a larger strip.

## What changed in testing

On the same 14 figures from ten correction notices, the scanner located **5/10 known pairs (50%)**, up from **3/10 (30%)** in v0.15. It retained all three earlier detections and added the Myo10/p53 and PD-L1 pairs. It also flagged two other pairs whose significance remains unresolved. Four papers reached the new search limits.

We used these cases during development. The results measure retrieval of known pairs in previously seen figures. They cannot establish a false-positive rate or predict accuracy on new papers.

In a separate A1 comparison on three papers, PubAICheck located 4/6 verified pairs and a Codex review using NoFake located 3/6. The full benchmark remains the v0.13 run.

## Reviewing a match

Open the image worklist and check the marked strips in the original figures. Compare the surrounding lanes, loading controls, exposure and labels. The authors may have disclosed a shared control.

## Installation

Verify the ZIP against `SHA256SUMS.txt` and follow the [installation instructions](../../README.md#install-and-try-it). The command remains `$pubaicheck`. The package version is 0.16.0-alpha and the scan compatibility identifier remains 0.11.0-dev.
