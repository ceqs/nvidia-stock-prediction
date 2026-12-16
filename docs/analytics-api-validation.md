# Analytics API validation — 2026-12-16

## Outcome

Implemented and validated the read-only API against existing published MongoDB Gold. Dashboard: http://localhost:8501. Swagger: http://localhost:8000/docs. MongoDB, analytics-api and dashboard remain running and healthy; no ETL execution, new source extraction, Gold rebuild, database mutation, commit or push occurred.

The approved starting commit is 9e2131addef1ff05a5b71aa5f52597a1936d10d6. Active generation remains gold:3528d7a7-1b16-411d-be9a-1052d34cd962, calculation/transformation version 1.0.0. Silver is clean, Gold refresh false, recovery null and review false.

## Delegation and parallel delivery

Main established contracts/analytics-api/README.md before implementation. A new analytics_api profile was created and TOML validated, but the current runtime selector did not expose that custom type. The explicitly permitted native worker fallback `/root/api_impl` owned the backend. Native dashboard `/root/dashboard_impl` and native qa `/root/fullstack_qa` ran concurrently. Configuration presence is not claimed as runtime invocation of analytics_api.

Dashboard client/layout work began while backend schemas/repositories were being implemented. QA prepared independent tests concurrently. Backend reported health/metadata/overview readiness; main built and started it, verified live counts and immediately notified frontend/QA. Dashboard integrated live routes while backend continued unit testing and review fixes. Subsequent coordinated fixes addressed published-version metadata, malformed response envelopes, UTC display, sanitized exceptions and visual layout. Main owns Compose, contracts, environment and consolidated evidence.

## Runtime and endpoint checks

Python 3.12 with uv.lock: FastAPI 0.168.1, Pydantic 2.14.4, PyMongo 4.20.3, Uvicorn 0.58.0. Docker build and Compose validation succeeded. The backend uses pooled read-only MongoDB connections, typed response projections and captured-generation filtering. Generated OpenAPI exactly equals the running /openapi.json.

All 16 final HTTP checks returned 200:

| Category | GET paths |
| --- | --- |
| Health | /health, /ready |
| API documentation | /docs, /redoc, /openapi.json |
| Overview | /api/v1/metadata, /api/v1/overview |
| Market | /api/v1/market/history, /api/v1/market/summary |
| Events | /api/v1/events, /api/v1/events/{source}/{event_id} using an actual selected event |
| Reactions | /api/v1/reactions, /api/v1/reactions/summary |
| Pipeline | /api/v1/pipeline/status, /api/v1/pipeline/executions, /api/v1/pipeline/metrics |

Live results: 1,758 market sessions, 106 eligible source events, 318 reactions, 316 READY and two PENDING_PRICES. Event records are deduplicated across windows. API market/reaction values were independently compared with actual stored Gold using relative tolerance 1e-12 and absolute tolerance 1e-10. Null pending returns remain null. Published-version metadata remains tied to Gold even if Silver advances.

Pipeline metrics report 2,781 Bronze snapshot records, 2,781 published-generation Silver input records, 2,076 active Gold documents and three unique processed snapshots. These are computed from authorized controls/Gold, not hardcoded and not arbitrary live Silver collection counts. They disclose count_basis and limitations. Analytical cardinality reduction is approximately 25.35%, not physical storage savings. All 1,003 SEC input records are accounted for, including the one outside available price sessions.

## Automated tests

| Scope | Passed |
| --- | ---: |
| Backend service unit tests | 33 |
| Independent isolated API cases | 12 |
| Independent live HTTP/deployment cases | 26 |
| Dashboard service unit tests | 15 |
| Independent dashboard client/formatting cases | 21 |
| Streamlit live/failure AppTest cases | 10 |
| Existing Bronze offline regression | 79 |
| Existing transformer unit regression | 35 |
| Existing isolated Docker regression | 93 |
| Total | **324** |

Final combined backend unit/isolation run:45 passed in 1.05 s. Final dashboard unit/client/AppTest run:46 passed in 4.78 s. Live API suite: 26 passed in 4.10 s. Existing Docker regressions: 93 passed in 254.17 s; offline: 79 passed in 0.85 s and transformer: 35 passed in 1.56 s. A non-failing Starlette test-client deprecation warning remains; live HTTP behavior passes.

Coverage includes every endpoint, exact OpenAPI consistency, date/pagination/search/source/type/window/status filtering, generation conflict 409, missing publication 503, unavailable database 503, malformed input 422, missing event 404 and unsupported write 405. Isolated tests verify unpublished exclusion, one captured pointer per response, dirty/recovery/refresh/review warnings, safe errors and unknown operational evidence returning null. Synthetic/destructive baseline tests use disposable test resources; development data was not modified.

## Read-only deployment and integrity

Actual authenticated connection privileges were inspected without attempting development writes: only find on gold_daily_summary, gold_market_reactions, etl_batches and etl_processed_files. Existing isolated MongoDB regression tests also verify unauthorized writes are rejected. No admin credentials or new permissions enter the API.

Runtime configuration checks confirm dashboard has no MongoDB variables, secrets, database/Bronze mounts, PyMongo/Motor dependency or shared direct network with MongoDB. Only the API bridges frontend/backend networks. Persistent startup excludes extractor/transformer. The local .env remains byte-identical.

Complete sorted-document SHA-256 fingerprints of all eight collections and the full pipeline-state document match before/after this task. All 14 Bronze files (three raw snapshots, three sidecars, seven manifests and lock) are byte-identical. Existing extractor/transformer/MongoDB implementations and Bronze/MongoDB contracts have no changes. No Gold generation was created.

## Reproduction

```sh
docker compose config --quiet
docker compose build analytics-api dashboard
docker compose up -d mongodb analytics-api dashboard
docker compose ps
curl -fsS http://localhost:8000/health
curl -fsS http://localhost:8000/ready
curl -fsS http://localhost:8000/api/v1/overview

services/analytics-api/.venv/bin/python -m pytest services/analytics-api/tests -q
RUN_ANALYTICS_ISOLATED_TESTS=1 services/analytics-api/.venv/bin/python -m pytest tests/e2e/test_analytics_isolation.py -q
RUN_ANALYTICS_HTTP_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_analytics_http.py -q
```

On a fresh checkout, sync service environments with `uv sync --frozen --group dev --python 3.12`. Never overwrite existing .env or print expanded Compose environments.

## Limits

The API uses bounded client pagination with small-dataset in-memory aggregation; large-scale database-side aggregation/caching is future work. It is localhost-only without public-user authentication/rate limiting. Old published Gold may remain available during Silver recovery, explicitly warned. Market freshness uses a three-calendar-day advisory threshold; this is not a provider SLA. Operational Silver counts represent the published Gold build's inputs. NVIDIA original URLs are absent from Gold and returned null. CSV export remains disabled until redistribution permission is established. Source completeness, adjustment vintage and causality limitations remain unchanged.

## Phase 14 extension

Two backward-compatible scheduling routes now read bounded operational files independently of MongoDB. Existing database permissions remain unchanged. Current regression counts, actual HTTP results and startup/cron evidence are in [scheduling validation](scheduling-validation.md). Earlier route counts describe the preceding acceptance checkpoint.
