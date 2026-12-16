# MongoDB infrastructure — MVP 1.0

This service initializes one standalone authenticated MongoDB database, `nvidia_analytics`. It does not extract or transform data. Bronze stays on the host filesystem; no complete Parquet, JSON or XML payloads are accepted by the top-level collection schemas. The transformer implements Silver and is authorized to publish Gold; the dashboard consumes the read-only analytics API.

## Files and runtime

- `definitions.js`: versioned physical contract 1.2, eight BSON validators, index definitions, collection-specific roles and initial control state. Loading it defines `globalThis.NVIDIA_MONGODB`; it performs no database writes.
- `10-init.js`: official-image first-start hook; loads reconciliation using the temporary initialization connection.
- `reconcile.js`: administrative create/update operation for collections, validators, indexes, roles and application users. Safe to reapply against persistent storage; never drops collections/indexes or deletes records.
- `healthcheck.js`: authenticates as dashboard reader, checks ping and the pipeline singleton. It does not use administrator credentials for routine readiness.

The root Compose configuration pins the official native ARM64-compatible `mongo:8.0.40-noble` image. MongoDB storage uses the `mongodb_data` named volume at `/data/db`, not Bronze. Host access defaults to `127.0.0.1:27017`; internal clients use `mongodb:27017`. The extractor has no MongoDB dependency. No replica set or additional permanent initialization service is needed.

## Configuration and credentials

The ignored local `.env` supplies `MONGO_INITDB_ROOT_USERNAME`, `MONGO_INITDB_ROOT_PASSWORD`, `MONGODB_TRANSFORMER_USERNAME`, `MONGODB_TRANSFORMER_PASSWORD`, `MONGODB_DASHBOARD_USERNAME`, `MONGODB_DASHBOARD_PASSWORD`; the port uses `MONGODB_PORT`. Use distinct usernames and strong random passwords. Keep the existing SEC configuration unchanged. Never print `.env`, expanded Compose configuration or credential-bearing connection URIs in reports.

Root credentials authenticate in `admin`; application users authenticate in `nvidia_analytics`. The official image creates root only when its data directory is empty. Editing root credentials in `.env` does not rotate an existing root account: authenticate with the old administrator credentials and use an explicit reviewed administrative rotation, then update local configuration. Reconciliation updates application passwords and exact assigned roles to the current environment values. Reusing the same credentials is safe. Changing an application username creates the new account but deliberately does not delete the old account; revoke obsolete accounts through an explicit administrative operation after review.

| Account/role | Access |
| --- | --- |
| Administrator / root in admin | Initialization, reconciliation and administrative inspection; never normal ETL/dashboard traffic |
| Transformer / transformer_processor | `find`, `insert`, `update` on exactly the eight approved collections; no delete, drop, user management, schema/index administration or validation bypass |
| Dashboard / dashboard_reader | `find` on `gold_daily_summary`, `gold_market_reactions`, `etl_batches`, `etl_processed_files` only; no Silver/error access and no writes |

Operational monitoring collections must contain sanitized identifiers, counts, states and relative paths only; errors may contain additional diagnosis and are excluded from dashboard privileges. Collection-specific roles do not grant unrestricted `listCollections`; dashboard reads its known collections. Authentication is not TLS encryption: this local-only configuration relies on localhost/private Compose networking. Do not expose it on a public interface without a separate security design.

## Startup and reconciliation

From repository root, with local configuration present:

```sh
docker compose config --quiet
docker compose up -d mongodb
docker compose ps
docker compose logs mongodb
docker compose exec -T mongodb mongosh --quiet --nodb /opt/nvidia-mongodb/reconcile.js
docker compose run --rm extractor --help
```

The reconciliation command gets credentials from the container environment, never command-line arguments. After changing application credentials in local `.env`, recreate the MongoDB container to refresh its environment, then run reconciliation. Until the new account/password is reconciled, the dashboard-based healthcheck can be unhealthy. Do not reset the volume to rotate credentials. Never run `docker compose down -v` on the development environment.

