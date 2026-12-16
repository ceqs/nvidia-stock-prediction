> Current implementation: Silver and Gold run within one transformer. [Gold contract](../contracts/transformation/gold.md), [metrics](gold-metrics.md) and [validation](gold-validation.md) supersede earlier proposed Gold formulas and scope statements below. Historical design examples are retained for review provenance, not current output.

# Transformation pipeline design — MVP 1.0

**Status: Silver is approved. Gold is implemented, validated and Product Owner approved. Current runtime behavior is defined in the service guide, Gold contract and metric guide; original design examples below remain explicitly superseded historical projections.**

The evidence is in [data-profiling.md](data-profiling.md), the complete mappings and six actual-record Silver projections in [data-dictionary.md](data-dictionary.md), and collection/index contracts in [mongodb-design.md](mongodb-design.md). Dates below describe the supplied files, not independently authenticated corporate events or guaranteed historical completeness.

## Architecture and responsibilities

Retain the approved four-container MVP. One Python transformer runs two independently executable stages. Extraction state remains in immutable Bronze manifests; transformation state belongs to MongoDB control collections.

```mermaid
flowchart LR
    E[Extractor] --> B[Host Bronze files and final manifests]
    B -->|read-only mount| S[Transformer: Bronze to Silver]
    S --> MS[MongoDB: Silver]
    MS --> G[Transformer: Silver to Gold]
    G --> MG[MongoDB: Gold generations]
    S --> C[MongoDB: operational control]
    G --> C
    MG --> D[Dashboard]
    C --> D
```

Future component responsibilities: CLI/configuration selects stage and source; manifest discovery validates finalized contracts and resolves paths; source parsers normalize records; validators classify warnings versus errors; a repository layer owns guarded upserts and ledgers; Gold builders compute session analytics; the coordinator owns locking, execution state and publication. Keep these small modules in one service, not additional services.

Proposed dependencies: Python 3.12, uv with a committed lockfile, existing DuckDB-compatible Parquet reading, defusedxml, standard-library JSON/date/HTML parsing, PyMongo, and a separately validated exchange-calendar dependency or versioned calendar artifact. Pin compatible ARM64 versions during implementation. Do not fetch calendars implicitly at runtime. No HTTP client is required for transformation, and no Airflow, Kafka, Redis, sentiment or ML packages are proposed.

## Proposed execution interface

```sh
docker compose run --rm transformer --stage silver
docker compose run --rm transformer --stage gold
docker compose run --rm transformer --stage all
docker compose run --rm transformer --stage silver --source sec
```

These are future interfaces, not currently working commands. Default stage: all; default source: all. Reject source filtering for Gold because its products integrate sources. An explicit historical rebuild option selects an installed transformation version and persisted rebuild plan; it does not permit arbitrary code/version labels or an implicit downgrade. Exit codes proposed: 0 completed, 2 partial, 1 failed, 3 blocked by concurrent execution or unresolved recovery/review. Log execution ID, stage, source, processing identity, input/output counts, changed/unchanged/rejected records, duration and sanitized errors. Never log raw article bodies, contact details or credentials.

## Bronze to Silver algorithm

