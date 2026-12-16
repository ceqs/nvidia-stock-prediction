> Current implementation: physical contract 1.2 and [Gold metrics](gold-metrics.md)/[Gold validation](gold-validation.md) supersede earlier design projections below. Silver is populated with 2,781 real records. Gold uses 106 eligible events × 3 windows = 318 reactions and 1,758 daily summaries; earlier 164-reaction estimates are historical proposals. See the validation report for the published generation and actual runtime counts.

# MongoDB persistence design — MVP 1.0

**Status: MongoDB infrastructure and Silver are approved; Gold is implemented, validated and Product Owner approved. Physical contract 1.2 is authoritative for current database fields, indexes and roles. Earlier analytical proposals below are superseded by the current Gold metric guide.**

See [physical contract](../contracts/mongodb/README.md), [exact implemented field/index inventory](../services/mongodb/README.md) and [actual validation](mongodb-validation.md). All five business collections are now populated through authorized Silver and Gold execution; see the current Gold validation report for counts.

Use a single MongoDB instance and application database **nvidia_analytics**. Retain the eight proposed collection names; no additional application collection is necessary. Three native specialists independently inspected actual Bronze; see [data-profiling.md](data-profiling.md) for measurements and [data-dictionary.md](data-dictionary.md) for complete mappings and six Silver projections. Detailed execution states, Gold formulas and sample Gold projections are in [transformation-design.md](transformation-design.md).

## Approved collection inventory and future processing estimates

| Collection | Grain | Expected records after future initial processing | Primary unique index |
| --- | --- | ---: | --- |
| silver_market_prices | Current symbol/session | 1,758 | symbol + session |
| silver_sec_filings | Current subject CIK/accession | 1,003 | cik + accession_number |
| silver_announcements | Current source/stable announcement identity | 20 | source + identity_key |
| gold_daily_summary | One symbol/session per published generation | 1,758 per future initial generation; NASDAQ calendar reconciliation reproduced | generation_id + symbol + session |
| gold_market_reactions | Source event/window per generation | Depends on approved event selection; candidate 82 events x 2 windows = 164 documents, including pending states | generation_id + event_source + event_id + window_id |
| etl_batches | Execution summaries plus one discriminated pipeline singleton | One per future transform execution; singleton initialized now | _id |
| etl_processed_files | Content/logic processing identity | 3 initial logical entries for one version, not 11 or 7 | source + sha256 + transformation_version |
| etl_errors | Sanitized issue fingerprint per execution | Data-dependent warnings/errors, not fabricated here | execution_id + error_fingerprint |

The 82-event reaction candidate comprises 62 observed 8-K filings plus 20 RSS announcements. They remain source events, not 82 proven distinct underlying corporate events. Windows are proposed 1 and 5 regular trading sessions. Do not force 164 READY results: absent prices or unsafe alignment produce explicit pending/quality states. Other forms remain in Silver and daily distributions; extending reaction selection is configuration/version review.

```mermaid
flowchart LR
    B[Immutable Bronze snapshots and final manifests] --> P[etl_processed_files]
    R[etl_batches executions and pipeline state] --> P
    P --> M[silver_market_prices]
    P --> F[silver_sec_filings]
    P --> A[silver_announcements]
    M --> D[gold_daily_summary]
    F --> D
    A --> D
    M --> E[gold_market_reactions]
    F --> E
    A --> E
    R --> G[Active Gold generation pointer]
    G --> D
    G --> E
    P --> X[etl_errors]
```

Arrows indicate application-level provenance/dependencies, not MongoDB foreign keys.

## Common BSON and lineage conventions

Use one standalone MongoDB instance, application database `nvidia_analytics`, and the eight proposed collections unchanged. No Bronze payload collection, GridFS, time-series collection, replica set, extra broker or cache is required for this bounded local MVP.

Types: civil session/filing/report dates are canonical ISO strings YYYY-MM-DD, not fabricated midnight instants. UTC instants are BSON Date, not MongoDB's internal Timestamp type. Prices and ratios use Double to preserve the input's binary floating-point representation; no claim that Decimal128 creates original precision. Volume and byte counts use Long, even though observed volume presently fits signed 32-bit. Counts fit Int, with Long acceptable for operational totals. Nullable source fields use explicit null; booleans require explicit 0/1 conversion. CIK, accession and other identifiers remain strings. Provider names, USD currency/exchange metadata and calendars not present in the file are configured/proposed fields, never misrepresented as observed source columns.

