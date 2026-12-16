# MongoDB physical contract 1.2

The approved MVP database is `nvidia_analytics`, on one authenticated standalone MongoDB instance. Bronze remains immutable filesystem data. This contract provisions storage only; it does not implement ETL, record precedence checks, calendar alignment or analytical calculations.

## Authoritative definitions

[definitions.js](../../services/mongodb/definitions.js) is the executable BSON schema/index/role contract. It exports `NVIDIA_MONGODB` for mongosh and is applied by [reconcile.js](../../services/mongodb/reconcile.js). The definitions use BSON types rather than generic JSON serialization: applications must construct actual Date, Double and Long values, not store Extended JSON wrapper objects literally. Schema changes require reviewing the definitions, integration fixtures and this contract together.

| Collection | Business identity | Intended writer / reader |
| --- | --- | --- |
| silver_market_prices | symbol + session | transformer / transformer |
| silver_sec_filings | cik + accession_number | transformer / transformer |
| silver_announcements | source + identity_key | transformer / transformer |
| gold_daily_summary | generation_id + symbol + session | transformer / transformer, dashboard |
| gold_market_reactions | generation_id + event_source + event_id + window_id | transformer / transformer, dashboard |
| etl_batches | execution _id; reserved pipeline-state singleton | transformer / transformer, dashboard |
| etl_processed_files | source + sha256 + transformation_version | transformer / transformer, dashboard |
| etl_errors | execution_id + error_fingerprint | transformer / transformer; admin for diagnosis |

Administrative credentials are exclusively for bootstrap and maintenance. Transformer privileges are collection-scoped find/insert/update; no collection deletion, schema modification or validation bypass. Dashboard privileges are find on the two Gold collections and approved operational batches/files only. Error details and Silver are excluded from dashboard access. Host Docker access remains privileged and can inspect container environments; the local Compose setup is not a production secret manager.

## Data conventions

- Actual timestamps are BSON UTC Date. Session, filing and report civil dates are canonical `YYYY-MM-DD` strings. Regex validation establishes shape; the transformer must validate real calendar dates and NASDAQ membership.
- Prices and ratios use Double; source volume/byte counts use Long. Keep close and adjusted_close separate, with source hash, transformation version and provider adjustment provenance. Gold returns use provider-adjusted close; algorithms reside in the transformer.
- SEC report_date and is_xbrl_numeric allow null. Malformed optional items remain in items_raw with null item_codes and quality flags. Amendments have distinct accessions. Optional announcement subtitles allow empty strings/null; publication and modification are separate Date fields.
- Announcement identity uses a nonempty GUID first (opaque GUIDs remain exact). If a GUID is a permalink, normalize scheme/host case and remove default port and fragment, retaining path case and query parameters. If GUID is absent, apply the same conservative normalization to the stable source URL. No automatic cross-source merging. Identity normalization itself belongs to the transformer.
- Silver records reference a processing identity and immutable source checksum; original extraction batch/path metadata belongs to etl_processed_files. Extraction IDs, transformation executions and content identities are distinct.
- Schema/index validation cannot compare an incoming correction with the previous document. Guarded transformer updates reject older snapshot authority; this infrastructure does not claim database-enforced temporal precedence.

## Standalone publication contract

The only initial control record is `etl_batches._id = 'pipeline-state'`. It is operational initialization, not synthetic business data. First-start/reconciliation use insert-if-absent semantics and must not reset its readiness, revision or publication state.

The transformer marks Silver dirty before mutating business records, then reconciles its saved work before declaring a clean revision. A Gold build writes an unpublished generation. Publication is one atomic conditional update of pipeline-state, matching expected clean Silver revision/version, review state and CAS revision, then setting active Gold generation and incrementing CAS revision. Dashboard reads the pointer once per refresh. This is single-document compare-and-set, not a transaction over Silver/Gold collections. The transformer implements this publication protocol; the infrastructure defines and validates its storage.

Reconciliation creates missing collections/indexes, applies strict validators and reconciles application roles/users. It does not drop collections, truncate data, remove extra indexes or automatically rebuild conflicting indexes. Existing documents are not automatically repaired by collMod; audit and migration must be reviewed before schema tightening on populated databases. See [service operations](../../services/mongodb/README.md) for credentials, reconciliation and inspection commands.

## Additive Silver processing controls (1.1)

Optional typed execution_summary and source_results persist transformation accounting without weakening existing required fields. Pipeline fields gold_refresh_pending and recovery_execution_id distinguish deferred Gold refresh from incomplete Silver writes and reference the original persisted recovery plan. Reconciliation backfills missing defaults only; it never resets existing readiness or publication state. See [transformation contract](../transformation/README.md). Existing eight collections, business indexes and application permissions remain unchanged.

## Additive Gold contract 1.2

Existing required fields, unique identities, role permissions and strict validation remain intact. Daily summaries add typed OHLC, market reference, adjustment provenance, 5/20-session returns, SMA60, non-annualized simple-return volatility20, volume change/mean and intraday range. Existing SMA50/annualized-volatility fields remain required nullable compatibility fields; the approved producer writes null.

Event summaries add base-form/amendment/announcement flags, record references and explicit observed-range/coverage reasons. Reactions add event type/title and MISSING_REFERENCE/INVALID_SOURCE status alternatives. Execution gold_summary stores typed counts, content hashes, eligibility counts and publication outcome, enabling active-generation integrity verification. No new collection or wider privilege is required. See [Gold metric contract](../../docs/gold-metrics.md) and executable definitions for exact BSON fields.
