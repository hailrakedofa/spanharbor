# Manifest v1 and input contract

Place a local UTF-8 manifest beside the data. The ordering of the two sources defines left and right. Each source independently declares the same network label; declarations are checked for equality, not attested. Blank lines in JSONL or CSV data are invalid. An empty JSONL file or header-only CSV is an empty shard, *not* an assertion that no blocks existed. A `.gz` shard must contain at least one gzip member: a zero-byte file is invalid, even when an empty decoded JSONL payload would be valid.

```json
{
  "version": 1,
  "network": "ethereum-mainnet",
  "span": [21999990, 22000000],
  "sources": [
    {"name":"Legacy","network":"ethereum-mainnet","profile":"dune-hex","files":["day1.csv","day2.csv.gz"]},
    {"name":"New","network":"ethereum-mainnet","fields":{"height":"height","block":"id","parent":"prev"},"files":["snapshot.jsonl.gz"]}
  ]
}
```

Three supplied column profiles (case sensitive, other columns ignored):

| Profile | Number | ID | Parent ID |
|---|---|---|---|
| canonical | height | block_id | parent_id |
| dune-hex | number | hash | parent_hash |
| warehouse-hex | block_number | block_hash | parent_hash |

These are column mappings for **projected text exports**, not proprietary raw encodings or provider APIs. For Dune-style data export the number and hex-encoded hash/parent_hash with those aliases (e.g. use `to_hex(hash) AS hash` for VARBINARY). For a warehouse choose exactly its actual columns and express both IDs as 64-digit hex, not base64. Use `fields` if the aliases differ. Unknown manifest properties, repeated JSON keys, repeat paths within a source and duplicate CSV header names are errors, not implicit defaults.

- `span` is an inclusive interval **you expect both archives to cover**. Execution heights only. Skipped consensus slots are not gaps in execution height. Every record is validated even outside that span. Outside records do not contribute to comparisons/links; file statistics give `rows` and `selected`.
- Named UTF-8 `.csv`, `.jsonl`, `.csv.gz`, `.jsonl.gz` only. Up to 256 files per side. Paths are relative to the manifest, with no traversal, absolute paths, or out-of-tree symlinks. Only local regular files. No wildcards, DB URI or URL. The same file across sides is allowed for control tests; it is **not independent evidence**.
- Strict decimal heights: JSON integer or canonical decimal text, no exponent/float/negative/leading zeros, 0 through 2^63−1 inclusive. Labels: printable ASCII letters, digits, spaces, periods, dashes and underscores; start with a letter or digit.
- IDs are exactly 64 ASCII hex digits, optionally prefixed `0x`, case-insensitive. A row is identified by (height, block, parent). Raw byte equality is sufficient; no header hashing or signature validation occurs.
- One physical UTF-8 record per line, 1 MiB decompressed line maximum (newline included), optional initial BOM. CSV uses a comma, standard doubled quote escapes and a header; embedded newlines are not supported. Python's CSV parser applies its own field-size cap (normally 128 KiB). Multiline/huge extra fields should be projected away before export.
- Audit reports name each shard by its 1-based position, document decoded byte length and a SHA-256 over its exact uncompressed bytes (including BOM/newlines/header); labels, not absolute paths, appear in reports. This is a reproducibility checksum, not a signature. Recompressing an otherwise identical file preserves it; reordering its records need not.