Reconciliation first checks existing index names, ordered key patterns, uniqueness, partial-filter and incompatible options. A conflict fails explicitly and never silently drops/replaces an index. Then it creates missing collections or applies `collMod` with `validationLevel: strict`, `validationAction: error`, and creates missing indexes. Existing documents are not deleted or rewritten. Existing documents that violate an updated validator remain stored until a separately reviewed migration; strict validation rejects their future invalid updates. Operators should audit them before schema deployment. Unique-index creation fails if existing data conflict; no deduplication is attempted. Changes across collections are not transactional: fix the reported conflict and rerun. Unexpected extra indexes remain unchanged and require explicit review rather than automatic removal.

Only `_id: pipeline-state` in `etl_batches` is seeded using `$setOnInsert`. Reconciliation cannot reset its dirty/readiness/version or published generation fields. Initialization does not populate Silver or Gold business records; authorized transformer executions populate them. MongoDB has no built-in foreign-key enforcement: the transformer verifies references and record accounting.

## Inspect with mongosh without exposing credentials

Start the shell inside the container:

```sh
docker compose exec mongodb mongosh --quiet --nodb
```

Then use container environment values without printing them:

```javascript
const connection = new Mongo('mongodb://127.0.0.1:27017/?directConnection=true');
const admin = connection.getDB('admin');
admin.auth(process.env.MONGO_INITDB_ROOT_USERNAME, process.env.MONGO_INITDB_ROOT_PASSWORD);
const app = connection.getDB('nvidia_analytics');
app.getCollectionNames();
app.silver_market_prices.getIndexes();
app.getCollectionInfos({name: 'silver_market_prices'})[0].options;
app.etl_batches.findOne({_id: 'pipeline-state'});
// Read-only audit for an existing collection against the current physical contract:
load('/opt/nvidia-mongodb/definitions.js');
const spec = NVIDIA_MONGODB.collections.find(c => c.name === 'silver_market_prices');
app.silver_market_prices.countDocuments({$nor: [spec.validator]});
```

Never print `process.env`, authentication objects or user password hashes. For MongoDB Compass on macOS, use `mongodb://127.0.0.1:27017/nvidia_analytics?directConnection=true`, set Authentication to Username/Password, enter credentials privately, and set Authentication Database to `nvidia_analytics` for application users or `admin` for the administrator. Replace port locally if configured. Do not embed credentials in saved/shared URI examples. Compass administrative collection/index inspection requires the administrator; restricted dashboard users may not support Compass metadata discovery and are intended for application queries.

## Schema conventions and boundaries

Civil trading/filing/report dates are `YYYY-MM-DD` strings, not timezone-shifted midnight instants. Database regex validates the shape and basic month/day bounds; the transformer must validate real calendar dates and NASDAQ membership using approved pandas_market_calendars. Event, extraction and processing timestamps use BSON Date (UTC instants), never BSON Timestamp. Prices/ratios use BSON Double; source volume, file size, revisions and operational record totals use BSON Long; bounded counters use BSON Int. mongosh fixture writers should use `Double(...)`, `NumberLong(...)` and `NumberInt(...)` explicitly where required.

Every top-level collection rejects unknown fields. Optional fields may be absent; documented nullable fields accept explicit null. Numeric/source meaning, real-calendar validity, finite-number checks, OHLC relationships, timestamp ordering, canonical hashing, stale-snapshot guards and Gold formula correctness remain transformer responsibilities; schema validation cannot compare an update with a previous version. The database supplies typed fields and unique constraints, not ETL logic. No transformation is implemented here.

Silver common required fields: `_id`, `schema_version`, `transformation_version`, `silver_generation`, `normalized_hash`, `revision`, `created_at`, `updated_at`, `quality_flags`, `processing_id`, `source`, `symbol`, `source_sha256`, `source_extracted_at`, `bronze_locator`, `transformation_run_id`. SHA-256 values are lowercase 64-hex strings. Source payload paths and original extraction batch IDs resolve through `processing_id` into `etl_processed_files`; a business-row hash differs from a file hash. Optional source anomalies remain represented by null/raw optional values plus quality flags. No source body or raw payload field is defined.

