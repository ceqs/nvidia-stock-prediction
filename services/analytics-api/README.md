# NVDA Intelligence Analytics API

Read-only FastAPI backend for the NVDA Intelligence Streamlit dashboard. Python 3.12, Pydantic response models, pooled PyMongo, Uvicorn and locked uv dependencies. The dashboard never connects to MongoDB directly.

## Run

From the repository root:

```sh
docker compose build analytics-api
docker compose up -d mongodb analytics-api
```

Endpoints: /health (process liveness), /ready (database and published market readiness), /docs, /redoc, /openapi.json, plus versioned /api/v1 metadata, overview, market/history, market/summary, events, events/{source}/{event_id}, reactions, reactions/summary, pipeline/status, pipeline/executions and pipeline/metrics.

The shared [REST contract](../../contracts/analytics-api/README.md) defines exact response fields and filters. service/openapi.json is generated from the application and copied by the main integration agent into the shared contract directory. Never manually edit generated schemas.

## Configuration and access

MONGODB_HOST (mongodb), MONGODB_PORT (27017), MONGODB_DATABASE (nvidia_analytics), MONGODB_USERNAME, MONGODB_PASSWORD, MONGODB_TIMEOUT_MS (3000). Compose maps only the existing dashboard read-only database credentials into username/password; do not use administrative or transformer credentials. Credentials are excluded from settings repr, URLs and logs. Pool size is bounded at 20, with connection/server-selection/socket timeouts. Uvicorn access logging is disabled to avoid user search terms in routine logs.

The repository exposes only reads of gold_daily_summary, gold_market_reactions, etl_batches and etl_processed_files, plus ping. No mutations, source downloads, Silver queries, arbitrary Mongo expressions or credentials in API responses. The service is intended for localhost development via Compose, not unauthenticated public internet exposure.

## Consistency and query behavior

Capture pipeline-state once for each request. Query both Gold collections with that captured active generation. Response calculation/transformation versions come from that published generation’s documents/build, even if a newer Silver version is already active. Optional generation_id must match current publication; otherwise409 GENERATION_CHANGED tells the client to refresh metadata and clear generation-keyed caches. A previously captured generation remains a consistent response if publication changes while it is being read, because generations are retained and immutable. Never select generations from client-provided database queries.

Serving existing published Gold during Silver recovery or pending refresh is intentional and explicitly warned in response metadata. No publication returns503 for analytical routes; metadata and pipeline endpoints can still describe missing availability. MongoDB errors return sanitized503 responses. Liveness remains independent of database readiness.

Market dates are session civil strings, source timestamps UTC ISO, financial ratios unrounded and missing values null. Pagination is bounded at 2,000 rows, default100, with stable sorting. Dates are inclusive; event/reaction dates refer to effective trading sessions. Text search is a bounded literal case-insensitive substring, not a regular expression. Event list deduplicates reactions by source/event ID. SEC links are archive index URLs derived from preserved identifiers; no NVIDIA source URL is invented when Gold lacks it.

Daily history passes through stored metrics. Period statistics and comparative reaction aggregates are computed by this backend, never by the dashboard. Mixed-window reaction summaries apply all selected windows unless a window filter is supplied; the interface should explicitly choose a window for comparison. Descriptive reactions do not establish causality. Pending returns remain null.

## Operational counts

Bronze counts refer to the latest completed source snapshot per source in the active transformation version; unique processed snapshots count distinct source/checksum pairs. Silver counts are taken from the published Gold build's recorded input counts, including unmapped source events. They are not direct current Silver collection counts. Missing reliable build evidence produces null. Gold counts are measured from the captured published generation. Count-reduction ratios describe analytical cardinality, never storage bytes. Raw filesystem paths, error bodies and source payloads are excluded by typed DTOs.

CSV export permission is false because repository evidence does not establish dataset redistribution rights. Source coverage is explicitly limited; source dates and extraction timestamps are provided without asserting exhaustive history or historically available article text.

## Tests and schema generation

```sh
UV_CACHE_DIR=/tmp/nvda-api-uv-cache uv sync --project services/analytics-api --frozen --group dev --python 3.12
services/analytics-api/.venv/bin/python -m pytest services/analytics-api/tests -q
services/analytics-api/.venv/bin/python - <<'PY'
import json
from pathlib import Path
from analytics_api.main import app
Path('services/analytics-api/openapi.json').write_text(json.dumps(app.openapi(), indent=2) + '\n')
PY
```

create_app(repository=fake) is the explicit isolated testing seam. Fakes implement ping, pipeline, market(generation), reactions(generation), build(generation), executions and processed(version). No synthetic fallback is used by production. Local unit tests cover all endpoints, contract schemas, precision/null handling, pagination/filtering/search, generation changes, unavailable DB, missing publication, dirty-state warnings and operational provenance. Independent QA and live HTTP evidence are consolidated in docs/analytics-api-validation.md.

Current implementation uses bounded current-project data in memory for grouped summaries, event deduplication and pagination. This keeps small academic-dataset calculations deterministic without query-per-event behavior. Larger deployments should add server-side aggregation and resource limits without changing the public contract.

## Automatic ETL monitoring

Phase 14 adds read-only scheduling routes under `/api/v1/pipeline/schedules`. `SCHEDULER_STATUS_ROOT` defaults to `/data/scheduler-status`, mounted read-only from the dedicated Compose named volume. Scheduler health and bounded execution history remain visible even if MongoDB is temporarily unavailable. Status files never grant API write access or access to Bronze. API-derived health checks timestamp freshness independently of extraction/processing success. No manual ETL or scheduling modification endpoints exist.
