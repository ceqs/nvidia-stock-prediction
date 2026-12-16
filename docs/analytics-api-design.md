# NVDA Intelligence Analytics API

## Approved architecture

The API is the exclusive dashboard data-access layer. It uses Python 3.12, FastAPI, Pydantic, PyMongo, Uvicorn and locked uv dependencies. Existing ETL calculations, MongoDB contracts and published Gold data remain unchanged. The backend runs as a read-only application using the existing dashboard_reader account; no new database permission is granted.

```mermaid
flowchart LR
    X[Extractor: scheduled / one-shot] --> B[Host filesystem Bronze]
    B -->|read only| T[Transformer: scheduled / one-shot Silver and Gold]
    T --> M[(MongoDB)]
    Browser --> D[Streamlit dashboard :8501]
    D -->|HTTP REST on frontend network| A[FastAPI analytics-api :8000]
    A -->|read-only account on backend network| M
```

The API joins backend and frontend Docker networks. MongoDB/transformer use backend; dashboard uses frontend only. Extractor remains independent. Host ports bind only localhost. Starting the complete Compose application starts ETL schedulers and their configured startup checks. Starting only mongodb, analytics-api and dashboard does not trigger ETL.

## REST and consistency

The authoritative minimum interface is [REST contract](../contracts/analytics-api/README.md); generated [OpenAPI](../contracts/analytics-api/openapi.json) describes exact request/response types. Interactive documentation is served at /docs and /redoc.

```mermaid
sequenceDiagram
    participant UI as Dashboard
    participant API as FastAPI
    participant DB as MongoDB
    UI->>API: GET metadata
    API->>DB: Read pipeline publication pointer
    API-->>UI: Metadata and generation ID
    UI->>API: Market/events/reactions with generation_id
    API->>DB: Resolve pointer once and query captured generation
    alt Publication changed
        API-->>UI: 409 GENERATION_CHANGED
        UI->>UI: Clear generation cache and refresh metadata
    else Same published generation
        API-->>UI: Typed response and generation metadata
    end
```

Only published Gold generations are exposed. A response never mixes generations. A retained published generation remains readable during a pending refresh or Silver recovery, with explicit warnings; uncommitted analytical data is never read. Missing publication and database unavailability receive sanitized 503 errors. Liveness and readiness are separate.

## Endpoints

Health: /health and /ready. Versioned routes: metadata, overview, market/history, market/summary, events, events/{source}/{event_id}, reactions, reactions/summary, pipeline/status, pipeline/executions and pipeline/metrics. Request validation covers dates, bounded pagination, source/type/search, window/status and generation. Clients cannot supply arbitrary MongoDB queries. No write endpoint exists.

Ratios preserve precision; absent metrics remain null. Event lists deduplicate source/event identity across reaction windows and cover reaction-eligible source events only. Period summaries and reaction comparison statistics are backend calculations; the dashboard formats and visualizes them without redefining Gold business metrics.

## Operational reporting

No Silver collection access or extra permissions are introduced. Published-generation Silver input counts come from the completed Gold execution summary; Bronze record observations come from completed source snapshot ledgers with their counting basis disclosed. They are not live arbitrary Silver collection counts or storage-size savings. Missing reliable evidence is null. Runtime paths, credentials and raw exception/error payloads are excluded from public responses.

Source coverage remains limited. SEC archive index links can be derived from validated CIK/accession identity; missing NVIDIA URLs are null rather than guessed. CSV redistribution is disabled until dataset usage permission is established. This does not prevent live on-screen analytics.

## Reference guidance

FastAPI [response models](https://fastapi.tiangolo.com/tutorial/response-model/) provide output validation, filtering and OpenAPI schemas. Tests must verify the generated OpenAPI against runtime behavior and the committed specification. Runtime validation is recorded separately in [API validation](analytics-api-validation.md).