Announcement `identity_key` uses a nonempty GUID as primary identity. Opaque GUIDs are preserved; permalink GUIDs use conservative URL normalization (lowercase scheme/host, remove default port/fragment, preserve path case and meaningful query parameters). Only absent GUIDs fall back to stable normalized source URL. The infrastructure stores this key but does not calculate it. There is no unique URL index: distinct valid GUIDs must not be silently conflated. Preserve original GUID/link and publication/modification instants. Unknown `related_pages` shapes require a contract update rather than silent field loss.

Gold common required fields: `_id`, `generation_id`, `symbol`, `calculation_version`, `calendar_version`, `built_at`, `lineage`, `quality_flags`. Required lineage: `build_execution_id`, `input_fingerprint`, `silver_generation`, `silver_revision`, `transformation_version`; optional source states, contributing IDs and rule reference. Coverage uses COMPLETE, LIMITED, UNAVAILABLE or STALE, with null total counts when completeness is unknown. Historical adjusted returns will use provider-adjusted prices; original close and adjusted close stay separate and source/hash preserve adjustment vintage.

## Collection contracts and indexes

The exact machine-readable required/optional fields and BSON validators are in `definitions.js`. The following inventory is generated from that source; optional nested fields and enums are described above and in the source itself. MongoDB also creates each collection's unique `_id_` index.

### silver_market_prices

| Field | BSON type / values | Required |
| --- | --- | --- |
| _id | string | yes |
| schema_version | string | yes |
| transformation_version | string | yes |
| silver_generation | string | yes |
| normalized_hash | string | yes |
| revision | long | yes |
| created_at | date | yes |
| updated_at | date | yes |
| quality_flags | array | yes |
| processing_id | string | yes |
| source | enum: ["huggingface","sec","nvidia"] | yes |
| symbol | string | yes |
| source_sha256 | string | yes |
| source_extracted_at | date | yes |
| bronze_locator | object | yes |
| transformation_run_id | string | yes |
| session | string | yes |
| open | double | yes |
| high | double | yes |
| low | double | yes |
| close | double | yes |
| adjusted_close | double | yes |
| volume | long | yes |
| currency | string,null | optional |
| exchange | string,null | optional |
| calendar_version | string,null | optional |
| adjustment_provenance | string,null | optional |

Indexes:
- `uq_market_symbol_session`: `{"symbol":1,"session":1}` UNIQUE.

### silver_sec_filings

| Field | BSON type / values | Required |
| --- | --- | --- |
| _id | string | yes |
| schema_version | string | yes |
| transformation_version | string | yes |
| silver_generation | string | yes |
| normalized_hash | string | yes |
| revision | long | yes |
| created_at | date | yes |
| updated_at | date | yes |
| quality_flags | array | yes |
| processing_id | string | yes |
| source | enum: ["huggingface","sec","nvidia"] | yes |
| symbol | string | yes |
| source_sha256 | string | yes |
| source_extracted_at | date | yes |
| bronze_locator | object | yes |
| transformation_run_id | string | yes |
| cik | string | yes |
| accession_number | string | yes |
| form | string | yes |
| is_amendment | bool | yes |
| filing_date | string | yes |
| accepted_at | date | yes |
| primary_document | string | yes |
| filing_size_bytes | long | yes |
| is_xbrl | bool | yes |
| is_inline_xbrl | bool | yes |
| report_date | string,null | optional |
| act | string,null | optional |
| file_number | string,null | optional |
| film_number | string,null | optional |
| primary_document_description | string,null | optional |
| items_raw | string,null | optional |
| item_codes | array,null | optional |
| core_type | string,null | optional |
| is_xbrl_numeric | bool,null | optional |
| amends_accession | string,null | optional |
| issuer_name | string,null | optional |

Indexes:
- `uq_sec_cik_accession`: `{"cik":1,"accession_number":1}` UNIQUE.
- `ix_sec_accepted`: `{"cik":1,"accepted_at":-1}`.
- `ix_sec_form_date`: `{"cik":1,"form":1,"filing_date":-1}`.

### silver_announcements

