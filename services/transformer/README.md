# Bronze-to-Silver and Silver-to-Gold transformer

One-shot Python 3.12 service, transformation version `1.0.0`. It reads only finalized local Bronze manifest references and writes authenticated MongoDB Silver/control documents. It never downloads datasets, invokes the extractor, writes Bronze or invokes external providers. The independently executable Gold stage consumes persisted validated Silver.

## Run from the repository root

```sh
docker compose build transformer
docker compose run --rm transformer --help
docker compose run --rm transformer --stage silver --dry-run
docker compose run --rm transformer --stage silver
docker compose run --rm transformer --stage silver --source all
docker compose run --rm transformer --stage silver --source huggingface
docker compose run --rm transformer --stage silver --source sec
docker compose run --rm transformer --stage silver --source nvidia
```

Compose waits for MongoDB health. Bronze is mounted `/data/bronze:ro`; a shared writable `transformer_state` volume holds `/data/transformer-state/transformer.lock`. All invocations targeting the database must use that same lock volume, including dry runs. No distributed/multi-host writers are supported. The process exits after one run. Silver, Gold and combined stages share the same writer lock.

Exit codes: 0 completed, 2 partial, 1 failed, 3 contention or incompatible recovery scope. Invalid CLI syntax also uses argparse exit 2 with a usage error before database processing. JSON console output contains execution ID, manifest/reference/snapshot counts, historical failed extraction results, source results and record counters. Database/validation failures use sanitized error codes; credentials and raw exception text are never printed.

Configuration: `BRONZE_ROOT`, `TRANSFORMER_STATE_ROOT`, `BRONZE_CONTRACT_ROOT`, `MONGODB_HOST`, `MONGODB_PORT`, `MONGODB_DATABASE`, `MONGODB_TRANSFORMER_USERNAME`, `MONGODB_TRANSFORMER_PASSWORD`. Compose uses internal mongodb:27017 and existing application credentials. Admin credentials are neither mounted nor used. BSON/index contract changes require the separate administrative reconciliation documented under services/mongodb.

## Processing sequence

1. Acquire a nonblocking POSIX process lock outside Bronze. OS releases it on normal exit or process death; there is no timeout lease that could be stolen from a live writer.
2. Load finalized `_manifests/*.json`, excluding dot-prefixed temporary files. Validate JSON schemas and format checks, requested/source consistency, chronological bounds and overall/source statuses. Only COMPLETED and UNCHANGED source references are eligible, including successful sources in a PARTIAL batch. Historical failed extraction results are counted, not treated as fresh transformation errors.
3. Resolve paths beneath Bronze, rejecting traversal and symlink escape. Validate sidecars against the existing contract and source/reference/format/count agreement. Check file size and SHA-256. Deduplicate references by source/content hash and retain manifest observations. Orphan raw files are never discovered as inputs.
4. Parse every eligible snapshot, including previously completed identities, before deciding whether work can be skipped. This catches missing/corrupt completed input. Validate all source records before writing that source. Process inputs deterministically by original acquisition timestamp, source and hash.
5. Track work by source + SHA-256 + transformation version, encoded as a deterministic processing ID. Completed same-version files skip business writes. An UNCHANGED extraction is processed if that identity never completed.
6. Persist the execution's bounded processing plan, then atomically mark the pipeline dirty and link its recovery_execution_id before business writes. Source-specific failures do not prevent independently valid source processing. Invalid required records block their entire source snapshot before writes; they are not silently dropped.
7. Write guarded business-key updates with acknowledged `w=1, j=true`. Mark a file COMPLETED only after all its required writes succeed. Preserve attempt counts, source hashes, original batch/path references and execution lineage.
8. Reconcile all identities in the dirty epoch's saved plan before clearing dirty state. Mark Gold refresh pending conservatively after successful reconciliation, including recovery that finds all previously written records unchanged. Never publish or mutate active Gold generation.

A finalized malformed manifest blocks the run because its intended input set cannot be trusted. Missing/invalid snapshots yield explicit source errors; a trusted input that fails before writes is represented in execution/error history and remains eligible for retry, rather than receiving a fictitious completed ledger entry. Exact duplicate source records are counted and collapsed; conflicting duplicates reject the source snapshot.

## Source mappings and quality policy

Complete field mappings are in `docs/data-dictionary.md`; physical BSON rules are in `services/mongodb/definitions.js`.

