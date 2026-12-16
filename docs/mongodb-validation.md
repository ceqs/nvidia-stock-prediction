> Baseline closure: MongoDB, Silver and Gold are now Product Owner approved. This report preserves its original phase-specific evidence and counts. Current populated state and closure regression/integrity results are in [project status](project-status.md#manual-pipeline-baseline-closure--2026-12-16). Earlier no-commit or empty-collection statements describe that original checkpoint.

# MongoDB infrastructure validation — 2026-12-16

## Outcome and scope

Implemented and validated storage infrastructure for MVP 1.0. No transformer, Silver transformations, Gold calculations, dashboard, scheduling or AI/ML was implemented. No real Bronze records or synthetic test records were loaded into the development business collections. The development MongoDB container is left running and healthy for inspection.

Baseline HEAD remains `77e3fee6cf2ede2ec7fd5eb5b07b61366ec1b4d6`; no commit or push was made. Four untracked Prompt 09 design documents were present before this task and retained. mongodb-design.md was updated to distinguish physical implementation from future ETL proposals.

## Native agents and ownership

| Custom type | Execution identifier | Scope |
| --- | --- | --- |
| mongodb | /root/mongo_infra | services/mongodb initialization, validators, indexes, roles, reconciliation and service README |
| qa | /root/mongo_infra_qa | Independent synthetic fixtures, isolated Docker database acceptance tests and review |

Both used explicit native custom type selection and worked concurrently after shared interfaces were established. Main owned contracts, Compose, local environment, root docs and final execution. No sentiment, ML or transformer agent was invoked.

## Actual runtime

- Official image: `mongo:8.0.40-noble`; actual server `8.0.40`, build target `aarch64`, image OS/architecture `linux/arm64`.
- Pulled image digest: `sha256:6fe1fa3359df93c70add59458a3b799dfb9bed3354909ce77d8026227986248e`. Compose pins the explicit version tag, not a mutable `latest`; the resolved digest is evidence, not an additional Compose digest pin.
- Docker server: 29.10.2 arm64; Compose v5.8.1. No forced architecture/emulation.
- Development container: `nvidia-stock-prediction-mongodb-1`, healthy; host `127.0.0.1:27017`, internal `mongodb:27017`.
- Persistent named volume: `nvidia-stock-prediction_mongodb_data` (Compose logical name `mongodb_data`), mounted at `/data/db`.
- Authentication enabled; standalone, no replica set. Restart policy `unless-stopped`. Healthcheck uses dashboard credentials for ping and pipeline-state lookup, not administrator credentials.
- Only extractor and mongodb services are configured. Neither starts the other. The extractor bind mount/CLI is unchanged.

Version selection consulted [official 8.0 release notes](https://www.mongodb.com/docs/v8.0/release-notes/8.0/) and [official image tags](https://hub.docker.com/_/mongo/tags/); actual architecture and startup were measured locally.

## Actual database and index inventory

Database: `nvidia_analytics`. All eight collections have `validationLevel: strict` and `validationAction: error`. Every collection also has its automatic unique `_id_` index. There are **22 indexes total: eight automatic and 14 explicit**.

| Collection | Development records | Explicit indexes (U = unique) |
| --- | ---: | --- |
| etl_batches | 1 | `ix_batches_recent` (kind, started_at descending) |
| etl_errors | 0 | `uq_error_execution_fingerprint` **U** (execution_id, error_fingerprint); `ix_errors_source_code_time` (source, error_code, last_seen_at descending) |
| etl_processed_files | 0 | `uq_processed_source_hash_version` **U** (source, sha256, transformation_version); `ix_processed_work` (transformation_version, state, source) |
| gold_daily_summary | 0 | `uq_daily_generation_session` **U** (generation_id, symbol, session) |
| gold_market_reactions | 0 | `uq_reaction_generation_event_window` **U** (generation_id, event_source, event_id, window_id); `ix_reaction_timeline` (generation_id, symbol, event_at) |
| silver_announcements | 0 | `uq_announcement_identity` **U** (source, identity_key); `ix_announcement_published` (symbol, published_at descending) |
| silver_market_prices | 0 | `uq_market_symbol_session` **U** (symbol, session) |
| silver_sec_filings | 0 | `uq_sec_cik_accession` **U** (cik, accession_number); `ix_sec_accepted` (cik, accepted_at descending); `ix_sec_form_date` (cik, form, filing_date descending) |

The single etl_batches record is `_id: pipeline-state`, `kind: pipeline_state`, with dirty/review flags false, Silver and CAS revisions zero, empty source state, and null active transformation/Silver/Gold/calculation identifiers. Reconciliation preserves this record using insert-if-absent. It is not a transformation execution or synthetic business record.

## Schemas and access

Exact BSON required/optional fields and index purposes are documented in [service README](../services/mongodb/README.md) and executable [definitions](../services/mongodb/definitions.js), governed by [contract 1.0](../contracts/mongodb/README.md).

Strict schemas reject unknown top-level payload fields and invalid required/type values. They support nullable SEC report dates/numeric-XBRL flags, flagged malformed optional item codes, empty/null announcement subtitles, source modification timestamps, Double prices and Long volumes/sizes, UTC Date instants, date-only strings and explicit lineage. Initial business counts are zero: the previously profiled 1,758/1,003/20 rows are future loading estimates.

| Principal | Verified privilege scope |
| --- | --- |
| Administrator | Authenticates in admin; initializes and maintains database |
| transformer_processor | find/insert/update on eight approved collections; delete/create/drop/collMod/validation bypass denied |
| dashboard_reader | find on two Gold collections and etl_batches/etl_processed_files; all writes, Silver and etl_errors reads denied |
| Unauthenticated / wrong password | Reads/authentication denied |

Separate strong random local credentials were generated only in ignored .env; existing environment content including SEC_USER_AGENT was preserved byte-for-byte as its original prefix. File mode is 0600. No passwords or private SEC identity are recorded in Git-visible files, reports, connection examples or command arguments. Docker administrators can inspect container environments; this is a local development configuration.

## Executed tests

| Check | Actual result |
| --- | --- |
| Real MongoDB Docker acceptance suite | **27 passed in 27.02s** |
| Existing Bronze offline regression suite | **79 passed in 0.77s** |
| Existing Bronze Docker persistence test | **1 passed in 0.97s** |
| Compose configuration | config --quiet passed |
| Extractor command | compose run --rm extractor --help passed |
| Development reconciliation | Succeeded on existing volume, eight collections |
| Protected file integrity | 35 protected files unchanged, including all 14 Bronze files, extractor and Bronze contracts |
| Credential/ignore checks | .env/data ignored; actual local secrets absent from Git-visible files |
| Calendar reconciliation | Independent 5.7.2 NASDAQ comparison matched all 1,758 dates |

The 27 database cases cover native architecture/startup/health, collection/index inventory, valid/invalid/missing/unknown-field documents in every collection, optional anomalies, unique identities in every collection, a different transformation version, authentication, collection-scoped permissions, denied writes/administration/bypass, conditional atomic pointer updates, repeated initialization, persistence, repair of missing schema/index definitions, and safe rejection of conflicting indexes. See [QA acceptance matrix](../tests/integration/mongodb-acceptance.md).

Tests use separately generated credentials, a unique `mongo-qa-*` Compose project, isolated localhost port and that project's own named volume. Synthetic documents never enter development storage. Cleanup removes only those test resources. The development volume was not deleted or reset. No development `down -v` command was run.

Persistence evidence: synthetic collection counts and an active-generation sentinel survived two reconciliation runs and forced container recreation in the isolated project. Conflicting-index verification retained the conflicting index and sentinel record until the test explicitly restored its own fixture. Nonmatching CAS revisions changed zero pointer records. This tests single-document publication primitives, not an implemented ETL workflow.

Issues found and resolved: MongoDB rejected empty required arrays in optional-only nested schemas; the schema builder now omits empty required arrays. The existing development volume was repaired using reconciliation rather than reset. Three negative authorization assertions initially expected returned errors, but mongosh throws code-13 exceptions; QA corrected the assertions while preserving strict denial-code checks. The final complete suite passed after both corrections.

## Reproduction and inspection

From repository root, with populated ignored local configuration:

```sh
docker compose config --quiet
docker compose up -d mongodb
docker compose ps
docker compose logs mongodb
docker compose exec -T mongodb mongosh --quiet --nodb /opt/nvidia-mongodb/reconcile.js
docker compose run --rm extractor --help
services/extractor/.venv/bin/python -m pytest services/extractor/tests tests/integration -q
RUN_DOCKER_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_docker_persistence.py -q
RUN_MONGODB_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_mongodb_infrastructure.py -q
```

On a fresh checkout, establish the documented extractor development environment with uv sync --frozen before using its Python path. No new Python dependency is needed for MongoDB tests; they invoke Docker/mongosh. Live provider downloads are unnecessary.

Compass URI: `mongodb://127.0.0.1:27017/nvidia_analytics?directConnection=true`. Enter credentials privately in Compass Authentication settings. Authentication database is nvidia_analytics for application users or admin for the administrator. Use administrative credentials only for maintenance/metadata inspection; restricted application roles intentionally lack general metadata discovery. See service README for safe interactive mongosh index/validator inspection.

## Calendar evidence and limits

Product Owner supplied NASDAQ reconciliation using pandas_market_calendars 5.7.2. Main reproduced it in a temporary uv environment without modifying extractor/project/global dependencies: range 2019-12-16–2026-12-14, expected and actual 1,758 sessions, zero missing/unexpected sessions, 68 weekday closures. November 27, 2026 closes at 18:00 UTC. Future transformer must respect actual closes, early closes, holidays, weekends and America/New_York DST. No dataset downloads occurred.

Schema validation is not full business validation: finite numbers, OHLC relationships, real-calendar validity, cross-document references, correction precedence, canonical hashes and Gold calculations remain future ETL work. Schema tightening does not repair previously stored invalid records. Reconciliation preserves extra indexes and renamed old users; explicit reviewed migrations/revocation are needed. Standalone storage has no multi-document transaction/HA guarantee; backups, restore validation, production TLS/secrets, retention and image upgrades remain future operational work. Market calendar coverage does not prove price correctness or SEC/RSS completeness.

## Working tree boundary

Changed root integration/instructions/environment template and project documentation; added MongoDB service scripts/README, physical contract, validation report and independent QA fixtures/tests. Retained existing Prompt 09 design files. The ignored .env has only appended MongoDB local settings. No existing source payloads, extractor logic or Bronze contracts changed. No commits, branches or remote pushes were created.