| Field | BSON type / values | Required |
| --- | --- | --- |
| _id | string | yes |
| schema_version | string | yes |
| transformation_version | string | yes |
| silver_generation | string | yes |
| normalized_hash | string | yes |
| revision | long | yes |
| created_at | date | yes |
| updated_at | date | yes |
| quality_flags | array | yes |
| processing_id | string | yes |
| source | enum: ["huggingface","sec","nvidia"] | yes |
| symbol | string | yes |
| source_sha256 | string | yes |
| source_extracted_at | date | yes |
| bronze_locator | object | yes |
| transformation_run_id | string | yes |
| identity_key | string | yes |
| title | string | yes |
| canonical_url | string | yes |
| published_at | date | yes |
| content_ref | object | yes |
| guid | string,null | optional |
| guid_is_permalink | bool,null | optional |
| source_url | string,null | optional |
| source_modified_at | date,null | optional |
| subtitle | string,null | optional |
| description | string,null | optional |
| categories | array | optional |
| content_type | string,null | optional |
| related_pages | array | optional |
| media | array | optional |
| enclosures | array | optional |
| content_hash | string,null | optional |

Indexes:
- `uq_announcement_identity`: `{"source":1,"identity_key":1}` UNIQUE.
- `ix_announcement_published`: `{"symbol":1,"published_at":-1}`.

### gold_daily_summary

| Field | BSON type / values | Required |
| --- | --- | --- |
| _id | string | yes |
| generation_id | string | yes |
| symbol | string | yes |
| calculation_version | string | yes |
| calendar_version | string | yes |
| built_at | date | yes |
| lineage | object | yes |
| quality_flags | array | yes |
| session | string | yes |
| close | double,null | yes |
| adjusted_close | double,null | yes |
| volume | long,null | yes |
| price_status | enum: ["AVAILABLE","MISSING","QUALITY_BLOCKED"] | yes |
| price_change | double,null | yes |
| adjusted_return | double,null | yes |
| sma5_adjusted | double,null | yes |
| sma20_adjusted | double,null | yes |
| sma50_adjusted | double,null | yes |
| volatility20_annualized | double,null | yes |
| sec | object | yes |
| announcements | object | yes |
| coverage | object | yes |
| open, high, low | double,null | optional |
| market_id | string | optional |
| adjustment_provenance | string,null | optional |
| return5_adjusted, return20_adjusted | double,null | optional |
| sma60_adjusted, volatility20 | double,null | optional |
| volume_change, average_volume20, intraday_range | double,null | optional |

Indexes:
- `uq_daily_generation_session`: `{"generation_id":1,"symbol":1,"session":1}` UNIQUE.

### gold_market_reactions

| Field | BSON type / values | Required |
| --- | --- | --- |
| _id | string | yes |
| generation_id | string | yes |
| symbol | string | yes |
| calculation_version | string | yes |
| calendar_version | string | yes |
| built_at | date | yes |
| lineage | object | yes |
| quality_flags | array | yes |
| event_source | enum: ["sec","nvidia"] | yes |
| event_id | string | yes |
| window_id | string | yes |
| event_at | date | yes |
| event_type, event_title | string,null | optional |
| timing_bucket | enum: ["PRE_OPEN","INTRADAY","AT_OR_AFTER_CLOSE","NON_SESSION","UNKNOWN"] | yes |
| anchor_session | string,null | yes |
| status | enum: ["READY","PENDING_PRICES","UNMAPPABLE","QUALITY_BLOCKED","MISSING_REFERENCE","INVALID_SOURCE"] | yes |
| base_session | string,null | optional |
| end_session | string,null | optional |
| base_adjusted_close | double,null | optional |
| end_adjusted_close | double,null | optional |
| adjusted_return | double,null | yes |
| window_sessions | int | optional |
| missing_reason | string,null | optional |
| source_modified_at | date,null | optional |
| related_event_ids | array | optional |
| causal_attribution | enum: [false] | optional |

Indexes:
- `uq_reaction_generation_event_window`: `{"generation_id":1,"event_source":1,"event_id":1,"window_id":1}` UNIQUE.
- `ix_reaction_timeline`: `{"generation_id":1,"symbol":1,"event_at":1}`.