- **Market:** disable DuckDB Hive inference; require the seven actual columns. Session is strict YYYY-MM-DD and belongs to the pinned pandas_market_calendars 5.7.2 NASDAQ regular calendar. Preserve supplied prices as BSON Double without rounding and volume as BSON Long. Reject non-finite/nonpositive prices, invalid dates/volume and inconsistent OHLC. Zero volume is retained with a flag. Keep close separate from adjusted_close and record provider adjustment provenance. No returns, moving averages or volatility are computed.
- **SEC:** validate NVIDIA CIK and all parallel array lengths before indexed reconstruction. CIK/accession remain strings. Filing/report dates are civil strings; empty report dates become null. Acceptance timestamps become UTC BSON Date. Preserve amendments as separate accessions. Nullable numeric-XBRL flags remain null. Malformed optional items retain items_raw, null item_codes and INVALID_ITEM_CODES; report dates after filing date remain with a warning. Additional historical files are not downloaded.
- **RSS:** safe XML parser and namespace-aware media handling. Identity uses exact nonempty opaque GUID, conservatively normalized permalink GUID, or normalized URL fallback. Normalize URL scheme/host/default port/fragment only; preserve path case and query parameters. Strip literal CDATA wrappers before HTML parsing; exclude script/style text. Store clean title/subtitle/description, categories, media metadata, separate publication/modification UTC Dates and a normalized content hash. Full article body stays in Bronze through content_ref. Missing optional fields remain null or empty child arrays as appropriate. Invalid optional media URLs are skipped with a flag; original values remain in Bronze.

Created/updated/accepted/published/modified/extracted timestamps are BSON Date, not text. Volumes, source byte sizes, revisions and operational record totals are explicit Int64. Runtime metadata is excluded from canonical content comparison. Source payload paths and source observations are provenance, not business features.

## Correction and replay semantics

Business identities are symbol/session, CIK/accession, and source/identity_key. Deterministic normalized hashes exclude `_id`, raw-file content_ref and source locators, but include normalized business values and article content hash. Historical rolling-feed absence never deletes an existing document.

An eligible newer snapshot with changed business payload updates the existing document and increments its revision while preserving created_at and existing `_id`. A newer snapshot with identical payload advances authority/lineage only, preserving business fields and revision. Older acquisition timestamps are stale and cannot overwrite newer accepted records. Thus A=100, B=110, C=110, replay A preserves 110 and C authority. Equal acquisition timestamp with different snapshot identity is a conflict; decreasing announcement modification time is also rejected.

Later UNCHANGED observations do not make underlying bytes newer. A newly observed superseded hash after a newer different hash is reported as AMBIGUOUS_PROVIDER_REVERSION and sets review_required. It requires review rather than automatic rollback. This service does not automatically clear an existing review_required flag.

Explicit version reprocessing uses:

```sh
docker compose run --rm transformer --stage silver --source all --transformation-version 1.0.1
```

Use a new semantic version only for an intentionally reviewed logic/configuration change; the command does not download alternate code. Version changes require all sources, a valid input plan and deterministic historical order. Lower version numbers require review and are rejected. Current business authority remains monotonic even across logic versions: an old input cannot replace a newer snapshot's record. Same-version source-specific runs reuse the active Silver generation. Records are never destructively replaced as a collection; old-generation records not represented by a future full replay must be considered separately by downstream generation filtering.

## Interrupted processing and recovery

A process interruption can leave an execution RUNNING, file WRITING and pipeline silver_dirty=true. Acquire the same lock and rerun the original version with all sources from the saved plan. A restricted source request or missing original input blocks recovery. The lock proves no supported writer is still running; abandoned RUNNING executions become INTERRUPTED. The retry has its own execution ID and retry_of link while the pipeline retains the original recovery-plan reference until complete.

Replay repeats business-key operations safely. If some rows already committed, they compare unchanged; file success is recorded only after the entire replay completes. Newly discovered work not in the original recovery plan is deferred, reported as partial, and processed on a subsequent normal run. It cannot accidentally expand the dirty epoch or clear dirty state while its writes are incomplete. Failed writes leave the dirty marker and recovery pointer intact. Dirty reconciliation sets gold_refresh_pending even when the previous attempt committed all writes before dying; active_gold_generation remains unchanged.

Current records are visible to direct Silver readers during a dirty recovery. Downstream publication must honor pipeline readiness and review state. No transaction across collections is claimed on standalone MongoDB.

## Dry run

Dry run acquires the shared lock for a stable view and performs manifest/schema/integrity checks, full parsing and business-operation analysis. It performs no MongoDB application or control writes. An in-memory overlay simulates earlier proposed writes when multiple historical snapshots overlap. Completed same-version snapshots remain skips. The writable coordination lock file is the only filesystem artifact; Bronze stays read-only.

## Tests and extension seam

