# PubAICheck v0.18.0-alpha

PubAICheck now compares short runs of gel lanes and looks for small regions reused within an image. For circular fields, it compares detail inside the rim so a shared outline alone is insufficient. In article XML tables, it can check whether a printed percentage agrees with the stated count and denominator. It also checks neighbouring spreadsheet columns for evidence that a short sequence repeats.

Treat each match as a reason to inspect the original. The detailed image search works best with separate figure files. Check supplementary PDFs and any files listed as skipped manually. A clean result cannot rule out a problem.

The benchmark figures in the README retain their original versions and scores. They do not measure this release.

## Install

Download `PubAICheck-0.18.0-alpha.zip` and `SHA256SUMS.txt`. Verify the archive with `shasum -a 256 -c SHA256SUMS.txt` on macOS. Move the previous installation outside the skills directory and extract `pubaicheck` into `~/.codex/skills/`. Follow the [setup instructions](https://github.com/alexto22/PubAICheck#install-and-try-it) before the first audit.