### etl_batches

Execution document:
| Field | BSON type / values | Required |
| --- | --- | --- |
| _id | string | yes |
| kind | enum: ["execution"] | yes |
| stage | enum: ["silver","gold","all"] | yes |
| requested_sources | array | yes |
| transformation_version | string | yes |
| calculation_version | string,null | optional |
| status | enum: ["RUNNING","COMPLETED","PARTIAL","FAILED","REVIEW_REQUIRED","INTERRUPTED"] | yes |
| started_at | date | yes |
| completed_at | date,null | yes |
| input_fingerprint | string | yes |
| planned_count | int | yes |
| succeeded_count | int | yes |
| failed_count | int | yes |
| skipped_count | int | yes |
| summary | string,null | optional |
| parent_execution_id | string,null | optional |
| retry_of | string,null | optional |
| planned_inputs | array | optional |
| extraction_batch_ids | array | optional |
| silver_generation | string,null | optional |
| gold_generation_id | string,null | optional |
| gold_summary | strict object (see contract 1.2) | optional |
Pipeline singleton:
| Field | BSON type / values | Required |
| --- | --- | --- |
| _id | enum: ["pipeline-state"] | yes |
| kind | enum: ["pipeline_state"] | yes |
| schema_version | string | yes |
| silver_dirty | bool | yes |
| active_transformation_version | string,null | yes |
| active_silver_generation | string,null | yes |
| silver_revision | long | yes |
| source_states | object | yes |
| active_gold_generation | string,null | yes |
| active_calculation_version | string,null | yes |
| review_required | bool | yes |
| cas_revision | long | yes |
| updated_at | date | yes |

Indexes:
- `ix_batches_recent`: `{"kind":1,"started_at":-1}`.

### etl_processed_files

| Field | BSON type / values | Required |
| --- | --- | --- |
| _id | string | yes |
| processing_id | string | yes |
| source | enum: ["huggingface","sec","nvidia"] | yes |
| sha256 | string | yes |
| transformation_version | string | yes |
| schema_version | string | yes |
| schema_fingerprint | string,null | optional |
| extraction_batch_id | string | yes |
| file_path | string | yes |
| metadata_path | string | yes |
| source_url | string | yes |
| file_size_bytes | long | yes |
| source_extracted_at | date | yes |
| state | enum: ["DISCOVERED","VALIDATING","WRITING","COMPLETED","FAILED","REVIEW_REQUIRED"] | yes |
| first_seen_at | date | yes |
| last_attempt_at | date | yes |
| completed_at | date,null | yes |
| attempt_count | int | yes |
| first_execution_id | string | yes |
| last_execution_id | string | yes |
| record_count | long | yes |
| written_records | long | yes |
| rejected_records | long | yes |
| superseded_records | long | yes |
| error_code | string,null | optional |
| source_date_min | string,null | optional |
| source_date_max | string,null | optional |
| source_summary | object | optional |
| first_manifest_path | string | optional |
| last_manifest_path | string | optional |
| last_manifest_sha256 | string | optional |
| last_observed_batch_id | string | optional |
| last_observed_at | date | optional |
| applicability | enum: ["CURRENT","SUPERSEDED","REVIEW_REQUIRED"] | optional |

Indexes:
- `uq_processed_source_hash_version`: `{"source":1,"sha256":1,"transformation_version":1}` UNIQUE.
- `ix_processed_work`: `{"transformation_version":1,"state":1,"source":1}`.

### etl_errors

| Field | BSON type / values | Required |
| --- | --- | --- |
| _id | string | yes |
| execution_id | string | yes |
| error_fingerprint | string | yes |
| stage | enum: ["discovery","silver","gold","all"] | yes |
| source | enum: ["huggingface","sec","nvidia",null] | optional |
| error_code | string | yes |
| severity | enum: ["WARNING","ERROR"] | yes |
| retryable | bool | yes |
| message | string | yes |
| first_seen_at | date | yes |
| last_seen_at | date | yes |
| occurrences | int | yes |
| processing_id | string,null | optional |
| extraction_batch_id | string,null | optional |
| file_path | string,null | optional |
| record_locator | object | optional |
| resolved_at | date,null | optional |
| resolution_reference | string,null | optional |