1. Acquire a single-writer OS advisory lock shared by all transformer invocations on a small writable runtime bind mount, separate from `/data/bronze:ro`. All Silver and Gold runs use this lock. A timeout-only database lease is insufficient without fencing; distributed workers are outside this MVP.
2. Discover only finalized manifest JSON files. For this bounded MVP, rescan all manifests each run and order observations by completed_at then batch_id; UUID filenames are not chronological cursors. Persist fingerprints to detect changed historical manifests. A discovery cursor is only an optimization and must not hide a late-arriving manifest. Validate the existing Bronze schema. Read successful source entries from COMPLETED **and PARTIAL** batches. Treat COMPLETED and UNCHANGED source statuses equivalently for candidate discovery. FAILED sources produce operational observations, never a data deletion or a fabricated successful file.
3. Resolve relative paths beneath the Bronze root, rejecting traversal and symlink escape. Validate sidecar agreement on source, checksum, record count, size and original extraction identity; stream-verify SHA-256 and size before parsing. Validate source structure independently. Do not trust a ledger entry alone when the referenced file has become missing/corrupt.
4. Identify work by **source + sha256 + transformation_version**. The seven observed manifests yield three initial work identities from eleven successful references. Record bounded first/last observation pointers separately from original extraction timestamps. A never-transformed UNCHANGED snapshot must run; an already completed identity normally needs no writes.
5. Persist a bounded input plan in etl_batches. Prevalidate each source before writes where practical (all current files fit). Equal-length SEC arrays must be zipped by their shared index, never independently filtered. Parse Parquet with Hive partition inference disabled. Apply the dictionary's optional-null and RSS wrapper rules.
6. Mark the pipeline singleton `silver_dirty=true` before the first business write. Upsert deterministic business keys with guarded snapshot precedence and normalized payload hashes. Use acknowledged writes; retain counts and source locators. Optional known anomalies are preserved with quality flags; malformed required identities or inconsistent SEC array lengths block the source before mutation.
7. Complete the file ledger only after all writes and reconciliation checks succeed. Independent sources may complete even if another source fails. Clear dirty state only after all mutations in the persisted plan are reconciled; advance the clean Silver revision/version/generation atomically in the singleton.
8. Record execution outcome COMPLETED, PARTIAL or FAILED independently of extraction outcome. Unresolved data conflicts use REVIEW_REQUIRED. Gold can run only against a clean, reviewable Silver revision. Preserve every Bronze byte throughout.

For this dataset, the proposed optional-field policy accepts 1,758 prices, 1,003 filings and 20 announcements. The malformed SEC item code is a flagged optional value, not a lost filing. Initial processing creates three successful file identities, not seven or eleven. The two failed SEC extraction results remain visible as operational history.

## States, interruption and replay

```mermaid
stateDiagram-v2
    [*] --> DISCOVERED
    DISCOVERED --> VALIDATING
    VALIDATING --> WRITING
    VALIDATING --> FAILED
    VALIDATING --> REVIEW_REQUIRED
    WRITING --> COMPLETED
    WRITING --> FAILED
    FAILED --> VALIDATING: explicit retry of same identity
    REVIEW_REQUIRED --> VALIDATING: reviewed resolution
    COMPLETED --> COMPLETED: verified repeat observation
```

An interrupted WRITING execution remains incomplete when its OS lock is released; the persistent dirty flag blocks Gold. A retry reuses the saved plan/rebuild ID, revalidates input integrity, and repeats idempotent upserts. Do not mark a crashed execution successful merely because some records exist. Record a new execution attempt while retaining the same logical file identity. A bounded retry policy covers transient database failures; validation/conflict errors require correction or review, not infinite retries.

```mermaid
sequenceDiagram
    participant T as Transformer
    participant B as Read-only Bronze
    participant C as MongoDB control
    participant S as MongoDB Silver
    participant G as MongoDB Gold
    T->>B: Discover final manifests and verify bytes
    T->>C: Resolve file identities and persist input plan
    T->>C: Set Silver dirty before writes
    T->>S: Guarded idempotent upserts
    T->>C: Reconcile counts and publish clean Silver revision
    T->>G: Build new unpublished generation
    T->>G: Validate counts and formulas
    T->>C: Compare-and-set active Gold pointer
```

