> Current approval: MongoDB, Silver and Gold are accepted. Earlier sections record historical phase boundaries; the baseline closure decision below governs the current task.

# Approved architectural decisions

The Product Owner approved the Bronze extraction MVP and these decisions on 2026-12-16. The long-term NVIDIA direction-prediction research remains deferred; no improvement from additional sources is assumed.

| Decision | Implemented now | Future scope |
| --- | --- | --- |
| Four-container Data Engineering MVP | Extractor | Transformer, MongoDB and Streamlit dashboard |
| Lightweight Python ETL | Python 3.12, uv.lock, httpx, DuckDB Parquet validation, defusedxml | Cleaning, integration and analytical aggregation |
| Filesystem Bronze | Original files under ./data/bronze, bind-mounted at /data/bronze | Transformer mounts Bronze read-only |
| Immutable original snapshots | Preserve original downloaded bytes; never reserialize or overwrite completed snapshots | Host backup/retention policy needs review |
| SHA-256 content deduplication | Verify persisted bytes and reuse valid matching snapshots per source | Business-record deduplication belongs to Silver |
| Metadata sidecars | Portable paths, counts, date bounds, provenance and checksums | Downstream lineage references |
| Atomic extraction batch manifests | Contract 1.0; final manifests are the publication boundary | Future transformer consumes successful references |
| Independent source execution | Individual CLI adapters and isolated batch failures; process lock | Additional orchestration only when authorized |
| MongoDB for Silver and Gold | No MongoDB service or Bronze payload persistence | One instance/application database for Silver, Gold and operational controls |
| Manual extraction before scheduling | One-shot Docker Compose commands | Automatic scheduling pending downstream validation |
| AI and ML deferred | No AI/ML packages or services | Sentiment, training, predictions and model registry require future authorization |

## Approved sources

- Hugging Face AmirTrader/YahooFinance: original NVDA daily Parquet snapshot.
- SEC EDGAR: NVIDIA main submissions JSON, CIK 0001045810. Historical indexes and individual documents are not downloaded.
- NVIDIA Newsroom: original press-release RSS/XML feed. Historical HTML scraping is not implemented.

Tiingo/GDELT proposals are superseded for the MVP. SEC requests require genuine user-supplied identification, conservative serial pacing and Retry-After handling; contact details remain in ignored local configuration.

## Closure checkpoint

Preserve the validated implementation and real Bronze files. Recheck existing offline tests, Docker persistence, shared schemas and source-file integrity without additional live downloads. Explicitly review and stage intended files for the local baseline commit on the existing branch. No push, new branch or downstream implementation is authorized. Acceptance evidence and limitations are recorded in bronze-validation.md.

## Approved MongoDB infrastructure decisions — 2026-12-16

This authorization supersedes the earlier closure-only restriction above. MongoDB infrastructure is implemented; ETL behavior remains future scope.

- One standalone MongoDB container, official explicit `mongo:8.0.40-noble` image; no replica set or other database technology.
- One `nvidia_analytics` database with the eight collection names in [contract 1.0](../contracts/mongodb/README.md). Persistent Docker named volume at /data/db; no Bronze payload copies.
- Authentication enabled; admin for initialization/maintenance, transformer find/insert/update on approved collections, dashboard find only on Gold and operational batches/files. Errors and Silver are not dashboard-readable.
- Localhost-only configurable host port, default 27017; internal Compose DNS mongodb:27017. Independent services; no extractor dependency on MongoDB.
- Strict BSON schemas and database unique constraints; explicit non-destructive reconciliation on existing volumes, not first-start scripts alone.
- Keep supplied close and provider-adjusted close separately; future returns use adjusted close with preserved provenance. Double prices/ratios, Long volumes/sizes, UTC BSON Date instants, YYYY-MM-DD civil/session strings.
- Nullable optional fields and flagged optional anomalies remain acceptable. Preserve SEC amendments as separate filings and announcement publication/modification separately. GUID primary identity, conservative stable URL fallback; no unique URL constraint that would conflate distinct GUIDs.
- Older snapshots must not overwrite newer corrections. Schemas retain authority/lineage fields; enforcing predecessor comparison is future guarded ETL update behavior.
- Approved future calendar: pandas_market_calendars NASDAQ regular sessions. Product Owner's 5.7.2 reconciliation independently reproduced: 1,758 sessions, zero missing/unexpected sessions, 68 weekday closures. Use actual close times, DST, holidays and early closes.
- Standalone publication uses an atomic compare-and-set on the existing etl_batches pipeline-state record. Schema and atomicity are tested now; dirty-state orchestration and Gold calculation/publication workflows remain unimplemented.

Full text retention, provider reversion handling, numerical analytics, retention/backups and detailed ETL readiness policies remain future implementation/review concerns. No commit or push is authorized by this task.

## Approved and implemented Silver processing — 2026-12-16

The Product Owner authorized the third container and loading the three existing real Bronze snapshots into Silver after isolated validation. No Gold processing was authorized.

- Manifest-driven discovery and original-file SHA-256 verification; successful references from PARTIAL batches are eligible. Historical failed extraction results are observations, not new transformation failures.
- Processing identity source + SHA-256 + transformation_version, initially 1.0.0. Business identity and extraction/transformation execution identities remain separate.
- Source normalization preserves supplied numeric precision, optional anomalies, separate amendments, publication/modification instants and original-file lineage. Full article bodies remain in Bronze.
- Guarded business-key writes compare normalized content and original acquisition authority. Newer identical contents advance authority without business revision changes; old snapshots cannot undo corrections. Rolling-feed absence never deletes history.
- Shared local POSIX lock on transformer_state, persisted recovery plan and dirty-state gate. New inputs are deferred while recovering the original plan. Abandoned executions are tracked and replay remains idempotent.
- Additive MongoDB physical contract 1.1: typed execution summaries/source results, gold_refresh_pending and recovery_execution_id. Strict validators, eight collections, unique indexes and least-privilege roles remain intact.
- Gold refresh pending is distinct from incomplete Silver writes. This service never changes active Gold publication or populates Gold.
- Controlled version changes require all sources; lower version labels are rejected. Dry-run parses/validates and simulates overlapping writes without changing database records.

