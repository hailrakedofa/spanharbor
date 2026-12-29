# Spanharbor

**When two block exports have the same endpoints and row count, do they actually contain the same history?**

Spanharbor is a local archive handover tool for analytics engineers. Give it two sets of projected execution-block headers and the inclusive height span a downstream analysis requires. It separates disagreement from missing or ambiguous evidence and reports exactly which neighboring parent references can be compared. No wallet, RPC, network API, secrets or hosted index. No claim to certify a chain.

## Try it

Requires Python 3.11+ and disk space for a temporary SQLite spool. No third-party runtime dependencies. A source checkout can run with `PYTHONPATH=src python -m spanharbor` on POSIX or `$env:PYTHONPATH='src'; python -m spanharbor` in PowerShell. For a normal install use a fresh environment:

```sh
python -m pip install .             # build frontend may obtain setuptools
spanharbor demo shipping-rehearsal   # requires a new directory
spanharbor audit shipping-rehearsal/manifest.json
spanharbor explain shipping-rehearsal/manifest.json 106
spanharbor segments shipping-rehearsal/manifest.json --findings-only
spanharbor audit shipping-rehearsal/manifest.json --format html > field-report.html
```

Open the standalone HTML report locally. The sample uses synthetic integers formatted as block IDs. Each archive contains **10 raw rows, 100 through 109**. But the mirror is missing heights 103–104, repeats height 102, supplies two interpretations of 106, shows a different block at 107, and gives a different parent for the same block at 108. The report is **incomplete**, while the positively observed differences remain visible. A row-count migration check would pass.

For CI, run `spanharbor audit manifest.json --check --format json`. Exit 0 = archived projections agree completely within scope; 1 = definite difference or broken internal link with full unambiguous coverage; 3 = incomplete or ambiguous (may **also** have genuine discrepancies); 2 = invalid input, setup or I/O error. Without `--check`, valid reports exit 0 regardless of verdict. Never interpret 2 or 3 as a pass. Use a new output path: shell redirection truncates before the program starts.

## Resume a consumer without jumping over a hole

A downstream process often knows the last block ID it accepted *before* the proposed window. Supply it as an anchor; Spanharbor returns the longest continuous prefix both archives provide identically and the first reason it stopped. For the synthetic example the predecessor is integer 100 in hex:

```sh
spanharbor handover shipping-rehearsal/manifest.json --anchor 0000000000000000000000000000000000000000000000000000000000000064
```

The first three heights, 100–102, are accepted, and the first stop is 103 (`left_only`). Later apparent agreement is **never** silently accepted. The JSON includes the last observed block ID of the accepted prefix, suitable as a checkpoint for a subsequent separately audited window. An invalid anchor is an input error; a well-formed anchor that disagrees with two otherwise identical exports is a definite difference. This check does not determine whether the caller's anchor is authentic.

## Where it fits

- An archive provider changes table names or moves analysts to new published tables. Audit the common finalized window rather than conflating a provider's lagging tip with a fork.
- Adjacent periodic exports overlap; repeated copies of identical rows are counted but not mistaken for a competing header. Multiple distinct headers at a height never silently collapse to one.
- Compare local SQLite/warehouse SQL projections produced by another tool, independently of providers, row order, shard layout, compression or case of hex IDs.

Google Cloud's [dataset schema and migration notes](https://docs.cloud.google.com/blockchain-analytics/docs/schema) and [freshness notes](https://docs.cloud.google.com/blockchain-analytics/docs/known-issues) describe concrete reasons separately exported datasets can differ. Dune documents [execution block number, hash and parent_hash](https://dune.com/docs/data-catalog/evm/ethereum/raw/blocks). These motivate the input model; neither vendor endorses Spanharbor. No provider endpoint is contacted by Spanharbor, and the included demo is not a copy of either dataset.

## Bring your own two exports

See [manifest and adapters](docs/format.md) for exact fields, limits, Dune/warehouse projection notes and shard semantics, [algorithm and guarantees](docs/semantics.md) for coverage and parent-link logic, and [development and roadmap](docs/engineering.md) for tests and planned extensions. JSON reports support stable CI consumption; JSONL segments provide exhaustive range-level output without loading a giant report; explain maps each variant to its first physical input line.

```python
from spanharbor import analyze, open_archive

report = analyze("shipping-rehearsal/manifest.json", sample_limit=8)
print(report["coverage"], report["broken_edges"])
with open_archive("shipping-rehearsal/manifest.json") as archive:
    print(archive.explain(106))
    # One index, multiple bounded queries; every emitted segment is exhaustive.
    report = archive.scan(sample_limit=0, on_segment=lambda segment: print(segment))
```

**Status:** 0.1.0, offline first milestone. The format is versioned. It is not a live indexer, consensus implementation, transaction inspector, explorer, or proof of source authenticity. The IDs are ordinary opaque 32-byte identifiers. See [limitations](docs/semantics.md#limitations). MIT.
