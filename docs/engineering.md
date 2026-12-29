# Development

Python 3.11+, standard library at runtime; setuptools for packaging. No cloud account, service or binary extension required. Run from a source checkout:

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python tools/bench.py --rows 25000
```

The independent dense oracle intentionally uses small explicit height ranges and Python sets, not SQL or the streaming classifications. It compares counts, checked/broken edges and exhaustive segments for randomized shuffled archives. Separate tests exercise actual command exits, formats, row witnesses, malformed files, extreme sparse intervals, duplicate handling and audit checksums. The benchmark generates disposable synthetic inputs; timings are environment-specific, not production throughput guarantees.

## Architecture

Contract → streaming reader → temporary ordered index → evidence/coverage fold → presentation. New importers should produce normalized (height,block,parent,physical line) evidence and leave comparison semantics unchanged. New reports should operate on schema-tagged results or consume segment callbacks. No source-specific SQL, display formatting or I/O belongs in the comparison rule.

## Milestones

- **0.1 / Handover rehearsal (implemented):** exact two-source scoping, multi-shard streaming, continuity evidence, samples plus exhaustive ranges, a portable demo and machine-readable outcomes.
- **0.2 / Index once (planned):** opt-in persistent checksummed snapshots with schema-version negotiation, invalidation and explicit stale-source handling; never reuse stale input silently.
- **0.3 / Large warehouse handoffs (planned):** optional Arrow/Parquet row-group adapter, generated fixtures and parity against projected JSONL before accepting another data model.
- **0.4 / Operator workflow (planned):** external baseline/gate configuration for expected windows across recurring handovers and richer multi-window reports. Any multi-source support must preserve ambiguity rather than vote on a canonical history.

Contributions: use synthetic inputs, keep raw data private, add a test that fails before a fix and preserve documented exit semantics. No credentials, RPC integration or trading features.