```sh
uv sync --project services/transformer --frozen --group dev --python 3.12
uv run --project services/transformer --frozen pytest services/transformer/tests -q
```

The pure parser API is `transformer.silver.parsers.transform_snapshot(snapshot)`. `discover(root, contract_root, sources)` returns verified unique inputs and observation counts. The coordinator API is `run(config, db, sources=None, version='1.0.0', dry_run=False, after_write=None)`; the optional callback is an injected test seam after an acknowledged business write, not a production crash environment variable. Repository `apply_record` is independently testable. Integration/e2e tests are owned under tests/ and run only against isolated synthetic Docker projects before the main-agent-authorized real load.

No network provider requests are possible in the transformer. See docs/silver-validation.md for actual test/load evidence, stored BSON checks, real anomaly counts, representative documents and current limitations.

## Internal layout and retained source context

`bronze/manifest_reader.py` owns discovery and integrity; `silver/parsers.py` contains three small pure source adapters and shared normalization; `repositories/silver_repository.py` centralizes common guarded-upsert rules; `services/transformation_coordinator.py` owns execution/recovery tracking. The combined parser/repository modules avoid three duplicate persistence implementations while keeping analytical Gold calculations separate from Silver normalization.

Each completed file ledger also stores bounded source_summary: actual physical Parquet schema; SEC issuer CIK/name/classification and declared historical file references; RSS channel metadata/version. Issuer contact/address fields and article bodies remain only in Bronze. This context does not trigger additional file downloads. Date ordering is explicitly quantized to BSON millisecond precision; different hashes at indistinguishable acquisition timestamps require review rather than fabricated sub-millisecond precedence.


## Gold stage (calculation version 1.0.0)

```sh
docker compose run --rm transformer --stage gold --dry-run
docker compose run --rm transformer --stage gold
docker compose run --rm transformer --stage all
```

Gold reads the three active-generation Silver collections and relevant processing ledgers in bounded bulk queries. It never reads Bronze. `gold/calendar.py` uses pinned regular NASDAQ sessions, including early closes and DST. `gold/metrics.py` owns backward-looking calculations; `gold/aggregation.py` independently aggregates sources before joining onto every market session; `gold/coordinator.py` validates and publishes isolated generations. No additional dependencies or containers are introduced.

Adjusted returns use close[t]/close[t-n]-1 for n=1,5,20. Adjusted SMA windows are 5,20,60 sessions. `volatility20` is sample standard deviation (ddof=1) of 20 consecutive simple daily adjusted returns, without annualization. Average volume uses 20 sessions; volume change is volume[t]/volume[t-1]-1; intraday range is (high-low)/open. `price_change` is the observed close difference. Insufficient history, missing expected sessions and invalid denominators produce null. Required legacy `sma50_adjusted` and `volatility20_annualized` fields remain null for schema compatibility and are deprecated; they are not substitutes for approved metrics. Ratios are unrounded decimal ratios.

Events before open and during regular trading hours belong to that session. Events exactly at or after actual close, or on closed days, belong to the next session. SEC uses acceptance time; announcements use original publication time. Missing/unusable timestamps are excluded from alignment, explicitly reported in `unmapped_events`, and flag daily results. Publication time alone does not establish historical information availability.

Daily source counts are independent, with Silver record references. SEC base-form presence includes amendments, but original forms remain in the distribution. No combined unique corporate-event total is claimed. All sources have LIMITED coverage when observed; absent sources without successful ledgers are UNAVAILABLE. Zero observed events retains `total_count:null`, not a claim of complete zero reporting. Per-session range/reason flags distinguish observations within the available range from sessions outside it.

Reactions include all announcements and SEC 8-K/10-K/10-Q including amendments. For 1D/3D/5D windows, reference the preceding session's adjusted close and end on the first/third/fifth close starting at the effective session. READY, PENDING_PRICES, MISSING_REFERENCE and INVALID_SOURCE distinguish outcomes. Intraday events receive INCLUDES_PRE_EVENT_PRICE_MOVEMENT; no causal claim or cross-source event deduplication is made.

### Publication and recovery

The shared nonblocking writer lock serializes supported local writers. Readiness requires a clean Silver state, an active version/generation, no recovery and no review flag. Gold fully rebuilds into a new UUID generation. A canonical fingerprint covers all active Silver documents, relevant ledgers, source states, calculation version and calendar configuration. Bulk inserts are followed by persisted count and SHA-256 content checks; all inputs are read again immediately before publication.