Actual Silver acceptance evidence is in [silver-validation.md](silver-validation.md). Stop for Product Owner review before Gold; no commit, push or scheduling is authorized.

## Approved Gold implementation — 2026-12-16

The Product Owner approved Silver and authorized Gold inside the existing transformer; no additional container. The approved calculation version is 1.0.0, with pinned NASDAQ calendar 5.7.2, NY market times and UTC stored instants.

- Preserve the complete market-session spine. Use provider-adjusted returns, SMA5/20/60 and 20-session sample simple-return volatility without annualization. Null represents undefined metrics.
- Independently aggregate all observed SEC filings and announcements by effective session, preserving limited/unknown coverage. Base-form flags and reaction eligibility include amendments.
- Reaction eligibility: NVIDIA announcements plus SEC 8-K/10-K/10-Q; windows 1D/3D/5D anchored to the prior session adjusted close. These are descriptive, not causal.
- Full generation rebuild for changed inputs/calculation versions. Shared writer lock, full Silver fingerprint, persisted output hashes and conditional pipeline pointer publication on standalone MongoDB.
- Reuse an intact active generation on identical inputs; retain failed/historical generations. No automatic retention or deletion.
- Additive physical contract 1.2 keeps existing required fields, indexes and permissions. Deprecated required SMA50/annualized-volatility fields stay null.
- Dry-run writes neither business nor control records. Combined execution runs Silver before Gold, without triggering extraction.

See [Gold metrics](gold-metrics.md), [Gold contract](../contracts/transformation/gold.md) and [validation](gold-validation.md). Dashboard, scheduling, AI/ML and commits/push remain unauthorized.

## Approved manual pipeline baseline closure — 2026-12-16

Accept the completed three-service manual Data Engineering pipeline: heterogeneous Parquet/JSON/RSS sources, host filesystem Bronze, authenticated MongoDB Silver/Gold, persistent controls, idempotent snapshot processing and atomic Gold generation publication. Preserve existing business calculations and development data. Record the initial measured counts and 207-test acceptance in README and project status; these observations must never become hardcoded production limits.

Authorize one local commit of the reviewed implementation and documentation on the existing branch, after isolated regression checks and integrity verification. No source download, unnecessary Gold rebuild, dashboard, scheduling, AI/ML, data deletion, new branch or remote push is authorized.

## Approved coordinated API and dashboard — 2026-12-16

This scope supersedes the earlier four-container target and dashboard deferral. Implement five services, adding FastAPI analytics-api and Streamlit/Plotly dashboard concurrently through shared REST contracts and independent QA. Keep current ETL calculations, MongoDB permissions, immutable Bronze and published Gold unchanged.

- The backend uses the existing dashboard_reader account and is the sole dashboard database-access layer.
- Dashboard has REST configuration only, no database credentials/dependencies, no Bronze mounts and no ETL controls. Separate frontend/backend Docker networks limit connectivity.
- Related API requests pin the published generation; mismatches return409 and trigger frontend metadata/cache refresh. No unpublished generation or mixed-generation response is exposed.
- Operational counts disclose their evidence basis. Published-generation Silver input counts come from Gold execution control, avoiding permission expansion. Unknown counts remain null.
- No production mock-data fallback. Preserve null pending metrics, limited coverage and descriptive/non-causal reaction semantics.
- CSV export remains disabled pending source usage permission. Missing original URLs are not invented.
- Native dashboard and QA run concurrently with the explicitly allowed backend implementation-agent fallback because a newly created analytics_api custom profile is not exposed in the current selector.
- No source extraction, unnecessary Gold rebuild, scheduling, AI/ML, data deletion, new application service beyond the five approved, commit or push.

## Phase 14 automatic ETL — 2026-12-16

The Product Owner approved API/dashboard and authorized automatic extraction/transformation, read-only monitoring, isolated tests and one controlled real startup extraction. This supersedes historical scheduling deferrals above. Exactly five services remain; APScheduler 3.11.3 runs inside extractor and transformer. Compose defaults to scheduled mode while explicit one-shot CLI commands remain compatible.

Use a dedicated named monitoring volume with bounded atomic per-service files, read-only in API and absent from dashboard. No MongoDB schema, index, collection or permission changes are needed. Extractor remains independent from MongoDB. Existing Bronze and writer locks, snapshot identities, manual-review gates and conditional Gold publication remain authoritative. No-work transformer polls create no database audit records or new generations. Status heartbeat, successful check and provider freshness are distinct.

Use configured Europe/Madrid cron, bounded coalescing and startup checks rather than replaying missed historical runs. Gold follows useful Silver work or pending publication work; it has no independent schedule. Retain all historical raw files, business records and generations. No destructive retention, commits, pushes or branches are authorized.

## MVP 1.0 local baseline closure

The Product Owner accepted all five services and Phase 14 scheduling. Authorize one new local commit containing all reviewed MVP implementation, contracts, lockfiles, tests, synthetic fixtures and documentation. Preserve existing history and runtime data; do not amend, tag, branch, push, stop the application or introduce features. Historical phase restrictions above describe their original review checkpoints. The final closure validation is recorded in project-status.md.