MongoDB standalone gives single-document atomicity, not an atomic transaction across all these collections. The dirty flag, guarded replay, and generation pointer explicitly address that limitation. See [MongoDB atomicity documentation](https://www.mongodb.com/docs/manual/core/write-operations-atomicity/). A dashboard reads the active Gold pointer once per refresh and uses that generation for both Gold collections. It continues showing the previous generation during failures or rebuilds, with operational staleness displayed.

## Corrections and historical reprocessing

Within one logic generation, newer **original sidecar extraction timestamps** outrank older snapshots for the same business record. A repeated manifest must not make old bytes authoritative merely by referencing them later. Same timestamp with different payloads is a conflict, not a hash-sort tie-break. Older overlapping snapshots may add genuinely absent records, but cannot overwrite newer corrections. Missing records in a bounded new feed do not imply deletion.

A newer identical normalized payload updates authority/lineage without incrementing payload revision. Changed payload increments revision. Keep accession-number amendments as distinct filings; do not merge forms ending `/A` with original accessions. RSS modifications update the same stable identity, retaining original publication and separate modification timestamps.

**Provider A→B→A reversion requires explicit handling.** Deduplication can reuse A's old sidecar timestamp. Compare successful manifest observations against per-source authority watermarks to detect the reappearance of superseded content. The proposed conservative policy records REVIEW_REQUIRED and retains the prior Gold generation rather than silently skipping the new observation or downgrading B. Automatic content reactivation is a possible future policy, not claimed here.

A logic version change creates new processing identities and an explicit Silver rebuild generation. Persist the complete bounded replay plan, replay known snapshots in original timestamp order, and apply precedence within the new version. Existing unique business rows can be overwritten while dirty; direct Silver reads are therefore unsupported during rebuild. Rows not produced by the new validated union retain their old generation and are excluded from the new active view. This is different from treating absence in a normal single snapshot as deletion. Retry the same generation, not a fresh partial rebuild. Keep prior Gold published until validation completes; no automatic deletion/retention policy is introduced.

Incremental Silver work handles new content identities and observations. For this small dataset, fully rebuild Gold into a new generation after any clean Silver change: historical corrections can affect later returns, rolling windows and reactions. Validate both Gold collections, then compare-and-set the pointer against the expected clean Silver revision and transformation version. A failed build never switches the pointer. Retain prior generations pending retention review.

A source failure before any writes can leave its last validated data available with a stale/limited status, or UNAVAILABLE if never loaded. Gold may publish market-led analytics with these explicit event-source states if the readiness policy is approved. A failure after partial writes must be reconciled first. Market data is required; incomplete Silver mutations or unresolved precedence conflicts block publication.

## Trading sessions and analytical formulas

Use a versioned regular-session exchange calendar and `America/New_York` timezone, converting actual timestamps to UTC instants. Civil dates stay ISO date strings. Calendar verification over the full price range is still pending: the 68 absent weekdays are not 68 proven missing market sessions. Do not manufacture market rows or forward-fill absent prices. Calendar gaps must distinguish holidays from missing expected observations.

Regular-session analytics use the 09:30–16:00 Eastern core session, with calendar-specific early closes and DST. The official 2026 calendar confirms Thanksgiving closure on November 26 and 13:00 Eastern early close on November 27 ([Nasdaq notice](https://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2026-69), [NYSE calendar](https://www.nyse.com/trade/hours-calendars)). These checks do not certify every historical date.

Daily summaries use a market-session spine and left joins to events. No session is dropped because event collections have no matching records. Let C be supplied close and A supplied adjusted close, without assuming that C is historically unadjusted for splits:

| Metric | Proposed rule |
| --- | --- |
| Price change | C[t] - C[previous expected session] |
| Adjusted daily return | A[t] / A[previous expected session] - 1 |
| Moving averages | Arithmetic mean of A over 5, 20 and 50 complete consecutive expected sessions |
| Historical volatility | sqrt(252) × sample standard deviation (ddof=1) of 20 log(A[t]/A[t-1]) returns; requires 21 valid prices |
| Volume | Preserve source integer; do not infer missing volume as zero |
| Filing-date count/distribution | Group observed filings by filing_date and form; separate from effective-session counts |
| Effective event counts | Assign accepted_at (SEC) or published_at (RSS) using the session rule below |
| Freshness/coverage | Latest successful and failed extraction observations, original content extraction time, source date bounds and coverage state; never infer completeness from min/max alone |

Insufficient history or a missing expected session produces null for affected metrics plus a quality flag. Do not shrink windows silently. Returns are ratios (0.01 = 1%), volatility an annualized fraction. Retain numeric precision in storage; round only in presentation. The supplied adjusted-close adjustment basis and vintage are not independently verified; do not apply an additional split/dividend adjustment blindly.

## Event alignment and market reactions

Choose the earliest regular session whose close is strictly after the event timestamp. Pre-open events map to that session, intraday events to that session, and events at/after close to the next session. Weekend/holiday events map to the next session. Early-close days use their actual close, not 16:00. Missing/invalid required event timestamps block the source during Silver validation. A valid event timestamp with unavailable calendar alignment receives UNMAPPABLE status, null anchor_session and an explicit missing_reason.

For a window of h sessions (proposed h=1 and h=5), base is the session before the anchor and endpoint is anchor+(h-1). Reaction = A[endpoint]/A[base]-1. Intraday events carry a flag that the window includes pre-event price movement: daily data cannot isolate a post-event intraday return. Missing future endpoint or base prices produce PENDING_PRICES and null return, never zero or an invented price.

Keep one reaction per source event/window, including multiple same-day announcements. Candidate initial selection is 62 SEC 8-K records and all 20 RSS items; all other forms remain available in Silver and daily counts. Related SEC and RSS records can receive reviewed relationship annotations later, but no automatic merge, summed reaction return, unique-underlying-event count or causal attribution is justified. November 12 and 23 each have closely timed RSS/8-K records. On November 23, a separate Form 4 accepted at 21:54:28Z belongs to November 24 under this rule, although its filing_date is November 23.

Report observed counts separately from completeness: `observed_effective_count: 0` with `coverage: LIMITED` does not mean zero real events. Use `total_count: null` when completeness is unknown. RSS has only 20 current items; SEC additional historical indexes are absent. All RSS content has a later modification timestamp, and local observation is December 16: publication time does not establish that the currently downloaded text was historically available at that instant. No point-in-time predictive claim is made.

## Proposed Gold projections based on actual records

These are calculated design examples, not inserted documents or executed transformations. `preview-v1` is an explicit illustrative generation label. Values use observed ordered prices; a full authoritative session-calendar audit remains required before production READY status. They deliberately show `CALENDAR_REVIEW_PENDING`. Runtime build IDs/timestamps are omitted. Full documents will also contain input Silver revision/version, source-state summaries and lineage references defined in the MongoDB design.

```json
{
  "generation_id": "preview-v1",
  "symbol": "NVDA",
  "session": "2026-11-12",
  "close": 166.19000244140625,
  "adjusted_close": 165.9248046875,
  "volume": {
    "$numberLong": "747707600"
  },
  "price_change": -7.5399932861328125,
  "adjusted_return": -0.04340068587357826,
  "sma20_adjusted": 200.93135681152344,
  "sma50_adjusted": 215.59431732177734,
  "volatility20_annualized": 0.539555034839385,
  "sec": {
    "filing_date_count": 1,
    "observed_effective_count": 1,
    "total_count": null,
    "coverage": "LIMITED"
  },
  "announcements": {
    "observed_effective_count": 1,
    "total_count": null,
    "coverage": "LIMITED"
  },
  "quality_flags": [
    "CALENDAR_REVIEW_PENDING"
  ]
}
```

```json
{
  "generation_id": "preview-v1",
  "symbol": "NVDA",
  "session": "2026-11-23",
  "close": 165.0500030517578,
  "adjusted_close": 164.78662109375,
  "volume": {
    "$numberLong": "782593300"
  },
  "price_change": 39.52000427246094,
  "adjusted_return": 0.31482510149469656,
  "sma20_adjusted": 178.62401008605957,
  "sma50_adjusted": 205.75334884643556,
  "volatility20_annualized": 1.2623760403624973,
  "sec": {
    "filing_date_count": 2,
    "observed_effective_count": 1,
    "total_count": null,
    "coverage": "LIMITED"
  },
  "announcements": {
    "observed_effective_count": 1,
    "total_count": null,
    "coverage": "LIMITED"
  },
  "quality_flags": [
    "CALENDAR_REVIEW_PENDING"
  ]
}
```

```json
{
  "generation_id": "preview-v1",
  "symbol": "NVDA",
  "session": "2026-12-01",
  "close": 156.6699981689453,
  "adjusted_close": 156.4199981689453,
  "volume": {
    "$numberLong": "233019800"
  },
  "price_change": 4.1199951171875,
  "adjusted_return": 0.027007491010426765,
  "sma20_adjusted": 164.18259239196777,
  "sma50_adjusted": 199.15050247192383,
  "volatility20_annualized": 1.2846292104595,
  "sec": {
    "filing_date_count": 0,
    "observed_effective_count": 0,
    "total_count": null,
    "coverage": "LIMITED"
  },
  "announcements": {
    "observed_effective_count": 6,
    "total_count": null,
    "coverage": "LIMITED"
  },
  "quality_flags": [
    "CALENDAR_REVIEW_PENDING"
  ]
}
```

```json
{
  "generation_id": "preview-v1",
  "symbol": "NVDA",
  "event_source": "nvidia",
  "event_id": "nvidia:cbd7d968d7a9a1e5ab484b120074dbffe566b5244ca194b0e6dfe50fa6dff4e5",
  "event_at": {
    "$date": "2026-11-12T13:48:00Z"
  },
  "anchor_session": "2026-11-12",
  "window_id": "regular_1_session",
  "base_session": "2026-11-11",
  "end_session": "2026-11-12",
  "base_adjusted_close": 173.45277404785156,
  "end_adjusted_close": 165.9248046875,
  "adjusted_return": -0.04340068587357826,
  "timing_bucket": "PRE_OPEN",
  "status": "QUALITY_BLOCKED",
  "quality_flags": ["CALENDAR_REVIEW_PENDING"],
  "causal_attribution": false
}
```

```json
{
  "generation_id": "preview-v1",
  "symbol": "NVDA",
  "event_source": "nvidia",
  "event_id": "nvidia:3b38f7127b86a94d21615b502548591ed8ebcc2f5ad8905de0f99c7b40776984",
  "event_at": {
    "$date": "2026-11-23T13:55:00Z"
  },
  "anchor_session": "2026-11-23",
  "window_id": "regular_1_session",
  "base_session": "2026-11-20",
  "end_session": "2026-11-23",
  "base_adjusted_close": 125.3296890258789,
  "end_adjusted_close": 164.78662109375,
  "adjusted_return": 0.31482510149469656,
  "timing_bucket": "PRE_OPEN",
  "status": "QUALITY_BLOCKED",
  "quality_flags": ["CALENDAR_REVIEW_PENDING"],
  "causal_attribution": false
}
```

## Measurable acceptance scenarios for implementation

| Scenario | Required evidence / acceptance criterion |
| --- | --- |
| 1. COMPLETED with new snapshot | Verify hash/size/structure before writes; initial counts exactly 1,758 / 1,003 / 20 with three completed identities and valid locators. |
| 2. UNCHANGED, never transformed | Process it once despite status; output identical to processing its original COMPLETED reference. |
| 3. UNCHANGED, already transformed | Zero added business records and zero payload revision increments; retain the new observation separately. Detect superseded-hash reversion for review. |
| 4. PARTIAL extraction with two successes | Process both successful sources independently; retain failed source availability/freshness state. No fabricated third success. |
| 5. FAILED source in PARTIAL batch | No file processing or deletion for the failed entry; sanitized operational error records the manifest/source. |
| 6. Interruption after some Silver writes | Kill at a controlled write boundary; dirty state remains and Gold pointer does not advance. Retry yields exactly the uninterrupted business contents/counts with no duplicate keys. |
| 7. Corrected historical snapshot | Newer record wins; older replay cannot revert it; revision increments only for changed payload; Gold rolling/reaction outputs are recomputed. Equal-rank conflicts and A→B→A require review. |
| 8. Missing/corrupt Bronze | Missing path or changed SHA/size fails before that source mutates Silver; no successful ledger completion; other independent valid sources can run. |
| 9. Repeated transformation | Business payload hashes, counts and published analytics remain equal; audit executions may differ. Unique indexes reject duplicate identities. |
| 10. Logic version change | Three new versioned file identities for current inputs; persist/reuse a rebuild generation, replay full plan, exclude old-generation leftovers, validate before switching Gold. Crash/retry produces the same result. |

Additional acceptance checks: zero Bronze byte changes; reject path traversal; unequal SEC arrays must fail without truncated zip; preserve optional anomalies and amendment accessions; physical Parquet schema remains seven source fields; XML parsing disables unsafe entities. Source mappings must produce no unexpected missing required identities. Date parsing preserves civil/instant distinction. Test DST, weekends, holidays, early closes, intraday flags, multiple events, unavailable future prices and unknown-versus-zero coverage. Compare numerical examples within 1e-10 absolute tolerance for Double calculations. Validate sample standard deviation and complete-window handling independently.

Gold publication tests must interrupt between collections and immediately before pointer update: the old generation stays active. Concurrent transformer invocations must be rejected before writes. Count and lineage reconciliation must succeed before clearing dirty state; pointer updates must fail if expected clean revision/version changed. No dynamic downloads, secret values or article bodies may appear in logs. These are future tests, not claims that unimplemented behavior has passed.

## Review decisions and implementation sequence

| Decision pending Product Owner review | Proposed choice |
| --- | --- |
| Business keys and date/BSON conventions | Symbol/session, CIK/accession, source/stable announcement identity; civil strings and UTC Date instants; Double prices and Long volumes. |
| Coverage and source anomalies | Preserve optional anomalies with flags; limited coverage never implies complete event counts; verify calendar and market adjustment provenance. |
| Revision and reversion policy | Original snapshot precedence; same-rank conflict/reappearing superseded hash requires review. |
| Publication/recovery complexity | Single local writer, persistent dirty state, current Silver plus immutable Gold generations; no standalone multi-document transaction assumption. |
| Text retention | Keep full RSS HTML only in Bronze; Silver stores short descriptive fields and content references; future full-text normalization needs separate approval. |
| Gold definitions | Adjusted-close returns/SMA/volatility, 1/5-session descriptive event windows, 8-K plus RSS initial reaction selection. |
| Readiness and retention | Market required; explicit limited/unavailable event coverage allowed only with clean writes; retain generations until a separate retention decision. |
| Runtime foundation | Validate an ARM64 MongoDB image/digest and calendar package/version during implementation, not inferred from this analysis. |

After approval: (1) finalize Silver/Gold/control schemas and calendar fixtures; (2) introduce MongoDB configuration, authentication and indexes; (3) implement independent Bronze-to-Silver parsers and guarded writes; (4) validate recovery, integrity, corrections and version rebuilds; (5) implement Gold calculations and generation publication; (6) execute integration/acceptance tests before dashboard work. Scheduling, AI and ML remain deferred. No step has been implemented by this design task.

## Subsequent approved calendar and infrastructure update

The prior calendar-review statements describe the Prompt 09 checkpoint. The Product Owner subsequently approved pandas_market_calendars NASDAQ and supplied a version 5.7.2 reconciliation. Main independently reproduced all 1,758 dates with no missing/unexpected sessions and 68 weekday closures. See [MongoDB validation](mongodb-validation.md). Existing example calendar flags are retained as historical design projections, not current validation status. MongoDB infrastructure is now implemented; all transformation algorithms and actual loading remain deferred.

## Silver implementation checkpoint — historical boundary

The third Compose service implements only `--stage silver`, with sources all/huggingface/sec/nvidia and a database-read-only dry run. The authoritative [transformation contract](../contracts/transformation/README.md) and [service guide](../services/transformer/README.md) describe manifest discovery, integrity validation, pure normalization, guarded PyMongo persistence, correction authority, controlled version replay and saved-plan recovery. [Validation](silver-validation.md) records actual runs and tests.

At the Silver checkpoint there was no Gold/all implementation. The subsequent Gold section below supersedes this scope boundary. Silver changes only set gold_refresh_pending; active_gold_generation is preserved.

The implementation uses a shared named-volume POSIX lock and an optional recovery_execution_id linking the original execution plan. New inputs discovered during recovery are deferred to a subsequent normal run. Bounded source prevalidation avoids writing partially parsed data; a database interruption may still leave current Silver partially written, explicitly guarded by silver_dirty. Retry uses idempotent per-record comparisons and reconciles every planned identity before clearing the flag. Existing Gold readers must honor the prior active generation and readiness/review state.

Physical MongoDB contract 1.1 adds optional typed execution_summary/source_results, gold_refresh_pending and recovery_execution_id without weakening existing required fields, changing unique identities or granting broader privileges. Initial processing version is 1.0.0. Lower version labels and filtered version changes are rejected; changing the version label does not download alternate implementation code.

## Implemented Gold stage — current boundary

Gold reads current validated Silver and processing coverage, preserves every market session, independently aligns source events with the pinned NASDAQ calendar and calculates approved daily metrics plus 1D/3D/5D descriptive reactions. It uses full generation rebuilds, batched writes and conditional atomic publication. Silver parsing/correction logic is reused unchanged by the sequential all stage. Gold reads no Bronze for analytics and does not mutate Silver.

```mermaid
flowchart LR
    B[Immutable Bronze] -->|Silver stage| S[Validated Silver]
    S -->|Gold stage: calendar and metrics| G[Isolated Gold generation]
    C[Pipeline state and processing ledger] --> G
    G --> V[Count, content and input validation]
    V --> P[Atomic active generation pointer]
    P -. future .-> D[Dashboard filtered by generation]
```

The physical contract is additive 1.2. SMA60 and non-annualized simple-return volatility supersede SMA50 and annualized log-return examples. SEC reaction eligibility includes 8-K/10-K/10-Q and amendments; windows are 1D/3D/5D. Dashboard and scheduling remain outside the implementation scope. See the Gold contract for state transitions, recovery, dry-run policy and reader obligations.