All Silver documents require `_id` (deterministic string), `schema_version` (string), `transformation_version` (string including semantic config/parser version), `silver_generation` (string), `normalized_hash` (SHA-256 of canonical normalized business fields), `revision` (Long), `created_at`/`updated_at` (Date), `quality_flags` (array of controlled strings), and bounded provenance fields. Aligning with main consolidation, these are top-level `processing_id`, `source`, `source_sha256`, `source_extracted_at` (the original snapshot extraction Date), and `bronze_locator` (Parquet row/date; SEC recent array index/accession; RSS item index/GUID). Row indexes are locators within a hash, never business identity.

Original extraction batch ID and relative raw/sidecar paths resolve through processing_id to etl_processed_files; they need not be duplicated in Silver. Do not append every historical batch/hash to each Silver document. Older values remain reconstructable from immutable Bronze plus versioned processing records. `revision` counts accepted payload changes, not replays or file-level overlaps. Exact lineage for Gold is a build execution ID, input fingerprint, Silver revision/generation, source watermarks and contributing record references/rules. Foreign references are application-enforced; MongoDB does not provide foreign keys.

## Collection definitions

### silver_market_prices

Purpose/grain: current normalized NVDA daily price row per symbol and civil trading session. Required business fields: symbol string, session string, open/high/low/close/adjusted_close Double, volume Long, source string; common lineage fields above. Optional: currency/exchange/calendar identifiers only if explicitly configured and labeled, quality annotations. Preserve both supplied closing and adjusted closing values; do not overwrite supplied OHLC with an inferred adjustment.

Identity: `(symbol, session)` is sufficient only under the fixed single-provider daily dataset contract. Future multiple providers, intervals or competing price bases require a reviewed identity expansion, not silent last-writer-wins merging. Unique index `{symbol:1, session:1}` serves both identity and dashboard date-range queries; no redundant standalone session index initially.

Writes: deterministic upsert with source-precedence comparison; same normalized payload produces no revision increment. A corrected higher-ranked snapshot updates the existing session and records new lineage/hash; older snapshots cannot overwrite it. Absence from a later bounded snapshot is not a deletion signal. Relations: prices underpin daily Gold and reaction windows. Queries: sorted historical series, session lookup, rolling windows.

### silver_sec_filings

Purpose/grain: current metadata for one filing accession for a subject CIK. Required: cik string, accession_number string, form string, is_amendment bool, filing_date string, accepted_at Date, primary_document string, filing_size_bytes Long, is_xbrl bool, is_inline_xbrl bool, plus common fields. Nullable/optional: report_date string|null, act/file_number/film_number/primary_document_description string|null; items_raw string|null; item_codes array<string> when syntactically valid; core_type string|null; is_xbrl_numeric bool|null; amends_accession string|null only when explicitly evidenced. Do not duplicate issuer phone/address/person records into every filing. Retain needed issuer context such as symbol/issuer name from root by approved mapping, without using accession prefix as the issuer CIK.

Identity: unique `{cik:1, accession_number:1}`. Accession is observed unique here, but subject CIK makes future cross-issuer scope explicit. Query indexes `{cik:1, accepted_at:-1}` for timeline/reactions and `{cik:1, form:1, filing_date:-1}` for date/form distribution; add `{cik:1, filing_date:-1}` only if actual queries require it beyond the small initial data volume.

Reconstruct records by validating all parallel-array lengths before index-aligned zipping; never independent sort or truncating zip. `/A` forms remain separate accessions and count as separate filings. A changed record with the same CIK/accession is a correction revision subject to snapshot precedence. Full amendment-original linking is not inferable from suffix alone. Relations: SEC event identities in Gold reference this row, not a joined corporate-event claim. Queries: filing counts/form groups and accepted-time timeline.

### silver_announcements

Purpose/grain: one current normalized official announcement per stable source identity. Required: source string, identity_key string, symbol string, title string, canonical_url string, published_at Date, guid string when present, plus common fields. Optional/nullable: guid_is_permalink bool, source_modified_at Date, subtitle/description string|null, categories array<string>, content_type string, related_pages array<document>, media array<object{url:string,mime_type:string|null,size_bytes:Long|null}>, content_hash string, enclosures array<object{url:string,mime_type:string|null,size_bytes:Long|null}>; content_ref is required. Raw HTML remains in Bronze; optional bounded/sanitized body_text may be retained later only with documented parser/size policy and no script rendering. Never reproduce full body in design examples or Gold.