Indexes:
- `uq_error_execution_fingerprint`: `{"execution_id":1,"error_fingerprint":1}` UNIQUE.
- `ix_errors_source_code_time`: `{"source":1,"error_code":1,"last_seen_at":-1}`.

Index purposes: business-key unique indexes prevent duplicate prices, filings and announcement identities; Gold generation indexes isolate published builds; processed-file uniqueness separates content/version identity from extraction observations; error uniqueness deduplicates one fingerprint within one execution. SEC accepted-time and form/date indexes serve timelines/distributions; announcement publication serves timelines; reaction generation/symbol/event time serves the dashboard; batch kind/start time serves recent executions; processed version/state/source serves recovery; error source/code/time serves administrative diagnosis. No TTL, text, redundant standalone date index, sharding or time-series collection is introduced.

Collection purposes/grain: Silver retains current normalized records per business identity; Gold retains analytical documents per generation/session or source-event/window; etl_batches holds one execution per `_id` plus the discriminated singleton; etl_processed_files holds one source/hash/logic-version; etl_errors holds one execution/fingerprint. SEC CIK/accession identity preserves amendments as separate filings. Nullable SEC report_date, is_xbrl_numeric and item_codes permit the observed anomalies; retain malformed items_raw and an INVALID_ITEM_CODES flag rather than losing the filing. Announcement subtitles may be null or empty. Historical corrections have version/revision/hash/provenance fields but require transformer guarded writes.

## Atomic publication and recovery contract

The singleton starts with no active Silver or Gold generation. The single transformer writer sets `silver_dirty` before mutation. Only a reconciled clean generation may be published. Gold publication is a single-document compare-and-set, not a transaction across collections. Required conditional publication pattern (implemented by the transformer, not initialization):

```javascript
app.etl_batches.updateOne(
  {_id: 'pipeline-state', silver_dirty: false, review_required: false,
   silver_revision: expectedSilverRevision, cas_revision: expectedCasRevision,
   active_transformation_version: expectedTransformationVersion,
   active_silver_generation: expectedSilverGeneration,
   active_gold_generation: expectedPreviousGoldGeneration,
   recovery_execution_id: null},
  {$set: {active_gold_generation: validatedGeneration,
          active_calculation_version: calculationVersion, gold_refresh_pending: false,
          updated_at: new Date()},
   $inc: {cas_revision: NumberLong('1')}}
);
// Require matchedCount === 1; otherwise publication failed and must be reviewed/retried.
```

The analytics API reads the active pointer once and uses it for both Gold collections exposed to the dashboard. Prior generations remain; no automatic deletion is authorized. File-processing states DISCOVERED → VALIDATING → WRITING → COMPLETED, plus FAILED/REVIEW_REQUIRED and attempt timestamps, support replay after interruption. Execution states remain separate from extraction batch states. The scripts do not implement those transitions, lock management, transformations, data insertion or aggregations.

## Validation

Independent Docker integration tests are owned by QA under `tests/integration/` and `tests/e2e/`. Run only isolated test resources and synthetic documents; never populate the development database with test fixtures. See `docs/mongodb-validation.md` for actual executed results, image architecture, persistence evidence and limitations. Infrastructure validation does not establish transformer runtime behavior.

## Silver control extensions — contract 1.1

Additive optional fields preserve compatibility with existing control records and fixtures. Validators remain strict; business validators, indexes and role privileges are unchanged.