One conditional pipeline-state update checks Silver version/generation/revision, CAS revision, old Gold pointer and readiness, then atomically changes the active Gold pointer and clears refresh pending. Standalone MongoDB needs no multi-document transaction. Readers must capture `active_gold_generation` once and filter both Gold collections by that value. They must not read all physical generations as one dataset.

Failures retain the previous active generation and unpublished partial rows, mark refresh pending where the captured state remains current, and record sanitized errors. Retry builds a fresh generation; old generations are not deleted automatically. Future retention must preserve any generation still in use by readers. A pointer committed before its audit update is recognized by persisted content checks; the next writable run repairs the audit. Identical inputs/calculation versions skip rebuilding only after active-generation count/hash validation. A corrupted active generation triggers a fresh build. Silver and Bronze remain unchanged.

Gold dry-run computes from currently persisted ready Silver without business or control writes. Combined dry-run first previews Silver, then previews Gold from currently persisted ready Silver; it does not pretend proposed Silver changes have been materialized. `--source` filtering is supported only with `--stage silver`. The combined writable stage holds the shared writer lock across Silver then Gold and proceeds only after successful Silver processing.

Test APIs: `build_gold(prices, filings, announcements, processed_files, state, generation_id, execution_id, built_at, calculation_version='1.0.0')` returns daily documents, reaction documents and summary. `run_gold(config, db, dry_run=False, calculation_version='1.0.0', after_write=None, before_publish=None)` exposes injected Python fault seams: `after_write(collection_name,total_written)` and `before_publish()`. These are test callbacks, not production crash configuration. See `docs/gold-validation.md` for independently verified runtime results.

## Automatic scheduling (Phase 14)

`python -m transformer.main --scheduled` runs the authorized in-process APScheduler 3.x service. Manual CLI defaults and business calculations remain unchanged. `TRANSFORMER_SCHEDULER_ENABLED=true`, `TRANSFORMER_RUN_ON_STARTUP=true`, `TRANSFORMER_CRON="*/5 * * * *"`, and `SCHEDULER_TIMEZONE=Europe/Madrid` are defaults. `TRANSFORMATION_VERSION` and `CALCULATION_VERSION` default to `1.0.0`; change only for reviewed version migrations. Invalid cron, timezone, flags or semantic versions fail configuration safely. Scheduled mode cannot be combined with manual stage/source/dry-run options.

Startup performs at most one check. The five-field wall-clock cron coalesces missed executions, permits one instance, and uses 60-second misfire grace; restarting does not replay historical intervals. DST follows configured timezone rules. A process-local guard plus the existing shared POSIX writer lock serializes startup, scheduled and manual transformation. A busy manual writer leaves pending work for the next cycle. Laptop suspension and stopped containers do not run jobs.

Each cycle reads finalized manifests, processing identities and current pipeline state under that lock. Completed unchanged snapshots produce no Silver rewrite, Gold rebuild, MongoDB audit insert or scheduler history entry. Empty Bronze remains pending without producing database records. Dirty Silver and recoverable failed files replay through the existing coordinator. Required manual review, version downgrade and incompatible recovery remain blocked. Gold-only pending work, changed calculation versions, invalid generation hashes and interrupted publication audit updates invoke the Gold coordinator directly. Existing partial-batch source handling and conditional publication are retained. Failed MongoDB connections retry next cycle without terminating the scheduler.

A dedicated bounded monitoring file at `${SCHEDULER_STATUS_ROOT:-/data/scheduler-status}/transformer.json` uses atomic replacement and at most 50 recent executions. Ten-second heartbeats run independently from processing. `last_checked_at` and `last_trigger` identify actual startup/scheduled checks; no-work checks update execution timestamps/duration but preserve the last successful processing timestamp. The file preserves history and success evidence across restarts. No-work polls and lock contention do not append history. Errors contain safe codes only. Gold appears as dependent on Silver, not as a separate cron job.

`python -m transformer.scheduler --healthcheck` checks initialization/running state and a heartbeat younger than 90 seconds. Operational processing failures do not imply dead scheduling. Explicitly disabled mode remains alive and monitored. SIGTERM stops scheduling, drains active work with independent heartbeat, then marks the process stopped. Forced termination preserves existing coordinator recovery boundaries. These checks do not prove dataset readiness or source freshness.

Scheduler health additionally verifies that APScheduler's dispatcher thread is alive; an unexpected thread exit marks monitoring unhealthy and stops the process. A separate nonblocking ownership lock, `.transformer-scheduler.lock` on the monitoring volume, permits only one scheduler process to publish `transformer.json`. A competing scheduler exits with `SCHEDULER_ALREADY_RUNNING` without modifying status. This ownership lock does not block manual transformation, which continues to use the existing shared writer lock.