Observed identity permits GUID-as-permalink with conservative URL normalization. Use `identity_key` as the nonempty GUID (conservatively normalized if a permalink), otherwise stable normalized URL; retain original GUID/link. Unique `{source:1, identity_key:1}`. Query `{symbol:1, published_at:-1}`. No canonical_url unique index is implemented: distinct GUID identities must not be conflated. Opaque GUIDs remain exact; permalink GUID normalization lowercases scheme/host and removes default port/fragment, preserving path case and query parameters; absent GUID uses the same URL fallback. Collision review belongs to future transformation. Do not lowercase URL paths or remove arbitrary query parameters.

Revision handling: same key/newer snapshot with changed normalized content or source modDate creates an accepted revision; preserve publication and modification separately. A decreasing modDate is a quality conflict, not automatic newer evidence. Missing an old item in the 20-item feed does not delete it from Silver. Relations: announcement event IDs map to Gold; related SEC filings remain separate identities. Queries: chronological event timeline, publication counts, category filters (category index only if justified).

### gold_daily_summary

Purpose/grain: one NVDA trading-session summary per complete Gold generation; one active-generation document per session. Required: generation_id string, symbol string, session string, close/adjusted_close Double|null, volume Long|null, price_status string, price_change/adjusted_return/sma5_adjusted/sma20_adjusted/sma50_adjusted/volatility20_annualized Double|null, sec and announcements metric objects, coverage object, lineage object, calculation_version string, calendar_version string, built_at Date. Nullable metrics: returns or rolling statistics without sufficient history; total event counts when coverage is unknown; observed counts remain explicit integers. Explicitly separate observed counts from assertions of complete source coverage.

Unique `{generation_id:1, symbol:1, session:1}` also supports dashboard series queries after resolving the active generation. No unique symbol/session index across generations. Required relationships include the market Silver identity, aggregation window rules and source readiness/watermarks. Gold builds are immutable per generation; retries replace/upsert only their deterministic generation keys. All sessions remain even without observed corporate events. Recompute the whole ~1,758-row history for this MVP after accepted Silver changes; it is simpler than fragile incremental rolling-window invalidation.

### gold_market_reactions

Purpose/grain: one source-specific event, reaction-window definition and calculation version per Gold generation. Required: generation_id, event_source, event_id, window_id, symbol, event_at, timing_bucket, anchor_session, calculation_version, calendar_version, status, lineage, built_at. Civil session fields string|null; event/build times Date; return measures Double|null; window horizon Int. anchor_session is required nullable: UNMAPPABLE calendar alignment requires null and missing_reason. event_at remains a required valid Date because invalid required timestamps are blocked in Silver. Optional/nullable: end_session, reference/end prices, missing_reason, source_modified_at, related_event_ids (bounded only when verified or explicitly labeled candidate), ambiguity flags. Use `READY`, `PENDING_PRICES`, `UNMAPPABLE` or `QUALITY_BLOCKED` status; unavailable prices do not become zero returns.

Unique `{generation_id:1,event_source:1,event_id:1,window_id:1}` with calculation version fixed in generation contract; add `{generation_id:1,symbol:1,event_at:1}` for timeline and optionally status for pending work when query volume justifies it. Independent SEC and RSS records can describe one event: preserve both, label possible relationships; never add their returns together as causal effects. Higher Silver revisions produce a new Gold generation. Pre/during/postmarket and holiday mapping belongs to the reviewed transformer/calendar rules, not Mongo server timezone arithmetic.

### etl_batches

Purpose/grain: one transformation execution summary, plus one explicit `kind:'pipeline_state'` singleton (e.g. `_id:'pipeline-state'`) in the same control collection to avoid an extra collection. Run docs require `_id` UUID string, kind='execution', stage, requested_sources array<string>, transformation_version, calculation_version when Gold, status, started_at Date, completed_at Date|null, input_fingerprint, planned/succeeded/failed/skipped counts, and sanitized summary. Optional parent_execution_id/retry_of and bounded planned input IDs; do not append unlimited record-level history into a run document.