- Execution `execution_summary`: nonnegative BSON Int counters `discovered_manifests`, `successful_references`, `unique_snapshots`, `historical_failed_results`, `processed_snapshots`, `skipped_snapshots`, `errors`; nonnegative BSON Long counters `records_read`, `inserted`, `updated`, `unchanged`, `rejected`, `stale`, `duplicates`, `failed`. Nested fields are optional to support summaries during execution.
- Execution `source_results`: at most three aggregate objects, each requiring `source` and `status`; optional record/snapshot/error counters use the types above. Status is COMPLETED, PARTIAL, FAILED, SKIPPED or REVIEW_REQUIRED. Never embed raw source records or arbitrary exception details.
- Pipeline `gold_refresh_pending`: optional BSON bool for backward compatibility. New seeds use false; reconciliation backfills false only when absent, preserving true and every existing publication/dirty-state field. Silver completion can set true without changing active Gold generation. It is distinct from `silver_dirty`, which denotes incomplete Silver mutation requiring recovery.

Python applications must use `bson.Int64` for the Long counters. Reconciliation does not execute transformations or publish Gold. Existing `planned_inputs`, `retry_of`, `silver_generation` and execution version fields retain recovery lineage.

- Pipeline `recovery_execution_id`: optional string/null, seeded or backfilled null only if absent. Before Silver mutation the transformer persists an execution's bounded `planned_inputs`, version and generation, then atomically marks dirty with this execution ID. Retries reference the original plan until reconciliation succeeds; this avoids duplicating recovery arrays/version fields on the singleton. A new attempt uses `retry_of` for execution history. Clearing recovery state must not change active Gold generation.


## Gold extensions — contract 1.2

This additive revision preserves all existing required fields, strict validation, indexes and role permissions. The old `sma50_adjusted` and `volatility20_annualized` fields remain required and nullable for compatibility; the new producer writes null because MVP calculations use SMA60 and unannualized sample volatility of twenty daily simple returns. New nullable Double metrics are listed above. Market lineage includes `market_id` and `adjustment_provenance` without embedding Silver or Bronze payloads.

Both event-count objects may contain Boolean `has_8k`, `has_10k`, `has_10q`, `has_amendment`, `has_announcement`; `record_ids` is a bounded array of nonempty string Silver identifiers. The producer uses relevant flags for each source and includes amendments in their base-form indicators while keeping source-record counts separate. Optional `within_observed_range` is Boolean/null; `coverage_reason` is a nonempty string. These two fields are also allowed in source-state coverage objects. Existing `source_date_min`/`source_date_max` hold coverage bounds. Being within observed bounds does not establish complete source coverage; unknown totals stay null.

Reaction `event_type` and `event_title` are optional nullable strings. `event_id` retains the source record identity. `MISSING_REFERENCE` and `INVALID_SOURCE` extend the existing status enum; `event_at` remains a required BSON Date. Missing required event timestamps cannot become fabricated dates: normal Silver validators reject them, and defensive calculations must report invalid input separately rather than inserting an invalid reaction.

Execution `gold_summary` is an optional strict object with optional fields for running-build compatibility: nonnegative BSON Int `daily_count`, `reaction_count`, `eligible_sec_count`, `eligible_announcement_count`; lowercase 64-character hexadecimal `daily_sha256`, `reactions_sha256`; Boolean `published`. The execution's existing `input_fingerprint` is authoritative for input identity. These persisted output hashes and counts permit generation integrity checks before idempotent skipping. A successful producer must fill its complete summary; optionality only preserves existing fixtures and in-progress records.

Publication requires a shared local writer lock, clean Silver, no unresolved review/recovery, expected Silver generation/version/revision and CAS revision, and the previous active Gold pointer. The transformer rechecks its full Silver input fingerprint after generation writes and validates persisted counts/hashes before the conditional pointer update. Dashboard readers capture the pointer once and filter both collections by that generation. Failure before publication leaves the old pointer intact. Failure after publication but before execution bookkeeping must be reconciled against the pointer and durable generation evidence; it must not overwrite the pointer with an older generation. Incomplete and historical generations are retained; cleanup requires a future reviewed policy. No multi-document transaction or replica set is required.

Reapply the existing reconciliation command after deploying definitions. It does not rewrite existing singleton `schema_version` or reset its publication/readiness fields; newly initialized state uses 1.2. Contract 1.2 is the deployed validator version, not a forced migration of historical record version labels. Real MongoDB validation is reported by the main integration task; static schema loading alone is not runtime acceptance.
