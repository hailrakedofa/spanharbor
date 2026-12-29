# Verification record • 0.1.0

## What was actually run

- 25 unittest methods passed separately under Python 3.12.16/SQLite 3.55.0 and Python 3.13.5/SQLite 3.46.1 on Linux.
- Each run includes **200 distinct seeded archive pairs** checked against a separate dense set-and-counter reference, **150 seeded cutover cases** against injected known breakpoints, and ordinary edge-case/CLI tests. Running on two interpreters repeats the same cases; it does not double the number of distinct cases.
- A sparse height interval `[0, 9223372036854775807]` with only two data points returns three segments (no dense enumeration). A shared bad parent link fails even when every pair of rows agrees.
- A wheel was built using local setuptools/wheel with the package index disabled, installed into a clean Python 3.12 environment without dependencies, and its generated **console script** was run from outside the checkout. Demo, text/JSON/HTML audit, segments, explain, handover and the no-overwrite guard passed.
- 100,000 projected synthetic rows (50,000 per source), 13,577,832 input bytes, in opposite row orders: one fully agreeing segment, 49,999 checked internal edges per side. One measured wall-clock run: **1.160 s / 86,223 rows/s**. This is a local synthetic observation, not a general performance promise.
- The self-contained HTML report was generated and parsed in tests for structure, no script and restrictive CSP. A real headless Chromium screenshot was attempted but the available wrapper had no executable behind it. No visual or assistive-technology review is claimed.

## Explicitly not verified

Native Windows/macOS, Python 3.11, warehouse queries against live providers, native Parquet, real mainnet inputs or any canonical-chain property. No public repository, package registration or cloud deployment is implied by this local verification. All sample inputs and identifiers are synthetic.

## Reproduce

From source, run the commands in [development](docs/engineering.md); install the wheel offline in a fresh environment and run `python tools/verify_demo.py /absolute/path/to/spanharbor` (on Windows, pass the actual console script path). For independent inspection, the QA bundle contains the wheel, demo JSON/JSONL/HTML outputs, benchmark result and exact test logs.