Pipeline singleton requires `silver_dirty` bool, active transformation version, active Silver generation/revision, per-source current snapshot rank and latest extraction-observation watermark, active Gold generation string|null, review_required bool and CAS revision Long. This separates observed extraction status from transformation completion. Keep full extraction history in the original manifests; the control singleton needs only bounded latest observations and relative manifest references.

Unique `_id` suffices; query `{kind:1,started_at:-1}` and `{kind:1,status:1,started_at:-1}` only if both query shapes are used. State transitions and CAS updates are single-document operations. Execution records are mutable while running then terminal summaries; retries create new execution IDs. Recovery must inspect nonterminal runs before allowing Gold.

### etl_processed_files

Purpose/grain: one transformation ledger entry per `(source, sha256, transformation_version)`. Required source/hash/version strings, deterministic processing_id/_id, original source paths and snapshot timestamp, state, first_seen_at/last_attempt_at Date, attempt_count Int, first/last execution references, record counters, and expected schema version. completed_at Date|null; error_code string|null; last-observed extraction batch/time and active applicability state may be optional. Paths remain relative to read-only Bronze.

Unique `{source:1,sha256:1,transformation_version:1}`; query `{transformation_version:1,state:1,source:1}` for pending/resume. Do not key by filename or extraction batch. An UNCHANGED extraction can create a previously unseen processing entry. State moves DISCOVERED -> VALIDATING -> WRITING -> COMPLETED; missing/corrupt/schema failures -> FAILED or REVIEW_REQUIRED. Retry can resume a nonterminal or failed entry under the writer lock, preserving counters/last execution; it must never imply that partially written records are a ready Silver dataset. Record `superseded_records` distinctly from validation rejection. Different transformation versions have different ledger rows even with the same source hash.

### etl_errors

Purpose/grain: one sanitized error fingerprint per execution/source/snapshot/record locator. Required _id string, execution_id, stage, source where known, error_code, severity, retryable bool, message string from approved vocabulary, first_seen_at/last_seen_at Date, occurrences Int; optional processing_id, extraction_batch_id, relative path, record locator, resolved_at Date and resolution reference. Never raw article bodies, request headers, personal contact or raw exception strings.

Unique `{execution_id:1,error_fingerprint:1}` for idempotent retry logging; query `{resolved_at:1,last_seen_at:-1}` or `{source:1,error_code:1,last_seen_at:-1}` according to actual operator needs. No TTL initially: operational failures are part of academic evidence; retention needs separate review. Errors do not mutate source snapshots. A missing file error can exist without an etl_processed_files record if source/hash cannot be trusted.

## Ordering and publication summary

Content identity is `source + sha256`; processing identity adds transformation_version. Extraction batch UUID identifies one HTTP execution, not a dataset. Original sidecar timestamp belongs to the first immutable snapshot. The latest successful extraction manifest is an observation of availability, not a reason to alter that timestamp. `source_date_min/max` is content range, not availability history.

Use a single transformer writer across silver/gold/all commands, protected by a POSIX lock on a dedicated writable shared transformer-state volume, never on read-only /data/bronze. Do not introduce a timeout-only database lease without fencing. A second process exits before writes. After a crash the OS lock releases, but persistent silver_dirty remains true until recovery reconciles all planned writes.

Before any Silver mutation, persist dirty state and execution plan. Prevalidate bounded input records, then perform deterministic upserts. Within one active Silver generation, lower original snapshot_extracted_at cannot overwrite a higher-ranked record. Equal timestamp/different content is REVIEW_REQUIRED; SHA lexicographic order is not a chronological truth. Newer identical record content can update the authority pointer without incrementing payload revision. Absent records from bounded snapshots are not automatically removed.

A reappearing already-known hash after a newer different hash (A -> B -> A) is ambiguous under original-sidecar precedence. Store latest successful observation watermark to detect it, set REVIEW_REQUIRED and retain the prior active Gold generation; do not silently advertise the source as current. Automatic observation-based reactivation is a deferred alternative requiring PO approval; it would need an activation identity separate from content-processing dedup. Rediscovering old manifests alone must never trigger reversion.

For a transformation logic/config change, issue a new version and a new controlled Silver rebuild generation. Mark dirty and replay the planned known snapshot set chronologically. First writes into that new generation may replace old-generation rows; subsequent writes enforce monotonic source precedence within the rebuild. Persist the same rebuild generation across retries. Activation requires all planned inputs to complete, expected row accounting and no unresolved conflicts. Old-generation rows absent from the valid rebuilt union need an explicit inactive/quarantine policy, not silent retention as valid v2 data. Do not mark the new version active early.

