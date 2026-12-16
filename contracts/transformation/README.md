# Bronze-to-Silver contract 1.0.0

This document defines the Silver stage; the approved [Gold contract](gold.md) extends the same service. It consumes [Bronze contract 1.0](../bronze/README.md) and writes [MongoDB physical contract 1.2](../mongodb/README.md). Silver execution leaves Gold collections and active Gold publication untouched.

## Inputs and identities

Discover finalized `_manifests/*.json`, schema-validate manifests/sidecars, select successful COMPLETED and UNCHANGED source references even from PARTIAL batches, and independently verify relative path containment, source, format, byte count and SHA-256. Ignore orphan raw files and temporary publication files. Historical FAILED extraction entries are summary observations, not transformation failures.

- Extraction batch: immutable extraction execution UUID.
- Snapshot: source + SHA-256; original acquisition time comes from its sidecar.
- Processing identity: source + SHA-256 + transformation_version; initial version `1.0.0`.
- Transformation execution: new UUID per actual non-dry run; separate from processing identity.
- Business identity: market symbol/session, SEC CIK/accession, announcement source/identity_key.

Sort snapshot candidates by original acquisition time with deterministic ties. A completed identity is skipped only after validating its referenced bytes. A new version permits controlled replay; incompatible active recovery/version scope must block rather than mark mixed work clean. A later UNCHANGED observation does not promote original snapshot authority.

## Persistence and correction rules

Silver uses BSON Double prices, Long volumes/sizes/revisions, Date UTC timestamps and YYYY-MM-DD civil/session strings. No price rounding or analytical calculations. Canonical normalized content hashes exclude runtime timestamps and snapshot/execution lineage. Initial insert preserves creation metadata. A genuinely changed eligible newer payload updates business fields and increments revision. Newer identical contents may advance authority/lineage without changing business values or revision. Old snapshots cannot revert newer corrections, including A=100, B=110, C=110, replay A. Equal-rank conflicting contents and provider reversions are explicit review conditions. Rolling feed omissions never delete records.

Required-field failures are reported, not silently discarded. Valid optional anomalies are retained with nulls/raw optional fields and quality flags. Full source bodies stay in Bronze; announcement text normalization applies to title/subtitle/short description, and content references/hashes preserve full HTML provenance. No sentiment or event classification.

## Standalone execution and recovery

All writers share one POSIX advisory lock on the Compose transformer_state named volume. The lock is outside read-only Bronze. It is not a distributed lease and cannot be bypassed by running writers with different state mounts. OS release after process death allows recovery without unsafe timeout-based lock stealing.

Persist an execution plan before setting Silver dirty and recovery_execution_id. The recovery pointer identifies the original persisted plan, version and generation. A failed/interrupted write leaves dirty state and incomplete file status; replay idempotently reconciles the plan before clearing readiness. A filtered invocation that cannot reconcile all pending work must block. Mark a snapshot COMPLETED only after acknowledged durable Silver operations and ledger accounting. Never clear dirty state solely because a later invocation has no newly discovered files.

`gold_refresh_pending` becomes true after successful Silver changes; it is distinct from `silver_dirty`. The Silver service never publishes Gold, changes active_gold_generation, or inserts Gold records. Schema additions are optional/backward-compatible control fields; existing validators, identities and permissions remain enforced.

## CLI and dry run

```sh
docker compose build transformer
docker compose run --rm transformer --help
docker compose run --rm transformer --stage silver --source all
docker compose run --rm transformer --stage silver --source sec
docker compose run --rm transformer --stage silver --dry-run
```

The service supports `silver`, `gold` and `all`; this section documents Silver. Sources: all, huggingface, sec, nvidia. Dry-run performs validation/parsing and operation analysis using database reads but writes neither business documents nor control records. It may acquire the filesystem lock. No network downloads are part of transformation. Errors/logs use sanitized codes and counts; never credentials or raw exception/source bodies.

Exit conventions: 0 successful, 2 partial, 1 failed, 3 concurrent/recovery blocking condition. Invalid CLI syntax uses argparse exit 2 with a usage error before database processing. Exact operational behavior and evidence are recorded in [service README](../../services/transformer/README.md) and [Silver validation](../../docs/silver-validation.md).
