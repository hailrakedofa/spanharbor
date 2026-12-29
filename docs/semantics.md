# What can an archive comparison establish?

Each selected height has two multisets of (block, parent) pairs. Each multiset is deduplicated *exactly*: occurrence counts are retained for auditing overlapping shards, but repeated identical evidence is never treated as a second alternative.

## Coverage partition (mutually exclusive)

1. **ambiguous** if either side has more than one distinct pair; this takes precedence even when its peer is absent. Per-source missing counts retain that distinction.
2. **missing_both**, **left_only**, **right_only** when zero or one side has evidence.
3. When both sides have a single distinct pair: **different_block** for unequal block IDs; **different_parent** for equal block IDs but unequal parents; **agree** otherwise.

The sum of these counts always equals the declared width. No majority vote, first-row-wins policy or choice of authoritative branch. A contiguous different run is a disagreement, not proof of a reorganization.

## Continuity is independent

Within *each* side compare the parent at height H to the block at H−1 **only** when both heights are inside the span and both cells have exactly one variant. Gaps and ambiguity break continuity checks. The report splits checked, unchecked and broken edges; checked+unchecked equals span width−1. No parent claim for the initial boundary (including genesis). When both archives contain the same wrong reference, coverage reports agreement on rows, but the verdict is **different** due to the definite broken link. An incomplete verdict takes precedence and retains every positive discrepancy count.

Adjacent heights with the exact same coverage category and broken-edge-side set form a segment. A repeating sequence of different blocks may be one range; no cause or single branch is inferred. The evidence ledger and explain command show the source variants. Sampling caps only the report previews, never totals, gates or full streamed segments.

## Mechanics

Separate strict contract/reader modules feed one temporary SQLite WITHOUT ROWID index keyed by (height, side, block, parent). Repeat tuples increment a counter; their first physical position is retained. One ordered scan folds each height to counts and at most one unambiguous block/parent; no candidate Cartesian products. Unobserved stretches cost O(1) per interval. Missing edges are derived arithmetically. With R selected raw rows, U distinct variants, H occupied heights: insertion O(R log U), ordered scan O(U), disk O(U), process working memory bounded by the index page cache, maximum record size, shard count and report sample limit. Input parsing still reads all raw file bytes. For repeated queries reuse open_archive. For a single huge run choose a spool directory with sufficient space, not a network mount.

## Limitations

Two named, explicitly trusted local archives of **execution headers** only. It cannot check consensus, canonicality, data availability, timestamps, transaction contents or finality. A malicious or mutually mistaken pair of files can agree. Network labels are only declarations. No connection to a node or warehouse, no Parquet/Arrow ingestion, no unsigned heights above 2^63−1, no automatic format or column guesses. Output JSON serializes some counts as integers potentially >2^53−1; exact consumers (e.g. Python) are required for such spans. Disk or malformed-input failures are errors, not findings. No persistent index or resume guarantee. Avoid modifying input files during a run; content hashes disclose what each individual read observed, not a jointly atomic snapshot. Use immutable export files.

## Anchored handover

`handover` is a prefix decision, whereas `audit` is a full-span inventory. Starting with the caller's checked predecessor, every next height must be present with exactly one agreed pair and the expected parent ID. One repeated identical pair is still unambiguous. A mismatch at the beginning yields a null prefix; after any accepted prefix the JSON records its inclusive bounds and final block ID. The scan halts at its first observed failure: 1 for a definite mismatch, 3 for missing/ambiguous data in `--check` mode. Thus the handover gate can report a definite failure even when an unrelated later gap makes the full audit incomplete. Both modes validate all input rows up front before drawing any conclusion.