Gold refuses to read partial/dirty Silver. Build both Gold collections under a new generation ID using a fixed clean Silver revision/input fingerprint. Validate row counts, source coverage, formulas and lineage. Publish one active-generation pointer in pipeline-state using a compare-and-set on the expected clean Silver revision and active calculation version. Dashboard reads the pointer once and uses that generation for both collections. A failed/interrupted Gold build leaves the old pointer unchanged. Retain prior generations; cleanup policy is deferred. This provides a coherent published dashboard view on a standalone database without pretending a multi-document transaction occurred.

A COMPLETED/UNCHANGED source in a PARTIAL extraction is independently eligible; FAILED source results are observations/errors and provide no input. Successful other sources may transform. If a failure happens before mutations, source readiness stays at its last successful state; if after partial writes, dirty blocks Gold until replay succeeds. Full extraction history remains immutable and separate from mutable transformation state.

## Implemented Docker configuration

Official `mongo:8.0.40-noble` is pinned explicitly and verified as linux/arm64 on this Docker host. See [8.0 release notes](https://www.mongodb.com/docs/v8.0/release-notes/8.0/) for the selected supported patch line. Actual image digest, server version, health and tests are recorded in mongodb-validation.md. No amd64 emulation, replica set or additional permanent initialization container is used.

The named volume mongodb_data mounts at /data/db. MongoDB does not mount Bronze. Compose exposes only 127.0.0.1:${MONGODB_PORT:-27017}; internal DNS is mongodb:27017. Restart policy is unless-stopped, and the healthcheck authenticates the dashboard reader and verifies the pipeline singleton. Extractor remains independent with its original bind mount and CLI. Authentication is enabled; root is maintenance-only, transformer gets collection-specific find/insert/update on eight collections, dashboard gets find on Gold plus batches/files. No broad application readWrite role, delete, validator bypass or schema administration is granted. Local secrets remain in ignored .env; explicit reconciliation updates application credentials/roles without resetting data. Single-node persistence is not backup or high availability.

Official evidence consulted (documentation only, no dataset downloads):
- [Docker Official Image architectures](https://hub.docker.com/_/mongo)
- [MongoDB Docker named-volume guidance](https://www.mongodb.com/docs/manual/administration/install-community-docker/)
- [Single-document atomicity and multi-document limitations](https://www.mongodb.com/docs/manual/core/write-operations-atomicity/)
- [BSON types](https://www.mongodb.com/docs/manual/reference/bson-types/)
- [16 MiB BSON document limit](https://www.mongodb.com/docs/manual/reference/limits/)
- [ARM/kernel compatibility](https://www.mongodb.com/docs/manual/administration/production-notes/)
- [Version lifecycle](https://www.mongodb.com/legal/support-policy/lifecycles)

## Acceptance criteria and review decisions

Initial successful Silver counts: 1,758 / 1,003 / 20 with every row traceable to one of three hashes and original locators. Unique-index duplicates = 0. Replaying all seven manifests under one transformation version still produces those same business-row counts and only three file-processing identities. Partial writes + crash + retry must converge to the same payload hashes/counts as a clean run. Old snapshot replay must not change newer corrected rows. Version rebuild cannot expose mixed-version Gold. A failed Gold build must leave active_generation byte-for-byte unchanged. No missing coverage becomes a zero-event assertion.

Approved infrastructure/data conventions now include civil-date strings, Double prices/Long volumes, GUID-first identity, optional anomalies, separate amendments, original-snapshot correction protection and NASDAQ calendar choice. The physical storage and atomic pointer structure are implemented. Future ETL must implement guarded precedence/reversion review, rebuild orchestration, event-window formulas and publication readiness. Retention and performance sizing still require review; database schemas alone do not implement those workflows.

## Required field alignment and bounded control records

All Silver documents also require schema_version (for example `silver/1`), silver_generation, and transformation_run_id in addition to the dictionary's common fields. Silver primary data is a current projection; revision values and old contents are reconstructable from source hashes and locators, not an embedded full-history array. Runtime timestamps in design examples are omitted rather than invented.

`etl_processed_files` retains source_summary (optional BSON document): SEC issuer classification and declared historical references; RSS channel fields; Parquet physical schema. It holds original extraction_batch_id, source_url, file_path and metadata_path (strings), source_extracted_at (Date), sha256 (string), transformation_version/schema fingerprint (strings), counters (long), source record/date bounds and original record_count (long). The ledger keeps first/last observation pointers, not every manifest body. Source schema evolution is diagnosed here. An untrusted path/hash failure is logged before any successful file state is recorded.

`etl_batches` execution planned_inputs is bounded by the chosen small work chunk. A future large backlog must process multiple bounded executions, not a document with millions of paths. `source_results` and source-state maps contain only the three approved source keys; full immutable extraction history remains on disk. A successful discovery stores its last processed manifest cursor, relative path and manifest fingerprint; modified historical manifests are integrity conflicts. Failed extraction source results do not advance a successful-observation watermark.

`etl_errors.error_fingerprint` is required string derived from stage/source/processing identity/locator/code, excluding occurrence time. Store both warnings and hard failures, with severity to distinguish them; never copy full source text, issuer contact fields or private SEC headers into error messages. Known optional anomalies are quality warnings, not fictitious ingestion failures. No TTL/deletion is proposed.

Normalized payload hashes exclude database IDs, provenance, source observation times, runtime timestamps and revision counters. Define canonical field order, explicit nulls, finite Double serialization, and stable array order in a versioned normalization specification. A matching payload from a newer authoritative snapshot may update lineage without incrementing payload revision. Every replay should yield the same business contents, while execution audit times may differ.

## Minimal index plan and alternatives

Use the primary unique indexes above. Additional query indexes proposed now:

| Collection | Query index | Purpose |
| --- | --- | --- |
| silver_sec_filings | cik, accepted_at descending | Event-time range and latest filings |
| silver_sec_filings | cik, form, filing_date descending | Form/date distribution |
| silver_announcements | symbol, published_at descending | Timeline |
| gold_market_reactions | generation_id, symbol, event_at | Dashboard event timeline |
| etl_batches | kind, started_at descending | Recent executions; singleton excluded by kind |
| etl_processed_files | transformation_version, state, source | Pending/recovery work |
| etl_errors | source, error_code, last_seen_at descending | Operational diagnosis |

Primary compound prefixes already serve market and daily Gold range queries. Do not add text indexes, category indexes, redundant date indexes, sharding, time-series collections or a model registry now. Verify actual plans after implementation before expanding indexes. Dollar-sign notation in examples denotes BSON Extended JSON and is not an instruction to store wrapper objects literally.

## Controlled-generation details

Silver's unique business indexes span generations. During a logic upgrade, current rows can be overwritten while silver_dirty is true; direct ad-hoc Silver reads may therefore see an incomplete rebuild. The supported dashboard never reads Silver. Old rows not produced by the new validated union retain their old silver_generation and are excluded from the newly active Silver view rather than silently counted as valid v2 or automatically deleted. This applies only to explicit version rebuilds: normal bounded snapshot omissions never imply deletion. Any retry must reuse the persisted rebuild ID and input plan.

Gold generation keys allow multiple physical versions, with exactly one active document per session in the published generation. The pointer is a single-document atomic compare-and-set; it does not make all Silver writes transactional. Gold must not start while Silver writes are incomplete or a precedence conflict is unresolved. A source failing before mutation can retain its last validated data or be marked UNAVAILABLE; Gold may publish prices with limited/unavailable event coverage under the approved readiness policy, never invented zeros. Existing partial writes must be reconciled before publication. Prior Gold generations remain until a separately reviewed retention policy is approved.

**Alternative considered, not selected for this MVP proposal:** use latest successful extraction observations as activation ranks and automatically reactivate known hashes after provider reversion. This is feasible but adds a content-versus-activation state machine. The chosen proposal instead detects ambiguous reversion and requires explicit review; it must never claim automatic rollback support.

## Approved calendar evidence

The Product Owner supplied reconciliation of the 1,758 observed market dates against pandas_market_calendars 5.7.2 NASDAQ, 2019-12-16 through 2026-12-14. Main independently reproduced the result in a temporary environment: 1,758 expected sessions, zero missing sessions, zero unexpected sessions, 68 weekday closures. November 27, 2026 regular close is 18:00 UTC. Future transformer must use regular NASDAQ sessions, actual close times, early closes, holidays/weekends and America/New_York rules. No transformation/calendar runtime dependency was added to the extractor. This resolves session membership, not data value accuracy or point-in-time adjustment provenance.
